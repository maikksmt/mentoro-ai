"""The starter guide's former address keeps working after its slug changed."""
from django.test import TestCase
from django.utils import timezone

from core.models.editorial import EditorialWorkflowMixin
from guides.models import Guide


def make_guide(slug, *, is_starter=False):
    guide = Guide.objects.create(
        status=EditorialWorkflowMixin.STATUS_PUBLISHED, published_at=timezone.now(), is_starter=is_starter,
    )
    for language in ("en", "de"):
        guide.create_translation(language, slug=f"{slug}-{language}", title=slug, intro="i", body="b")
    return guide


class FormerStarterAddressTests(TestCase):
    def test_it_leads_to_the_starter_guide_in_the_same_language(self):
        make_guide("other")
        make_guide("beginners", is_starter=True)
        for language in ("en", "de"):
            response = self.client.get(f"/{language}/guides/start-guide-{language}/")
            self.assertRedirects(response, f"/{language}/guides/beginners-{language}/", status_code=301)

    def test_a_guide_with_that_address_comes_first(self):
        make_guide("start-guide", is_starter=True)
        self.assertEqual(self.client.get("/en/guides/start-guide-en/").status_code, 200)

    def test_other_addresses_stay_missing(self):
        self.assertEqual(self.client.get("/en/guides/start-guide-en/").status_code, 404)
        make_guide("beginners", is_starter=True)
        self.assertEqual(self.client.get("/en/guides/start-guide-de/").status_code, 404)
        self.assertEqual(self.client.get("/en/guides/gone/").status_code, 404)
