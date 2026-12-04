from django.conf import settings
from django.db import models


class Thread(models.Model):
    """A discussion topic inside a workspace. Its first post is the opening message."""

    facility = models.ForeignKey("facilities.Facility", on_delete=models.CASCADE, related_name="threads")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="threads")
    title = models.CharField(max_length=200)
    pinned = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)
    last_activity_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        db_table = "discussion_threads"
        ordering = ["-pinned", "-last_activity_at"]

    def __str__(self):
        return self.title


class Post(models.Model):
    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="posts")
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="discussion_posts")
    body = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True)
    edited_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        db_table = "discussion_posts"
        ordering = ["created_at", "id"]


class PostReference(models.Model):
    """A task, note or person tagged in a post (parsed from its text)."""

    KIND_CHOICES = [("task", "Task"), ("note", "Note"), ("user", "User")]

    post = models.ForeignKey(Post, on_delete=models.CASCADE, related_name="references")
    kind = models.CharField(max_length=10, choices=KIND_CHOICES)
    object_id = models.PositiveIntegerField()

    class Meta:
        db_table = "discussion_references"
        indexes = [models.Index(fields=["kind", "object_id"])]


class ThreadRead(models.Model):
    """When a user last opened a thread, for unread markers."""

    thread = models.ForeignKey(Thread, on_delete=models.CASCADE, related_name="reads")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    last_read_at = models.DateTimeField()

    class Meta:
        db_table = "discussion_reads"
        constraints = [models.UniqueConstraint(fields=["thread", "user"], name="unique_thread_read")]
