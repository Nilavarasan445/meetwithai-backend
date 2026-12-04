from django.urls import path

from . import views

urlpatterns = [
    path("", views.ThreadListCreateView.as_view(), name="thread-list-create"),
    path("unread/", views.unread, name="thread-unread"),
    path("<int:pk>/", views.thread_detail, name="thread-detail"),
    path("<int:pk>/posts/", views.thread_posts, name="thread-posts"),
    path("posts/<int:pk>/", views.post_detail, name="post-detail"),
]
