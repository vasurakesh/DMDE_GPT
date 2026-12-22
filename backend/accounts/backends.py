from .models import User


class LocalBackend:
    """Loads users for sessions. Passwords are checked in accounts.service.sign_in."""

    def authenticate(self, request, **credentials):
        return None

    def get_user(self, user_id):
        return User.objects.filter(pk=user_id, is_active=True).first()
