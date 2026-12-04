"""Workspace access rules shared by the facilities, tasks and notes apps."""

from rest_framework.exceptions import NotFound, PermissionDenied

from .models import Facility, Invitation, Membership


def facilities_for(user):
    """Workspaces the user belongs to."""
    return Facility.objects.filter(memberships__user=user)


def get_membership(user, facility_id):
    """The user's membership in a workspace, or 404 if they are not in it.

    Not-a-member is reported as "not found" so workspace ids can't be probed.
    """
    membership = (
        Membership.objects.select_related("facility")
        .filter(facility_id=facility_id, user=user)
        .first()
    )
    if membership is None:
        raise NotFound("Workspace not found.")
    return membership


def require_role(membership, role, message="You don't have permission to do that."):
    if not membership.has_role(role):
        raise PermissionDenied(message)


def accept_pending_invitations(user):
    """Turn invitations sent to this user's email into memberships."""
    invites = Invitation.objects.filter(email__iexact=user.email)
    for invite in invites:
        Membership.objects.get_or_create(
            facility_id=invite.facility_id, user=user, defaults={"role": invite.role}
        )
    invites.delete()
