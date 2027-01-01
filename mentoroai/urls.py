# GPL-3.0-or-later, with additional terms under its section 7 (c) and (e): docs/BRAND_ASSETS_LICENSE.md
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.contrib.sitemaps.views import sitemap
from django.http import HttpResponse, HttpResponseRedirect
from django.templatetags.static import static as static_url
from django.urls import include, path, re_path
from django.views.generic import RedirectView, TemplateView
from django.views.i18n import JavaScriptCatalog

from accounts.views import AccountDashboardView
from content.views.about import AboutView
from content.views.offline import offline_view, service_worker_view
from content.views.seo_check import seo_check_view
from content.views.what_to_find import WhatToFindView
from core.feeds import LatestContentAtom, LatestContentRss
from core.sitemaps import (
    AiHistorySitemap,
    GlossaryIndexSitemap,
    GlossaryTermSitemap,
    GuideSitemap,
    LegalSitemap,
    OverviewSitemap,
    PromptSitemap,
    PromptStudioSitemap,
    ToolCategorySitemap,
    ToolSitemap,
    UseCaseSitemap,
)
from core.views_i18n import ProjectCatalog, set_language_smart

sitemaps = {
    "overviews": OverviewSitemap,
    "guides": GuideSitemap,
    "prompt-studio": PromptStudioSitemap,
    "prompts": PromptSitemap,
    "usecases": UseCaseSitemap,
    "tools": ToolSitemap,
    "tool-categories": ToolCategorySitemap,
    "ai-history": AiHistorySitemap,
    "glossary-index": GlossaryIndexSitemap,
    "glossary-terms": GlossaryTermSitemap,
    "legal": LegalSitemap,
}

urlpatterns = [
    path("i18n/setlang/", set_language_smart, name="set_language"),
    path("jsi18n/", JavaScriptCatalog.as_view(packages=["content", ]), name="javascript-catalog", ),
    path("filer/", include("filer.urls")),
    path("accounts/", include("allauth.urls")),
    path("admin/", admin.site.urls),
    path("ops/seo-check/", seo_check_view, name="ops_seo_check"),
    path("health/", lambda request: HttpResponse("OK"), name="healthcheck"),
    path("robots.txt", TemplateView.as_view(template_name="robots.txt", content_type="text/plain", ),
         name="robots", ),
    path("sitemap.xml", TemplateView.as_view(template_name="sitemap_index.xml", content_type="application/xml"),
         name="sitemap-index"),
    path("service-worker.js", service_worker_view, name="service-worker"),
    # Some crawlers ask for it here, whatever the pages say.
    path("favicon.ico", lambda request: HttpResponseRedirect(static_url("img/favicon.ico")), name="favicon"),
]

if settings.INDEXNOW_KEY:
    # Proves that the key belongs to this website (docs/SEO_GEO.md).
    urlpatterns += [
        path(f"{settings.INDEXNOW_KEY}.txt",
             lambda request: HttpResponse(settings.INDEXNOW_KEY, content_type="text/plain"), name="indexnow-key"),
    ]

urlpatterns += i18n_patterns(
    # Below the language prefix, so it speaks the language of the page.
    path("jsi18n/", ProjectCatalog.as_view(), name="project-javascript-catalog"),
    path("", include(("content.urls", "content"), namespace="content")),
    path("guides/", include("guides.urls", namespace="guides")),
    path("glossary/", include("glossary.urls", namespace="glossary")),
    path("prompts/", include("prompts.urls", namespace="prompts")),
    path("prompt-studio/", include("prompt_studio.urls", namespace="prompt_studio")),
    path("usecases/", include("usecases.urls", namespace="usecases")),
    path("catalog/", include("catalog.urls")),
    # Retired; answers 410
    path("compare/", include("compare.urls")),
    path("search/", include("search.urls", namespace="search")),
    path("what-to-find/", WhatToFindView.as_view(), name="what-to-find"),
    path("about/", AboutView.as_view(), name="about"),
    path("newsletter/", include("newsletter.urls")),
    path("studio/", include("studio.urls", namespace="studio")),
    # Bookmarks and old links from before the Studio
    path("editorial/me/content/", RedirectView.as_view(pattern_name="studio:content")),
    path("editorial/review/", RedirectView.as_view(pattern_name="studio:reviews")),
    path("editorial/layout-examples/", RedirectView.as_view(pattern_name="studio:layout_examples")),
    path("account/dashboard/", AccountDashboardView.as_view(), name="account_dashboard"),

    # path("api/", include("api.urls")),
    path("legal/", include("content.urls_legal")),
    path("sitemap.xml", sitemap, {"sitemaps": sitemaps}, name="sitemap", ),
    path("offline/", offline_view, name="offline"),
    path("feed/rss.xml", LatestContentRss(), name="feed-rss"),
    path("feed/atom.xml", LatestContentAtom(), name="feed-atom"),
)

if "rosetta" in settings.INSTALLED_APPS:
    urlpatterns += [re_path(r"^rosetta/", include("rosetta.urls"))]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
