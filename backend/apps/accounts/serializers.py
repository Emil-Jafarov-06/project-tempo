from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from rest_framework import serializers

from apps.accounts.models import UserProfile

User = get_user_model()

SUPPORTED_UI_LANGUAGES = {"en", "az", "ru", "tr"}
SUPPORTED_PALETTES = (
    "indigo",
    "emerald",
    "ocean",
    "rose",
    "amber",
    "aero",
    "aqua",
    "aurora",
    "eco",
    "metro",
    "y2k",
    "ps2",
    "skeuo",
    "retro95",
    "neubrutal",
    "synthwave",
    "terminal",
    "neumorph",
    "swiss",
    "matcha",
    "liquidglass",
)
SUPPORTED_THEMES = {
    "light",
    "dark",
    *{f"{p}:{m}" for p in SUPPORTED_PALETTES for m in ("light", "dark")},
}
MAX_AVATAR_BYTES = 2 * 1024 * 1024  # 2 MB


def _is_valid_image_bytes(header: bytes) -> bool:
    """Check PNG, JPEG, GIF, or WebP magic bytes without requiring Pillow."""
    if header.startswith(b"\x89PNG\r\n\x1a\n"):
        return True
    if header.startswith(b"\xff\xd8\xff"):
        return True
    if header.startswith((b"GIF87a", b"GIF89a")):
        return True
    if len(header) >= 12 and header[:4] == b"RIFF" and header[8:12] == b"WEBP":
        return True
    return False


class UserSerializer(serializers.ModelSerializer):
    avatar_url = serializers.SerializerMethodField()

    class Meta:
        model = User
        fields = ("id", "email", "name", "avatar_url", "ui_language", "theme", "created_at")
        read_only_fields = ("id", "email", "avatar_url", "created_at")

    def get_avatar_url(self, obj) -> str | None:
        if not obj.avatar:
            return None
        url = obj.avatar.url
        request = self.context.get("request")
        return request.build_absolute_uri(url) if request else url


class AccountUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ("name", "ui_language", "theme")

    def validate_ui_language(self, value: str) -> str:
        if value not in SUPPORTED_UI_LANGUAGES:
            allowed = ", ".join(sorted(SUPPORTED_UI_LANGUAGES))
            raise serializers.ValidationError(f"Unsupported website language. Allowed: {allowed}")
        return value

    def validate_theme(self, value: str) -> str:
        if value not in SUPPORTED_THEMES:
            allowed = ", ".join(sorted(SUPPORTED_THEMES))
            raise serializers.ValidationError(f"Unsupported theme. Allowed: {allowed}")
        return value


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True, min_length=8)

    def validate_current_password(self, value: str) -> str:
        user = self.context["request"].user
        if not user.check_password(value):
            raise serializers.ValidationError("Current password is incorrect.")
        return value

    def validate(self, attrs: dict) -> dict:
        if attrs["current_password"] == attrs["new_password"]:
            raise serializers.ValidationError(
                {"new_password": "New password must be different from your current password."}
            )
        return attrs


class AvatarUploadSerializer(serializers.Serializer):
    avatar = serializers.FileField()

    def validate_avatar(self, file_obj):
        if file_obj.size > MAX_AVATAR_BYTES:
            raise serializers.ValidationError("Image must be 2 MB or smaller.")
        pos = file_obj.tell()
        header = file_obj.read(16)
        file_obj.seek(pos)
        if not _is_valid_image_bytes(header):
            raise serializers.ValidationError(
                "Unsupported file format. Please upload a PNG, JPEG, GIF, or WebP image."
            )
        return file_obj


class WorkHoursSerializer(serializers.Serializer):
    start = serializers.TimeField(format="%H:%M", input_formats=["%H:%M", "%H:%M:%S"])
    end = serializers.TimeField(format="%H:%M", input_formats=["%H:%M", "%H:%M:%S"])

    def validate(self, attrs):
        if attrs["end"] <= attrs["start"]:
            raise serializers.ValidationError("work_hours.end must be after work_hours.start")
        return attrs


class ProfileSerializer(serializers.ModelSerializer):
    work_hours = WorkHoursSerializer(required=False)
    goals = serializers.ListField(
        child=serializers.CharField(max_length=200, allow_blank=False),
        required=False,
    )

    class Meta:
        model = UserProfile
        fields = ("timezone", "language", "work_hours", "break_minutes", "goals")

    def validate_timezone(self, value: str) -> str:
        try:
            ZoneInfo(value)
        except Exception:
            raise serializers.ValidationError(f"Unknown IANA timezone: {value}") from None
        return value

    def to_representation(self, instance: UserProfile) -> dict:
        return {
            "timezone": instance.timezone,
            "language": instance.language,
            "work_hours": {
                "start": instance.work_hours_start.strftime("%H:%M"),
                "end": instance.work_hours_end.strftime("%H:%M"),
            },
            "break_minutes": instance.break_minutes,
            "goals": instance.goals or [],
        }

    def update(self, instance: UserProfile, validated_data: dict) -> UserProfile:
        work_hours = validated_data.pop("work_hours", None)
        if work_hours is not None:
            instance.work_hours_start = work_hours["start"]
            instance.work_hours_end = work_hours["end"]

        for attr, value in validated_data.items():
            setattr(instance, attr, value)
        instance.save()
        return instance


class RegisterSerializer(serializers.Serializer):
    email = serializers.EmailField()
    password = serializers.CharField(write_only=True, min_length=8)
    name = serializers.CharField(max_length=120, required=False, allow_blank=True, default="")
    timezone = serializers.CharField(max_length=64, required=False, default="UTC")

    def validate_email(self, value: str) -> str:
        normalized = value.strip().lower()
        if User.objects.filter(email__iexact=normalized).exists():
            raise serializers.ValidationError("A user with this email already exists.")
        return normalized

    def validate_timezone(self, value: str) -> str:
        try:
            ZoneInfo(value)
        except Exception:
            raise serializers.ValidationError(f"Unknown IANA timezone: {value}") from None
        return value

    def create(self, validated_data: dict):
        timezone = validated_data.pop("timezone", "UTC")
        user = User.objects.create_user(**validated_data)
        UserProfile.objects.create(user=user, timezone=timezone)
        return user
