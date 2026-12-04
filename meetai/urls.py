from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    path("admin/", admin.site.urls),
    path("api/auth/", include("apps.authentication.urls")),
    path("api/tasks/", include("apps.tasks.urls")),
    path("api/facilities/", include("apps.facilities.urls")),
    path("api/notes/", include("apps.notes.urls")),
    path("api/discussions/", include("apps.discussions.urls")),
    path("api/events/", include("apps.events.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
