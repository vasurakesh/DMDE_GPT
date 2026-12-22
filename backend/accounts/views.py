from django.contrib.auth import logout
from django.db import transaction
from django.db.models import Q
from django.middleware.csrf import get_token
from django.shortcuts import get_object_or_404
from django.utils.decorators import method_decorator
from django.views.decorators.csrf import csrf_protect
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from access.models import Role
from audit.service import record

from . import service
from .models import LoginEvent, User, UserGroup
from .serializers import (
    GroupSerializer,
    LoginEventSerializer,
    LoginSerializer,
    MeSerializer,
    PasswordChangeSerializer,
    PreferencesSerializer,
    RoleSerializer,
    SessionStateSerializer,
    UserSerializer,
    UserSessionSerializer,
)


class SessionView(APIView):
    """Current sign-in state. Also sets the CSRF cookie that the login form needs."""

    public = True

    @extend_schema(responses=SessionStateSerializer)
    def get(self, request):
        get_token(request)
        user = request.user if request.user.is_authenticated else None
        return Response({"user": MeSerializer(user).data if user else None})


@method_decorator(csrf_protect, name="dispatch")
class LoginView(APIView):
    public = True
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "login"

    @extend_schema(request=LoginSerializer, responses=MeSerializer)
    def post(self, request):
        form = LoginSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        user = service.sign_in(request._request, **form.validated_data)
        return Response(MeSerializer(user).data)


class LogoutView(APIView):
    required_permissions = {"POST": []}
    allow_password_change = True

    @extend_schema(request=None, responses={204: None})
    def post(self, request):
        record("auth.logout", request=request)
        request.user.user_sessions.filter(session_key=request.session.session_key).delete()
        logout(request._request)
        return Response(status=status.HTTP_204_NO_CONTENT)


class PasswordView(APIView):
    required_permissions = {"POST": []}
    allow_password_change = True

    @extend_schema(request=PasswordChangeSerializer, responses={204: None})
    def post(self, request):
        form = PasswordChangeSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        service.change_own_password(
            request, form.validated_data["current_password"], form.validated_data["new_password"]
        )
        return Response(status=status.HTTP_204_NO_CONTENT)


class PreferencesView(APIView):
    required_permissions = {"PUT": []}

    @extend_schema(request=PreferencesSerializer, responses=PreferencesSerializer)
    def put(self, request):
        form = PreferencesSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        request.user.preferences = form.data
        request.user.save(update_fields=["preferences"])
        return Response(form.data)


class MySessionsView(APIView):
    required_permissions = {"GET": [], "DELETE": []}

    @extend_schema(responses=UserSessionSerializer(many=True))
    def get(self, request):
        rows = request.user.user_sessions.all()
        return Response(UserSessionSerializer(rows, many=True, context={"request": request}).data)

    @extend_schema(responses={204: None}, description="Sign out every other browser.")
    def delete(self, request):
        count = service.end_sessions(request.user, keep=request.session.session_key)
        record("auth.sessions_revoked", request=request, detail={"count": count})
        return Response(status=status.HTTP_204_NO_CONTENT)


class RoleListView(generics.ListAPIView):
    required_permissions = {"GET": ["users.view"]}
    serializer_class = RoleSerializer
    queryset = Role.objects.prefetch_related("permissions")
    pagination_class = None


class UserListView(generics.ListCreateAPIView):
    required_permissions = {"GET": ["users.view"], "POST": ["users.manage"]}
    serializer_class = UserSerializer

    def get_queryset(self):
        users = User.objects.prefetch_related("roles")
        if search := self.request.query_params.get("search"):
            users = users.filter(
                Q(username__icontains=search)
                | Q(display_name__icontains=search)
                | Q(email__icontains=search)
            )
        return users

    @extend_schema(parameters=[OpenApiParameter("search", str)])
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def perform_create(self, serializer):
        serializer.instance = service.save_user(
            self.request, user=None, data=dict(serializer.validated_data)
        )


class UserDetailView(generics.RetrieveUpdateAPIView):
    required_permissions = {"GET": ["users.view"], "PATCH": ["users.manage"]}
    serializer_class = UserSerializer
    queryset = User.objects.prefetch_related("roles")
    http_method_names = ["get", "patch", "options"]

    def perform_update(self, serializer):
        user = service.save_user(
            self.request, user=serializer.instance, data=dict(serializer.validated_data)
        )
        serializer.instance = User.objects.get(pk=user.pk)


class UserUnlockView(APIView):
    required_permissions = {"POST": ["users.manage"]}

    @extend_schema(request=None, responses={204: None})
    def post(self, request, pk):
        service.unlock(request, get_object_or_404(User, pk=pk))
        return Response(status=status.HTTP_204_NO_CONTENT)


class UserLoginsView(generics.ListAPIView):
    required_permissions = {"GET": ["users.view"]}
    serializer_class = LoginEventSerializer

    def get_queryset(self):
        return LoginEvent.objects.filter(user_id=self.kwargs["pk"])


class _GroupChanges:
    """Groups decide who can read what, so every change of their members is recorded."""

    queryset = UserGroup.objects.prefetch_related("members")
    serializer_class = GroupSerializer

    def _record(self, verb, group):
        names = sorted(group.members.values_list("username", flat=True))
        detail = {"name": group.name, "members": names}
        record(f"groups.{verb}", request=self.request, target=group, detail=detail)

    @transaction.atomic
    def perform_create(self, serializer):
        self._record("create", serializer.save())

    @transaction.atomic
    def perform_update(self, serializer):
        self._record("update", serializer.save())

    @transaction.atomic
    def perform_destroy(self, instance):
        self._record("delete", instance)
        instance.delete()


class GroupListView(_GroupChanges, generics.ListCreateAPIView):
    required_permissions = {"GET": ["groups.manage"], "POST": ["groups.manage"]}
    pagination_class = None


class GroupDetailView(_GroupChanges, generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {key: ["groups.manage"] for key in ("GET", "PATCH", "DELETE")}
    http_method_names = ["get", "patch", "delete", "options"]
