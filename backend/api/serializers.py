import re

from rest_framework import serializers

from .models import KBDocument, Message, Ticket, User


# ── Shared validators ──────────────────────────────────────────────────────────

def _validate_password_strength(value: str) -> str:
    """Enforce password complexity — must be kept in sync with frontend validation.js.

    Rules:
      • Minimum 8 characters
      • At least one uppercase letter (A-Z)
      • At least one lowercase letter (a-z)
      • At least one digit (0-9)
      • At least one special character

    Raises ValidationError listing ALL failing rules so the caller can display
    them all at once rather than one-at-a-time.
    """
    errors = []
    if len(value) < 8:
        errors.append("Must be at least 8 characters.")
    if not re.search(r"[A-Z]", value):
        errors.append("Must contain at least one uppercase letter.")
    if not re.search(r"[a-z]", value):
        errors.append("Must contain at least one lowercase letter.")
    if not re.search(r"\d", value):
        errors.append("Must contain at least one number.")
    if not re.search(r"[!@#$%^&*()\-_=+\[\]{};':\",.\\<>?/|`~]", value):
        errors.append("Must contain at least one special character.")
    if errors:
        raise serializers.ValidationError(errors)
    return value


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "email", "name", "role", "is_active", "date_joined"]
        read_only_fields = ["id", "date_joined"]


class RegisterSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, min_length=8)

    class Meta:
        model = User
        fields = ["username", "email", "name", "password"]

    def validate_email(self, value: str) -> str:
        """Normalize (lowercase + strip) and enforce uniqueness."""
        value = value.strip().lower()
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("An account with this email already exists.")
        return value

    def validate_password(self, value: str) -> str:
        return _validate_password_strength(value)

    def create(self, validated_data):
        # Self-registration always creates customers.
        # Agents and admins must be provisioned by an admin via /api/admin/users/.
        user = User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
            name=validated_data.get("name", ""),
            role="customer",
        )
        return user


class MessageSerializer(serializers.ModelSerializer):
    sender_email = serializers.EmailField(source="sender.email", read_only=True)
    sender_name = serializers.CharField(source="sender.name", read_only=True)
    sender_role = serializers.CharField(source="sender.role", read_only=True)

    class Meta:
        model = Message
        fields = ["id", "content", "is_ai_suggestion", "created_at", "sender_email", "sender_name", "sender_role"]
        read_only_fields = ["id", "created_at", "sender_email", "sender_name", "sender_role"]


class TicketListSerializer(serializers.ModelSerializer):
    creator_email = serializers.EmailField(source="creator.email", read_only=True)
    creator_name = serializers.CharField(source="creator.name", read_only=True)
    assignee_email = serializers.EmailField(source="assignee.email", read_only=True, allow_null=True)
    assignee_name = serializers.CharField(source="assignee.name", read_only=True, allow_null=True)

    class Meta:
        model = Ticket
        fields = [
            "id", "title", "description", "category", "status", "priority", "is_critical",
            "creator_email", "creator_name", "assignee_email", "assignee_name",
            "created_at", "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]


class TicketDetailSerializer(TicketListSerializer):
    messages = MessageSerializer(many=True, read_only=True)
    assignee_id = serializers.PrimaryKeyRelatedField(
        source="assignee",
        queryset=User.objects.filter(role__in=["agent", "admin"], is_active=True),
        allow_null=True,
        required=False,
    )

    class Meta(TicketListSerializer.Meta):
        fields = TicketListSerializer.Meta.fields + ["messages", "assignee_id"]


class TicketCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = Ticket
        fields = ["title", "description", "category", "priority"]
        extra_kwargs = {
            "category": {"required": False},
            "priority": {"required": False},
        }


class TicketUpdateSerializer(serializers.ModelSerializer):
    assignee_id = serializers.PrimaryKeyRelatedField(
        source="assignee",
        queryset=User.objects.filter(role__in=["agent", "admin"], is_active=True),
        allow_null=True,
        required=False,
    )

    # Strict forward-only state machine — no backward transitions permitted.
    # RESOLVED is terminal: once a ticket reaches resolved it cannot move to
    # any other status.  CLOSED is a secondary terminal state (admin action only).
    # Invalid examples that are now rejected:
    #   in_progress → open   ❌
    #   waiting → in_progress ❌  waiting → open ❌
    #   resolved → open      ❌  resolved → in_progress ❌  resolved → waiting ❌
    VALID_TRANSITIONS = {
        "open":        ["in_progress"],
        "in_progress": ["waiting", "resolved"],
        "waiting":     ["resolved"],
        "resolved":    [],   # TERMINAL — no further transitions allowed
        "closed":      [],   # TERMINAL
    }

    class Meta:
        model = Ticket
        fields = ["status", "priority", "category", "is_critical", "assignee_id"]
        extra_kwargs = {f: {"required": False} for f in fields}

    def validate_status(self, new_status):
        current = self.instance.status if self.instance else None
        if current is None:
            return new_status
        allowed = self.VALID_TRANSITIONS.get(current, [])
        if new_status not in allowed:
            if not allowed:
                raise serializers.ValidationError(
                    f"Ticket is in a terminal state ('{current}') and cannot be updated."
                )
            raise serializers.ValidationError(
                f"Invalid transition: '{current}' → '{new_status}'. "
                f"Allowed: {allowed}."
            )
        return new_status


class CreateAgentSerializer(serializers.Serializer):
    """Admin-only serializer for provisioning new agent accounts.

    Role is always forced to 'agent' server-side — the caller cannot inject
    'admin' or any other value through the request body.
    """
    username = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    name = serializers.CharField(max_length=150, required=False, default="")
    password = serializers.CharField(write_only=True, min_length=8)

    def validate_username(self, value: str) -> str:
        if User.objects.filter(username=value).exists():
            raise serializers.ValidationError("Username already taken.")
        return value

    def validate_email(self, value: str) -> str:
        value = value.strip().lower()
        if User.objects.filter(email=value).exists():
            raise serializers.ValidationError("Email already registered.")
        return value

    def validate_password(self, value: str) -> str:
        return _validate_password_strength(value)

    def create(self, validated_data):
        return User.objects.create_user(
            username=validated_data["username"],
            email=validated_data["email"],
            password=validated_data["password"],
            name=validated_data.get("name", ""),
            role="agent",  # server-enforced — never read from request
        )


class KBDocumentSerializer(serializers.ModelSerializer):
    uploaded_by_email = serializers.EmailField(source="uploaded_by.email", read_only=True)

    class Meta:
        model = KBDocument
        fields = ["id", "original_filename", "status", "chunk_count", "chunk_size", "uploaded_by_email", "created_at"]
        read_only_fields = ["id", "status", "chunk_count", "chunk_size", "uploaded_by_email", "created_at"]
