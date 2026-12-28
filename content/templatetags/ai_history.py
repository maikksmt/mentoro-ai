"""Building blocks for the chapter texts of the page "History of AI"."""

from django import template
from django.template.loader import render_to_string
from django.templatetags.static import static
from django.utils.html import format_html, format_html_join
from django.utils.translation import gettext as _

from content.ai_history.images import IMAGES_BY_ID
from content.ai_history.people import PROFILES_BY_ID
from content.ai_history.sources import SOURCES, SOURCES_BY_ID

register = template.Library()

#: Width of a picture in the layout, for the browser's choice of file
_SIZES = {
    "hero": "(min-width: 1280px) 38rem, (min-width: 1024px) 50vw, 100vw",
    "text": "(min-width: 768px) 40rem, 100vw",
    "margin": "(min-width: 1280px) 18rem, (min-width: 480px) 20rem, 100vw",
    "portrait": "4.5rem",
}

_NUMBERS = {source.id: number for number, source in enumerate(SOURCES, start=1)}


@register.simple_tag
def cite(*source_ids):
    """Numbers that lead to the entries of the source list; takes ids or one tuple of ids."""
    if source_ids and isinstance(source_ids[0], tuple):
        source_ids = source_ids[0]
    links = format_html_join(
        ", ",
        '<a href="#source-{}" aria-label="{}">{}</a>',
        (
            (
                source_id,
                _("Source %(number)s: %(authors)s") % {
                    "number": _NUMBERS[source_id], "authors": SOURCES_BY_ID[source_id].authors,
                },
                _NUMBERS[source_id],
            )
            for source_id in source_ids
        ),
    )
    return format_html('<sup class="history-cite">{}</sup>', links)


@register.filter
def source_number(source_id):
    return _NUMBERS[source_id]


def _srcset(image, extension):
    return ", ".join(f"{static(image.path(width, extension))} {width}w" for width in image.widths)


@register.inclusion_tag("content/ai_history/_picture.html")
def picture(image_id, eager=False):
    image = IMAGES_BY_ID[image_id]
    return {
        "image": image,
        # Portraits are so small that AVIF gains nothing; there is no such file.
        "avif": _srcset(image, "avif") if image.layout != "portrait" else "",
        "webp": _srcset(image, "webp"),
        "src": static(image.path(image.widths[-1], "webp")),
        "sizes": _SIZES[image.layout],
        "eager": eager,
    }


@register.inclusion_tag("content/ai_history/_figure.html")
def figure(image_id, eager=False):
    return {"image": IMAGES_BY_ID[image_id], "eager": eager}


@register.simple_tag
def graphic(name):
    return render_to_string(f"content/ai_history/graphics/{name}.html", {"name": name})


@register.inclusion_tag("content/ai_history/_people.html")
def people(*profile_ids):
    return {
        "profiles": [
            (profile, IMAGES_BY_ID[profile.image] if profile.image else None)
            for profile in (PROFILES_BY_ID[profile_id] for profile_id in profile_ids)
        ]
    }


@register.inclusion_tag("content/ai_history/_credit.html")
def credit(image):
    return {"image": image}


@register.simple_block_tag
def turning(content, title):
    """A turning point, set apart from the running text."""
    return format_html(
        '<aside class="history-turning"><h4><span>{}</span> {}</h4>{}</aside>',
        _("Turning point:"), title, content,
    )
