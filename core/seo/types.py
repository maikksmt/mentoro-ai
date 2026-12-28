from dataclasses import dataclass, field


@dataclass
class AltHref:
    lang: str
    url: str


@dataclass
class SeoMeta:
    title: str
    description: str
    #: When the published version last changed, ISO 8601.
    date: str
    author: str
    og_type: str
    canonical: str
    robots: str = "index,follow"
    og_image: str | None = None
    alternates: list[AltHref] = field(default_factory=list)
    #: What this page is about.
    json_ld: dict | None = None
    #: First publication, ISO 8601.
    published: str = ""
    #: What stands around it: publisher, website, breadcrumbs (core/seo/schema.py).
    json_ld_site: dict | None = None

    @property
    def is_indexable(self) -> bool:
        return "noindex" not in self.robots
