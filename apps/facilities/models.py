from django.conf import settings
from django.db import models


class Facility(models.Model):
    """A workspace that a team shares. Members reach it through Membership."""

    name = models.CharField(max_length=255)
    description = models.TextField(blank=True)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="owned_facilities",
    )
    members = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        through="Membership",
        related_name="facilities",
        blank=True,
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "facilities"
        ordering = ["-created_at"]
        verbose_name_plural = "Facilities"

    def __str__(self):
        return self.name


class Membership(models.Model):
    ROLE_OWNER = "owner"
    ROLE_ADMIN = "admin"
    ROLE_MEMBER = "member"
    ROLE_CHOICES = [
        (ROLE_OWNER, "Owner"),
        (ROLE_ADMIN, "Admin"),
        (ROLE_MEMBER, "Member"),
    ]
    # Higher rank can do everything a lower rank can.
    RANK = {ROLE_MEMBER: 0, ROLE_ADMIN: 1, ROLE_OWNER: 2}

    facility = models.ForeignKey(Facility, on_delete=models.CASCADE, related_name="memberships")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="memberships"
    )
    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=ROLE_MEMBER)
    joined_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "facility_memberships"
        ordering = ["joined_at"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "user"], name="unique_facility_member"),
        ]

    def __str__(self):
        return f"{self.user} in {self.facility} ({self.role})"

    def has_role(self, role):
        return self.RANK[self.role] >= self.RANK[role]


class Invitation(models.Model):
    """A pending invite for an email that has no account yet.

    It is turned into a Membership automatically when someone registers
    (or next loads their workspaces) with that email.
    """

    facility = models.ForeignKey(Facility, on_delete=models.CASCADE, related_name="invitations")
    email = models.EmailField()
    role = models.CharField(max_length=10, choices=Membership.ROLE_CHOICES, default=Membership.ROLE_MEMBER)
    invited_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        db_table = "facility_invitations"
        ordering = ["-created_at"]
        constraints = [
            models.UniqueConstraint(fields=["facility", "email"], name="unique_facility_invite"),
        ]

    def __str__(self):
        return f"{self.email} -> {self.facility}"
