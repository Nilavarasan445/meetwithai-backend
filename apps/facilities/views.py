from django.db import transaction
from django.db.models import Prefetch
from rest_framework import permissions, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.authentication.models import User
from .access import accept_pending_invitations, facilities_for, get_membership, require_role
from .models import Facility, Invitation, Membership
from .serializers import (
    FacilitySerializer,
    InvitationSerializer,
    InviteRequestSerializer,
    MembershipSerializer,
    RoleUpdateSerializer,
)

OWNER, ADMIN, MEMBER = Membership.ROLE_OWNER, Membership.ROLE_ADMIN, Membership.ROLE_MEMBER


class FacilityViewSet(viewsets.ModelViewSet):
    """Workspaces.

    Everyone in a workspace can see it; owners and admins can rename it and
    manage members; only the owner can delete it or change roles.
    """

    serializer_class = FacilitySerializer
    permission_classes = [permissions.IsAuthenticated]
    pagination_class = None

    def get_queryset(self):
        return (
            facilities_for(self.request.user)
            .select_related("owner")
            .prefetch_related(Prefetch("memberships", queryset=Membership.objects.all()))
            .distinct()
        )

    def list(self, request, *args, **kwargs):
        # Pick up invitations sent before this person had an account.
        accept_pending_invitations(request.user)
        return super().list(request, *args, **kwargs)

    @transaction.atomic
    def perform_create(self, serializer):
        facility = serializer.save(owner=self.request.user)
        Membership.objects.create(facility=facility, user=self.request.user, role=OWNER)

    def perform_update(self, serializer):
        require_role(get_membership(self.request.user, serializer.instance.pk), ADMIN,
                     "Only owners and admins can edit this workspace.")
        serializer.save()

    def perform_destroy(self, instance):
        require_role(get_membership(self.request.user, instance.pk), OWNER,
                     "Only the owner can delete this workspace.")
        instance.delete()

    # ── Members ──────────────────────────────────────────────────────────────

    @action(detail=True, methods=["get"])
    def members(self, request, pk=None):
        get_membership(request.user, pk)
        memberships = Membership.objects.filter(facility_id=pk).select_related("user")
        return Response(MembershipSerializer(memberships, many=True).data)

    @members.mapping.post
    def invite(self, request, pk=None):
        """Add someone by email. Existing users join at once; others when they sign up."""
        me = get_membership(request.user, pk)
        require_role(me, ADMIN, "Only owners and admins can invite people.")
        data = InviteRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        email = data.validated_data["email"].strip().lower()
        role = data.validated_data["role"]
        if role == ADMIN and not me.has_role(OWNER):
            raise PermissionDenied("Only the owner can add admins.")

        user = User.objects.filter(email__iexact=email).first()
        if user:
            membership, created = Membership.objects.get_or_create(
                facility_id=pk, user=user, defaults={"role": role}
            )
            if not created:
                raise ValidationError({"email": "This person is already a member."})
            return Response(
                {"status": "added", "member": MembershipSerializer(membership).data},
                status=status.HTTP_201_CREATED,
            )

        invitation, _ = Invitation.objects.update_or_create(
            facility_id=pk, email=email, defaults={"role": role, "invited_by": request.user}
        )
        return Response(
            {"status": "invited", "invitation": InvitationSerializer(invitation).data},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["patch", "delete"], url_path=r"members/(?P<user_id>\d+)")
    def member(self, request, pk=None, user_id=None):
        me = get_membership(request.user, pk)
        target = Membership.objects.filter(facility_id=pk, user_id=user_id).select_related("user").first()
        if target is None:
            raise NotFound("Member not found.")

        if request.method == "PATCH":
            require_role(me, OWNER, "Only the owner can change roles.")
            if target.role == OWNER:
                raise ValidationError({"role": "The owner's role can't be changed."})
            data = RoleUpdateSerializer(data=request.data)
            data.is_valid(raise_exception=True)
            target.role = data.validated_data["role"]
            target.save(update_fields=["role"])
            return Response(MembershipSerializer(target).data)

        # DELETE: remove a member, or leave the workspace yourself.
        is_self = target.user_id == request.user.id
        if target.role == OWNER:
            raise ValidationError({"detail": "The owner can't leave or be removed. Delete the workspace instead."})
        if not is_self:
            require_role(me, ADMIN, "Only owners and admins can remove members.")
            if target.role == ADMIN and not me.has_role(OWNER):
                raise PermissionDenied("Only the owner can remove an admin.")
        with transaction.atomic():
            # Their tasks stay in the workspace, just unassigned.
            target.facility.tasks.filter(assignee_id=target.user_id).update(assignee=None)
            target.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    # ── Pending invitations ──────────────────────────────────────────────────

    @action(detail=True, methods=["get"])
    def invitations(self, request, pk=None):
        require_role(get_membership(request.user, pk), ADMIN)
        return Response(InvitationSerializer(Invitation.objects.filter(facility_id=pk), many=True).data)

    @action(detail=True, methods=["delete"], url_path=r"invitations/(?P<invitation_id>\d+)")
    def cancel_invitation(self, request, pk=None, invitation_id=None):
        require_role(get_membership(request.user, pk), ADMIN)
        deleted, _ = Invitation.objects.filter(facility_id=pk, pk=invitation_id).delete()
        if not deleted:
            raise NotFound("Invitation not found.")
        return Response(status=status.HTTP_204_NO_CONTENT)
