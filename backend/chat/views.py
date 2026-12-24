from django.db import transaction
from django.db.models import Exists, OuterRef, Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, status
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView

from audit.service import record
from core.ids import as_uuid

from . import service
from .models import Conversation, Message
from .serializers import (
    AnswerOptionsSerializer,
    AskResultSerializer,
    AskSerializer,
    ConversationSerializer,
    MessageSerializer,
)

_READ = ["chat.read"]
_USE = ["chat.use"]


def _conversation(request, pk) -> Conversation:
    return get_object_or_404(Conversation.objects.visible_to(request.user), pk=pk)


def _message(request, pk) -> Message:
    visible = Conversation.objects.visible_to(request.user)
    return get_object_or_404(Message, pk=pk, conversation__in=visible)


class ConversationListView(generics.ListCreateAPIView):
    required_permissions = {"GET": _READ, "POST": _USE}
    serializer_class = ConversationSerializer

    def get_queryset(self):
        chats = Conversation.objects.visible_to(self.request.user).filter(is_temporary=False)
        if project := self.request.query_params.get("project"):
            chats = chats.filter(project=as_uuid(project))
        if search := self.request.query_params.get("search", "").strip():
            matches = Message.objects.filter(conversation=OuterRef("pk"), content__icontains=search)
            chats = chats.filter(Q(title__icontains=search) | Exists(matches))
        return chats.select_related("project").order_by("-is_pinned", "-last_message_at")

    @extend_schema(
        parameters=[
            OpenApiParameter("search", str),
            OpenApiParameter("project", OpenApiTypes.UUID, description="Only chats in it."),
        ]
    )
    def get(self, request, *args, **kwargs):
        return super().get(request, *args, **kwargs)

    def perform_create(self, serializer):
        data = serializer.validated_data
        serializer.instance = service.create_conversation(
            self.request.user,
            is_temporary=data.get("is_temporary", False),
            project=data.get("project"),
        )


class ConversationDetailView(generics.RetrieveUpdateDestroyAPIView):
    required_permissions = {"GET": _READ, "PATCH": _USE, "DELETE": _USE}
    serializer_class = ConversationSerializer
    http_method_names = ["get", "patch", "delete", "options"]

    def get_queryset(self):
        return Conversation.objects.visible_to(self.request.user).select_related("project")

    @transaction.atomic
    def perform_update(self, serializer):
        change = serializer.validated_data
        project = change.pop("project", serializer.instance.project)
        if project != serializer.instance.project:
            service.move_into(self.request, serializer.instance, project)
        serializer.save()

    def perform_destroy(self, instance):
        service.delete(self.request, instance)


class MessageListView(APIView):
    required_permissions = {"GET": _READ, "POST": _USE}
    throttle_scope = "generate"

    def get_throttles(self):
        return [ScopedRateThrottle()] if self.request.method == "POST" else []

    @extend_schema(
        responses=MessageSerializer(many=True), description="Every message, in all branches."
    )
    def get(self, request, pk):
        messages = list(_conversation(request, pk).messages.all())
        return Response(MessageSerializer.for_user(request.user, messages).data)

    @extend_schema(
        request=AskSerializer,
        responses={201: AskResultSerializer},
        description="Ask a question. To edit an earlier question, send its parent again.",
    )
    def post(self, request, pk):
        conversation = _conversation(request, pk)
        form = AskSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        data = form.validated_data
        question, answer = service.ask(
            request,
            conversation,
            content=data["content"],
            parent_id=data["parent"],
            model_id=data["model"],
            level=data["reasoning_level"],
            sources=data["sources"],
            mode=data["mode"],
            agent=data["agent"],
            skill=data["skill"],
        )
        result = {"question": question, "answer": answer, "conversation": answer.conversation}
        context = MessageSerializer.context_for(request.user, [question, answer])
        return Response(
            AskResultSerializer(result, context=context).data, status=status.HTTP_201_CREATED
        )


class RegenerateView(APIView):
    required_permissions = {"POST": _USE}
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "generate"

    @extend_schema(request=AnswerOptionsSerializer, responses={201: MessageSerializer})
    def post(self, request, pk):
        form = AnswerOptionsSerializer(data=request.data)
        form.is_valid(raise_exception=True)
        answer = service.regenerate(
            request,
            _message(request, pk),
            model_id=form.validated_data["model"],
            level=form.validated_data["reasoning_level"],
        )
        context = MessageSerializer.context_for(request.user, [answer])
        return Response(
            MessageSerializer(answer, context=context).data, status=status.HTTP_201_CREATED
        )


class StopView(APIView):
    required_permissions = {"POST": _USE}

    @extend_schema(request=None, responses={202: None})
    def post(self, request, pk):
        service.stop(_message(request, pk))
        return Response(status=status.HTTP_202_ACCEPTED)


class ExportView(APIView):
    required_permissions = {"GET": _READ}

    @extend_schema(responses={(200, "text/markdown"): OpenApiTypes.STR})
    def get(self, request, pk):
        conversation = _conversation(request, pk)
        record("chat.export", request=request, target=conversation)
        context = MessageSerializer.context_for(request.user, conversation.messages.all())
        text = service.export_markdown(conversation, context["readable"])
        response = HttpResponse(text, content_type="text/markdown; charset=utf-8")
        response["Content-Disposition"] = 'attachment; filename="conversation.md"'
        return response
