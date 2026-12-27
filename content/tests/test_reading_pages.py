"""Parts every detail page shares: author and dates, and the outline."""
from __future__ import annotations

import re

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone, translation

from core.models.editorial import EditorialWorkflowMixin
from core.richtext.outline import RESERVED_IDS
from guides.models import Guide, GuideSection


class DetailPageTests(TestCase):
    def setUp(self):
        # A request to /de/ in an earlier test leaves German active.
        translation.activate("en")

    def _guide(self, body="<p>Text</p>", author=None, sections=0):
        guide = Guide.objects.create(
            status=EditorialWorkflowMixin.STATUS_PUBLISHED, published_at=timezone.now(), author=author
        )
        guide.create_translation("en", slug="reading-en", title="Reading", intro="<p>Intro</p>", body=body)
        for number in range(1, sections + 1):
            GuideSection.objects.create(guide=guide, order=number).create_translation(
                "en", title=f"Step {number}", body="<p>Text</p>"
            )
        return guide

    def _html(self, guide):
        response = self.client.get(guide.get_absolute_url(language="en"))
        self.assertEqual(response.status_code, 200)
        return response.content.decode()

    def test_a_guide_without_an_author_is_shown_without_an_empty_author_line(self):
        self.assertNotIn("Author:", self._html(self._guide()))

    def test_the_author_is_named(self):
        author = get_user_model().objects.create_user("ada", first_name="Ada", last_name="Lovelace")
        self.assertIn("Ada Lovelace", self._html(self._guide(author=author)))

    def test_a_long_guide_gets_an_outline_whose_links_all_lead_somewhere(self):
        html = self._html(self._guide(body="<h2>Before you start</h2><p>Text</p>", sections=3))
        self.assertIn("data-outline", html)
        for anchor in ("before-you-start", "step-1", "step-2", "step-3"):
            with self.subTest(anchor=anchor):
                self.assertIn(f'href="#{anchor}"', html)
                self.assertEqual(html.count(f'id="{anchor}"'), 1)

    def test_a_short_guide_has_none(self):
        self.assertNotIn("data-outline", self._html(self._guide(sections=1)))

    def test_every_id_of_the_page_frame_is_reserved(self):
        html = self._html(self._guide(author=get_user_model().objects.create_user("ada")))
        frame = set(re.findall(r'\sid="([^"]+)"', html))
        self.assertIn("main-content", frame)
        self.assertEqual(frame - RESERVED_IDS, set())
