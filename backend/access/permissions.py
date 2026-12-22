from django.core.exceptions import ImproperlyConfigured
from rest_framework.permissions import BasePermission


class HasRequiredPermissions(BasePermission):
    """The one access check for every endpoint.

    A view lists the permission codes it needs for each method:

        required_permissions = {"GET": ["users.view"], "POST": ["users.manage"]}

    An empty list means any signed-in user. A method that is not listed is refused, so a new
    endpoint stays closed until someone decides who may use it. Only `public = True` opens a
    view to people who are not signed in.
    """

    def has_permission(self, request, view):
        if getattr(view, "public", False):
            return True
        user = request.user
        if not user or not user.is_authenticated:
            return False
        if user.must_change_password and not getattr(view, "allow_password_change", False):
            self.message = "Change your password first."
            self.code = "password_change_required"
            return False
        required = getattr(view, "required_permissions", None)
        if required is None:
            raise ImproperlyConfigured(f"{type(view).__name__} must set required_permissions.")
        if request.method == "OPTIONS":
            return True
        codes = required.get(request.method)
        return codes is not None and user.permission_codes.issuperset(codes)
