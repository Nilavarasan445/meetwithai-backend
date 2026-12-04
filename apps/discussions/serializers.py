from rest_framework import serializers

from apps.facilities.serializers import UserSummarySerializer
from .models import Post, Thread


class PostSerializer(serializers.ModelSerializer):
    author_detail = UserSummarySerializer(source="author", read_only=True)

    class Meta:
        model = Post
        fields = ["id", "thread", "author", "author_detail", "body", "created_at", "edited_at"]
        read_only_fields = ["id", "thread", "author", "created_at", "edited_at"]

    def validate_body(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Write something first.")
        if len(value) > 10000:
            raise serializers.ValidationError("Keep messages under 10,000 characters.")
        return value


class ThreadSerializer(serializers.ModelSerializer):
    author_detail = UserSummarySerializer(source="author", read_only=True)
    reply_count = serializers.IntegerField(read_only=True, default=0)
    unread_count = serializers.IntegerField(read_only=True, default=0)
    excerpt = serializers.SerializerMethodField()
    last_post = serializers.SerializerMethodField()

    class Meta:
        model = Thread
        fields = [
            "id", "facility", "title", "pinned", "author", "author_detail",
            "reply_count", "unread_count", "excerpt", "last_post", "created_at", "last_activity_at",
        ]
        read_only_fields = ["id", "facility", "author", "created_at", "last_activity_at"]

    # .all() uses the list view's prefetch instead of one query per thread.
    def get_excerpt(self, obj):
        posts = list(obj.posts.all())
        return posts[0].body[:240] if posts else ""

    def get_last_post(self, obj):
        posts = list(obj.posts.all())
        if not posts:
            return None
        last = posts[-1]
        return {
            "author": UserSummarySerializer(last.author).data,
            "created_at": last.created_at,
            "body": last.body[:240],
        }

    def validate_title(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Give the discussion a title.")
        return value
