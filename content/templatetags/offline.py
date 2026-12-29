from django import template
from django.urls import reverse

from content.views.offline import is_public

register = template.Library()


@register.simple_tag(takes_context=True)
def service_worker(context) -> str:
    """Address of the worker, on the pages it can help with. Empty everywhere else."""
    request = context.get("request")
    return reverse("service-worker") if request and is_public(request.path) else ""
