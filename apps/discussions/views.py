from django.db import transaction
from django.db.models import Count, Exists, OuterRef, Q, Subquery
from django.utils import timezone
from rest_framework import generics, status
from rest_framework.decorators import api_view, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.facilities.access import facilities_for, get_membership
from apps.facilities.models import Facility
from .models import Post, PostReference, Thread, ThreadRead
from .references import parse, resolve, save_references
from .serializers import PostSerializer, ThreadSerializer


def threads_for(user):
    """Threads in the user's workspaces, with reply and unread counts."""
    last_read = ThreadRead.objects.filter(thread=OuterRef("pk"), user=user).values("last_read_at")[:1]
    return (
        Thread.objects.filter(facility__in=facilities_for(user))
        .select_related("author")
        .annotate(last_read_at=Subquery(last_read))
        .annotate(
            reply_count=Count("posts", distinct=True) - 1,
            unread_count=Count(
                "posts",
                filter=~Q(posts__author=user) & (Q(last_read_at__isnull=True) | Q(posts__created_at__gt=Subquery(last_read))),
                distinct=True,
            ),
        )
    )


def mark_read(thread, user):
    ThreadRead.objects.update_or_create(thread=thread, user=user, defaults={"last_read_at": timezone.now()})


def posts_payload(thread, posts):
    pairs = []
    for p in posts:
        pairs += parse(p.body)
    return {
        "posts": PostSerializer(posts, many=True).data,
        "refs": resolve(thread.facility_id, pairs),
    }


def get_thread(user, pk):
    thread = generics.get_object_or_404(threads_for(user), pk=pk)
    return thread, get_membership(user, thread.facility_id)


class ThreadListCreateView(generics.ListCreateAPIView):
    """GET ?facility=<id>[&mentions=task:12|note:7][&search=text]  POST {facility, title, body}"""

    permission_classes = [IsAuthenticated]
    serializer_class = ThreadSerializer
    pagination_class = None

    def get_queryset(self):
        qs = threads_for(self.request.user).prefetch_related("posts__author")
        params = self.request.query_params
        if params.get("facility"):
            get_membership(self.request.user, params["facility"])
            qs = qs.filter(facility_id=params["facility"])
        mentions = params.get("mentions", "")
        if ":" in mentions:
            kind, _, oid = mentions.partition(":")
            if kind in ("task", "note", "user") and oid.isdigit():
                tagged = PostReference.objects.filter(post__thread=OuterRef("pk"), kind=kind, object_id=int(oid))
                qs = qs.filter(Exists(tagged))
        if params.get("search"):
            term = params["search"].strip()
            qs = qs.filter(Q(title__icontains=term) | Q(posts__body__icontains=term)).distinct()
        return qs

    def list(self, request, *args, **kwargs):
        """Each thread also gets `refs` for the tags in its previews, so they can show titles."""
        threads = [*self.get_queryset()]
        data = self.get_serializer(threads, many=True).data
        tags = [parse(d["excerpt"] + " " + ((d["last_post"] or {}).get("body") or "")) for d in data]
        wanted = {}
        for thread, pairs in zip(threads, tags):
            wanted.setdefault(thread.facility_id, set()).update(pairs)
        resolved = {fid: resolve(fid, pairs) for fid, pairs in wanted.items()}
        for thread, d, pairs in zip(threads, data, tags):
            found = resolved[thread.facility_id]
            d["refs"] = {f"{k}:{i}": found[f"{k}:{i}"] for k, i in pairs if f"{k}:{i}" in found}
        return Response(data)

    def create(self, request, *args, **kwargs):
        body = PostSerializer(data={"body": request.data.get("body", "")})
        body.is_valid(raise_exception=True)
        facility_id = request.data.get("facility")
        if not facility_id:
            raise ValidationError({"facility": "Choose a workspace."})
        get_membership(request.user, facility_id)
        data = ThreadSerializer(data={"title": request.data.get("title", "")})
        data.is_valid(raise_exception=True)
        with transaction.atomic():
            thread = Thread.objects.create(
                facility=Facility.objects.get(pk=facility_id), author=request.user,
                title=data.validated_data["title"],
            )
            post = Post.objects.create(thread=thread, author=request.user, body=body.validated_data["body"])
            save_references(post)
            mark_read(thread, request.user)
        thread = threads_for(request.user).get(pk=thread.pk)
        return Response(ThreadSerializer(thread).data, status=status.HTTP_201_CREATED)


@api_view(["GET", "PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def thread_detail(request, pk):
    thread, membership = get_thread(request.user, pk)
    is_author = thread.author_id == request.user.id

    if request.method == "GET":
        posts = list(thread.posts.select_related("author"))
        mark_read(thread, request.user)
        return Response({"thread": ThreadSerializer(thread).data, **posts_payload(thread, posts)})

    if request.method == "PATCH":
        if "pinned" in request.data and not membership.has_role("admin"):
            raise PermissionDenied("Only owners and admins can pin discussions.")
        if "title" in request.data and not (is_author or membership.has_role("admin")):
            raise PermissionDenied("Only the author, admins or the owner can rename this.")
        data = ThreadSerializer(thread, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        data.save()
        return Response(ThreadSerializer(threads_for(request.user).get(pk=thread.pk)).data)

    if not (is_author or membership.has_role("admin")):
        raise PermissionDenied("Only the author, admins or the owner can delete this discussion.")
    thread.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET", "POST"])
@permission_classes([IsAuthenticated])
def thread_posts(request, pk):
    """GET ?after=<post id> returns newer posts (for live updates). POST {body} replies."""
    thread, _ = get_thread(request.user, pk)

    if request.method == "GET":
        after = request.query_params.get("after", "0")
        posts = list(thread.posts.select_related("author").filter(id__gt=int(after) if after.isdigit() else 0))
        if posts:
            mark_read(thread, request.user)
        return Response(posts_payload(thread, posts))

    data = PostSerializer(data=request.data)
    data.is_valid(raise_exception=True)
    with transaction.atomic():
        post = data.save(thread=thread, author=request.user)
        save_references(post)
        Thread.objects.filter(pk=thread.pk).update(last_activity_at=post.created_at)
        mark_read(thread, request.user)
    return Response(posts_payload(thread, [post]), status=status.HTTP_201_CREATED)


@api_view(["PATCH", "DELETE"])
@permission_classes([IsAuthenticated])
def post_detail(request, pk):
    post = generics.get_object_or_404(
        Post.objects.select_related("thread", "author").filter(thread__facility__in=facilities_for(request.user)), pk=pk
    )
    membership = get_membership(request.user, post.thread.facility_id)
    is_author = post.author_id == request.user.id

    if request.method == "PATCH":
        if not is_author:
            raise PermissionDenied("You can only edit your own messages.")
        data = PostSerializer(post, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        post = data.save(edited_at=timezone.now())
        save_references(post)
        return Response(posts_payload(post.thread, [post]))

    if not (is_author or membership.has_role("admin")):
        raise PermissionDenied("Only the author, admins or the owner can delete this message.")
    if post.thread.posts.first().pk == post.pk:
        raise ValidationError({"detail": "This is the opening message. Delete the whole discussion instead."})
    post.delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@permission_classes([IsAuthenticated])
def unread(request):
    """GET ?facility=<id> → number of discussions with unread messages."""
    facility = request.query_params.get("facility")
    if not facility:
        raise ValidationError({"facility": "Required."})
    get_membership(request.user, facility)
    count = threads_for(request.user).filter(facility_id=facility, unread_count__gt=0).count()
    return Response({"count": count})
