from django.contrib import admin
from django.urls import path, include, re_path
from django.conf import settings
from django.conf.urls.static import static
from django.http import HttpResponse
from django.views.static import serve
from django.views.generic import RedirectView
import os

# Serve frontend HTML files directly from Django
FRONTEND_DIR = os.path.normpath(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), '..', 'frontend'))


def serve_frontend(request, path=''):
    """Serve static frontend files, returning custom 404.html with HTTP 404 when missing."""
    clean_path = (path or '').lstrip('/')
    full_path = os.path.normpath(os.path.join(FRONTEND_DIR, clean_path))
    if not full_path.startswith(FRONTEND_DIR):
        return custom_404(request)
    if os.path.isdir(full_path):
        index_candidate = os.path.join(full_path, 'index.html')
        if os.path.isfile(index_candidate):
            return serve(request, os.path.join(clean_path, 'index.html').replace('\\', '/'), document_root=FRONTEND_DIR)
    if os.path.isfile(full_path):
        return serve(request, clean_path, document_root=FRONTEND_DIR)
    return custom_404(request)


def custom_404(request, exception=None):
    not_found_path = os.path.join(FRONTEND_DIR, '404.html')
    if os.path.isfile(not_found_path):
        with open(not_found_path, 'r', encoding='utf-8') as f:
            return HttpResponse(f.read(), status=404, content_type='text/html; charset=utf-8')
    return HttpResponse('<h1>404 - Page Not Found</h1>', status=404)


handler404 = 'placement_arena.urls.custom_404'

urlpatterns = [
    # Root redirect to dashboard landing page
    path('', RedirectView.as_view(url='/dashboard/index.html', permanent=False)),
    path('admin/', admin.site.urls),

    # API endpoints
    path('api/auth/', include('authentication.urls')),
    path('api/exams/', include('exams.urls')),
    path('api/questions/', include('questions.urls')),
    path('api/coding/', include('coding.urls')),
    path('api/leaderboard/', include('leaderboard.urls')),
    path('api/analytics/', include('analytics.urls')),
    path('api/violations/', include('warnings_log.urls')),
    path('api/admin-panel/', include('placement_arena.admin_api_urls')),
    path('api/communication/', include('communication.urls')),

    # Serve frontend HTML & SEO files (excluding api, admin, static, media paths)
    re_path(r'^(?!(api|admin|static|media)/)(?P<path>.*)$', serve_frontend),
]

urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
