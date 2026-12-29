from urllib.parse import urlencode

from django.utils.translation import gettext as _

from core.seo.context import defaults
from core.seo.schema import site_graph
from core.seo.types import AltHref, SeoMeta


class SeoMixin:
    """
    One description of a page for search engines, previews and AI search.

    What the address asks for decides what may be indexed: a list and each of its
    further pages, under their own address. Searches and filters are views of the
    same entries and are not, unless the view names them in ``indexable_query``.
    Parameters unknown here, such as those of a campaign, change nothing.
    """

    NOINDEX_QUERY_KEYS = frozenset({
        "category",
        "free",
        "letter",
        "q",
        "search",
        "sort",
        "template",
        "tool",
        "topic",
        "type",
    })

    def _address(self, request, indexable: dict[str, str]) -> tuple[bool, dict[str, str], int]:
        """Whether the address may be indexed, what belongs to it, which page it is."""
        filters = {key for key in self.NOINDEX_QUERY_KEYS if request.GET.get(key)}
        if any(request.GET.get(key) != value for key, value in indexable.items()) or filters - set(indexable):
            return False, {}, 1
        page = request.GET.get("page", "1") if getattr(self, "paginate_by", None) else "1"
        if not page.isdecimal():
            return False, {}, 1
        number = int(page)
        return True, {**indexable, **({"page": str(number)} if number > 1 else {})}, number

    def build_seo(self, request, *, title, description, canonical, published=None, date=None, author=None,
                  og_type="website", og_image=None, alternates=None, json_ld=None, robots=None, crumbs=None,
                  indexable_query: dict[str, str] | None = None) -> SeoMeta:
        may_index, query, page = self._address(request, indexable_query or {})
        if robots is None:
            robots = "index,follow" if may_index else "noindex,follow"
        if query:
            canonical = f"{canonical}?{urlencode(query)}"
        if page > 1:
            title = _("%(title)s – page %(number)d") % {"title": title, "number": page}
        alts = [a if isinstance(a, AltHref) else AltHref(**a) for a in (alternates or [])]
        if not may_index or page > 1:
            # Page 2 in German lists other entries than page 2 in English.
            alts = []

        return SeoMeta(
            title=title, description=description, author=author or "",
            date=date.isoformat() if date else "", published=published.isoformat() if published else "",
            og_type=og_type, canonical=canonical, robots=robots,
            og_image=og_image, alternates=alts, json_ld=json_ld,
            json_ld_site=site_graph(crumbs),
        )

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        if "seo" not in ctx:
            ctx["seo"] = defaults(self.request)
        return ctx
