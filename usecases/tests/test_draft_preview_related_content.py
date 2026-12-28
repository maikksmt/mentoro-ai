"""
Beta 11.8 group G: Related Content inside the preview.

The preview shows the same suggestions as the public page
(``core.services.page_suggestions``). This module proves that they stay public
data there; the rules themselves are tested in core/tests/test_connections.py.
"""
from django.conf import settings
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from catalog.models import Tool
from usecases.tests.draft_preview_fixtures import (
    add_translation,
    archive,
    make_draft_usecase,
    make_user,
    publish,
    save_translation_edit,
)


def preview_url(usecase_pk, language_code="en"):
    return reverse("studio:content_preview", args=["usecases", usecase_pk, language_code])


class RelatedContentInThePreviewTests(TestCase):
    def setUp(self):
        translation.activate(settings.LANGUAGE_CODE)
        self.addCleanup(translation.activate, settings.LANGUAGE_CODE)
        self.editor = make_user("related-preview-editor", group="Editor")
        self.client.force_login(self.editor)
        self.tool = Tool.objects.create(slug="shared-by-all")

    def make(self, **values):
        """All use cases here share a tool, so they would suggest each other."""
        usecase = make_draft_usecase(self.editor, **values)
        usecase.tools.add(self.tool)
        return usecase

    def test_related_cards_use_live_candidate_values_and_live_slugs(self):
        source = self.make(
            slug="related-source-en", title="Related Source"
        )
        source = publish(source, self.editor)

        cand = self.make(
            slug="related-cand-live-en", title="Related Cand Live"
        )
        cand = publish(cand, self.editor)
        save_translation_edit(cand, "en", title="Related Cand Draft Title")

        html = self.client.get(preview_url(source.pk)).content.decode()
        self.assertIn("Related Cand Live", html)
        self.assertNotIn("Related Cand Draft Title", html)
        self.assertIn("/en/usecases/related-cand-live-en/", html)

    def test_archived_candidate_is_excluded_from_the_preview_related_cards(self):
        source = self.make(
            slug="related-archived-source-en", title="Related Archived Source"
        )
        source = publish(source, self.editor)

        archived_cand = self.make(
            slug="related-archived-cand-en", title="Archived Related Candidate"
        )
        archived_cand = publish(archived_cand, self.editor)
        archive(archived_cand, self.editor)

        html = self.client.get(preview_url(source.pk)).content.decode()
        self.assertNotIn("Archived Related Candidate", html)

    def test_never_published_candidate_is_excluded_from_the_preview_related_cards(self):
        source = self.make(
            slug="related-neverpub-source-en", title="Related NeverPub Source"
        )
        source = publish(source, self.editor)

        self.make(
            slug="related-neverpub-cand-en", title="Never Published Related Candidate"
        )

        html = self.client.get(preview_url(source.pk)).content.decode()
        self.assertNotIn("Never Published Related Candidate", html)

    def test_candidate_without_a_live_snapshot_in_the_preview_language_is_excluded(self):
        source = self.make(
            slug="related-nosnap-source-en", title="Related NoSnap Source"
        )
        source = publish(source, self.editor)

        cand = self.make(
            slug="related-nosnap-cand-en", title="Related NoSnap Cand EN"
        )
        cand = publish(cand, self.editor)
        add_translation(
            cand, "de", slug="related-nosnap-cand-de", title="Related NoSnap Cand DE Draft"
        )

        html = self.client.get(preview_url(source.pk, "de")).content.decode()
        self.assertNotIn("Related NoSnap Cand DE Draft", html)

    def test_the_draft_being_previewed_does_not_decide_what_is_suggested(self):
        """The suggestions follow what is online, for the page itself too."""
        source = publish(self.make(slug="related-draft-source-en", title="Related Draft Source"), self.editor)
        publish(self.make(slug="related-draft-cand-en", title="Related Draft Cand"), self.editor)
        source.tools.clear()

        html = self.client.get(preview_url(source.pk)).content.decode()
        self.assertIn("Related Draft Cand", html)

    def test_related_cards_never_link_to_a_preview_url(self):
        """Scoped to the "Similar practical examples" section specifically: the page
        chrome from base.html (shared with the public site) legitimately
        reflects the current request path elsewhere - e.g. the logout
        form's ``next`` hidden field - which is expected to contain the
        admin preview URL while previewing. That is not a related-content
        leak; only the related cards themselves must never link there."""
        source = self.make(
            slug="related-nopreview-source-en", title="Related NoPreview Source"
        )
        source = publish(source, self.editor)
        cand = self.make(
            slug="related-nopreview-cand-en", title="Related NoPreview Cand"
        )
        publish(cand, self.editor)

        html = self.client.get(preview_url(source.pk)).content.decode()
        start = html.index("Similar practical examples")
        end = html.index("</section>", start)
        related_section = html[start:end]
        self.assertIn("Related NoPreview Cand", related_section)
        self.assertNotIn("/preview/", related_section)
