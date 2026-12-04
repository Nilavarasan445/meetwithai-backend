from rest_framework import serializers

from apps.authentication.models import User
from .models import Facility, Invitation, Membership


class UserSummarySerializer(serializers.ModelSerializer):
    full_name = serializers.ReadOnlyField()

    class Meta:
        model = User
        fields = ["id", "email", "first_name", "last_name", "full_name"]


class FacilitySerializer(serializers.ModelSerializer):
    owner_email = serializers.ReadOnlyField(source="owner.email")
    my_role = serializers.SerializerMethodField()
    member_count = serializers.SerializerMethodField()

    class Meta:
        model = Facility
        fields = [
            "id", "name", "description", "owner", "owner_email",
            "my_role", "member_count", "created_at", "updated_at",
        ]
        read_only_fields = ["owner", "created_at", "updated_at"]

    def get_my_role(self, obj):
        request = self.context.get("request")
        if not request:
            return None
        for m in obj.memberships.all():
            if m.user_id == request.user.id:
                return m.role
        return None

    def get_member_count(self, obj):
        return len(obj.memberships.all())

    def validate_name(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Name can't be empty.")
        return value


class MembershipSerializer(serializers.ModelSerializer):
    user = UserSummarySerializer(read_only=True)

    class Meta:
        model = Membership
        fields = ["user", "role", "joined_at"]


class InvitationSerializer(serializers.ModelSerializer):
    invited_by_email = serializers.ReadOnlyField(source="invited_by.email")

    class Meta:
        model = Invitation
        fields = ["id", "email", "role", "invited_by_email", "created_at"]


class InviteRequestSerializer(serializers.Serializer):
    email = serializers.EmailField()
    role = serializers.ChoiceField(
        choices=[Membership.ROLE_MEMBER, Membership.ROLE_ADMIN], default=Membership.ROLE_MEMBER
    )


class RoleUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=[Membership.ROLE_MEMBER, Membership.ROLE_ADMIN])
