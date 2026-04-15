from rest_framework.permissions import BasePermission


class IsAgent(BasePermission):
    """Agents and admins."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role in ("agent", "admin"))


class IsAdmin(BasePermission):
    """Admins only."""
    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.role == "admin")
