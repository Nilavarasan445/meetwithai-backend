from django.conf import settings
from django.db import models


class Note(models.Model):
    """A note shared with everyone in a workspace."""

    COLOR_CHOICES = [(c, c.title()) for c in ["default", "yellow", "green", "blue", "purple", "red"]]

    facility = models.ForeignKey("facilities.Facility", on_delete=models.CASCADE, related_name="notes")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="notes")
    content = models.TextField(blank=True)
    pinned = models.BooleanField(default=False)
    color = models.CharField(max_length=20, choices=COLOR_CHOICES, default="default")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        db_table = "notes"
        ordering = ["-pinned", "-updated_at"]

    def __str__(self):
        return (self.content[:40] or "Empty note").strip()
