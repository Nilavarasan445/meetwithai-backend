"""Tags inside discussion posts.

Syntax: [[task:12]], [[note:7]], [[user:3]], plus a bare #12 for a task.
Tags are only resolved inside the post's own workspace, so a tag can never
reveal anything from another workspace.
"""

import re

from apps.facilities.models import Membership
from apps.notes.models import Note
from apps.tasks.models import Task

TOKEN_RE = re.compile(r"\[\[(task|note|user):(\d+)\]\]")
BARE_TASK_RE = re.compile(r"(?<![\w#&/])#(\d+)\b")


def parse(body):
    """Unique (kind, id) pairs tagged in the text, in order."""
    found = [(k, int(i)) for k, i in TOKEN_RE.findall(body)]
    found += [("task", int(i)) for i in BARE_TASK_RE.findall(TOKEN_RE.sub(" ", body))]
    return list(dict.fromkeys(found))


def save_references(post):
    from .models import PostReference

    post.references.all().delete()
    PostReference.objects.bulk_create(
        [PostReference(post=post, kind=k, object_id=i) for k, i in parse(post.body)]
    )


def note_title(content):
    first = (content or "").strip().split("\n", 1)[0].lstrip("# ").strip()
    return first[:80] or "Untitled note"


def resolve(facility_id, pairs):
    """{"task:12": {...}, ...} for every tag that exists in this workspace."""
    ids = {"task": set(), "note": set(), "user": set()}
    for kind, i in pairs:
        ids[kind].add(i)
    out = {}
    if ids["task"]:
        for t in Task.objects.filter(facility_id=facility_id, id__in=ids["task"]).only("id", "title", "status", "priority"):
            out[f"task:{t.id}"] = {"kind": "task", "id": t.id, "title": t.title, "status": t.status, "priority": t.priority}
    if ids["note"]:
        for n in Note.objects.filter(facility_id=facility_id, id__in=ids["note"]).only("id", "content"):
            out[f"note:{n.id}"] = {"kind": "note", "id": n.id, "title": note_title(n.content)}
    if ids["user"]:
        for m in Membership.objects.filter(facility_id=facility_id, user_id__in=ids["user"]).select_related("user"):
            out[f"user:{m.user_id}"] = {"kind": "user", "id": m.user_id, "title": m.user.full_name}
    return out
