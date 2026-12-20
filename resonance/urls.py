from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse
from django.urls import include, path

from instruments.sitemaps import SITEMAPS
from instruments.views_limba import CatalogJs

urlpatterns = [
    path("admin/", admin.site.urls),
    # lab 9: the sitemap, and robots.txt, which tells search engines where it is
    path("sitemap.xml", sitemap, {"sitemaps": SITEMAPS}, name="django.contrib.sitemaps.views.sitemap"),
    path("robots.txt", lambda request: HttpResponse(
        f"User-agent: *\nDisallow: /admin/\nSitemap: {request.build_absolute_uri('/sitemap.xml')}\n",
        content_type="text/plain",
    )),
    # lab 11, task 8: /i18n/setlang/, where the footer's language buttons send the chosen language
    path("i18n/", include("django.conf.urls.i18n")),
    # the scripts' texts in a language, /jsi18n/ro/ (here, not among the shop's pages: it isn't a visit)
    path("jsi18n/<str:limba>/", CatalogJs.as_view(), name="catalog_js"),
    # The shop lives at the site's root, so its pages are /, /info, ...
    path("", include("instruments.urls")),
]

# While developing (DEBUG=true), Django itself serves the uploaded files from /media/.
# static() returns nothing when DEBUG is off: on a real server, the web server does it.
urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

# Lab 8: a PermissionDenied anywhere gets the site's 403 page, counted in the session (instruments/interzis.py)
handler403 = "instruments.interzis.eroare_403"
