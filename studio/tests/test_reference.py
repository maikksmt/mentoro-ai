"""Catalogue, glossary, categories and tags."""
import json
from datetime import timedelta

from django.contrib.auth.models import Permission
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation
from reversion.models import Version
from taggit.models import Tag

from catalog.models import AffiliateProgram, Category, PricingTier, Tool
from compare.models import ComparisonToolEntry
from core.reference_revisions import current_payload
from core.richtext.blueprints import blueprint_html
from glossary.models import GlossaryTerm
from studio.tests.helpers import (
    form_data,
    make_content,
    make_people,
    make_stored_comparison,
    make_tool,
    make_user,
    signed_in,
    text_of,
)

NAMES = ("tools", "categories", "glossary", "tags")


class ReferenceTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")
        self.client.force_login(self.admin)

    def save(self, url, **changes):
        data = form_data(self.client.get(url))
        return self.client.post(url, {**data, **{name.replace("__", "-"): value for name, value in changes.items()}})


class AccessTests(ReferenceTestCase):
    def objects(self):
        category = Category.objects.create()
        category.create_translation("en", name="C", slug="c")
        return {
            "tools": make_tool(), "categories": category, "tags": Tag.objects.create(name="t"),
            "glossary": GlossaryTerm.objects.create(term="T", slug="t", language="en", short_definition="d"),
        }

    def test_authors_and_editors_gain_nothing(self):
        for name, obj in self.objects().items():
            urls = [reverse(f"studio:{name}"), reverse(f"studio:{name}_new"),
                    reverse(f"studio:{name}_edit", args=(obj.pk,)), reverse(f"studio:{name}_delete", args=(obj.pk,))]
            for person in (self.author, self.editor):
                client = signed_in(person)
                for url in urls:
                    for method in ("get", "post"):
                        with self.subTest(person=person.username, url=url, method=method):
                            self.assertEqual(getattr(client, method)(url).status_code, 403)
            self.assertTrue(type(obj).objects.filter(pk=obj.pk).exists())

    def test_model_permissions_decide_as_they_did_in_the_admin(self):
        tool = make_tool()
        person = make_user("catalogue")
        client = signed_in(person)
        edit_url, new, delete = (
            reverse("studio:tools_edit", args=(tool.pk,)), reverse("studio:tools_new"),
            reverse("studio:tools_delete", args=(tool.pk,)),
        )

        def grant(codename):
            person.user_permissions.add(Permission.objects.get(codename=codename, content_type__app_label="catalog"))

        self.assertEqual(client.get(edit_url).status_code, 403)
        grant("view_tool")
        self.assertEqual([client.get(url).status_code for url in (edit_url, new, delete)], [200, 403, 403])
        self.assertEqual(client.post(edit_url, {}).status_code, 403)
        grant("change_tool")
        data = form_data(client.get(edit_url))
        self.assertEqual(client.post(edit_url, {**data, "text-name": "Renamed"}).status_code, 302)
        self.assertEqual([client.get(url).status_code for url in (new, delete)], [403, 403])
        self.assertEqual(client.get(reverse("studio:categories")).status_code, 403)
        self.assertEqual(client.get(reverse("studio:content")).status_code, 403)
        self.assertRedirects(client.get(reverse("studio:dashboard")), reverse("studio:tools"))


class ToolTests(ReferenceTestCase):
    def test_create_with_plans_and_affiliate_data(self):
        url = reverse("studio:tools_new") + "?content=en"
        response = self.save(url, **{
            "text-name": "New Tool", "settings-languages": "en, de, +",
            "settings-pricing_model": "subscription", "settings-free_tier": "on",
            "tier": ["new-a"], "tier-new-a-name": "Pro", "tier-new-a-price_month": "20",
            "tier-new-a-feature_lines": "Fast\n\nMore", "affiliate": ["new-b"], "affiliate-new-b-network": "Net",
            "affiliate-new-b-commission_type": "flat", "affiliate-new-b-cookie_days": "30", "affiliate-new-b-program_url": "https://example.com/", "affiliate-new-b-tracking_note": "internal",
        })
        self.assertEqual(response.status_code, 302)
        tool = Tool.objects.get()
        self.assertEqual((tool.slug, tool.language_support, tool.free_tier), ("new-tool", ["en", "de", "+"], True))
        self.assertEqual(text_of(tool.pricing.get()).features, ["Fast", "More"])
        self.assertEqual(tool.affiliates.get().network, "Net")
        self.assertNotContains(self.client_class().get(tool.get_absolute_url()), "internal")
        self.assertEqual(Version.objects.get_for_object(tool).count(), 1)

    def edit_url(self, tool):
        return reverse("studio:tools_edit", args=(tool.pk,)) + "?content=en"

    def test_what_is_no_longer_edited_is_neither_offered_nor_lost(self):
        tool = make_tool()
        tool.tags.add("Chat")
        Tool.objects.filter(pk=tool.pk).update(rating="4.5", pricing_model="subscription")
        data = form_data(self.client.get(self.edit_url(tool)))
        self.assertFalse({"settings-rating", "settings-tags"} & set(data))
        self.save(self.edit_url(tool), **{"text-name": "Renamed", "settings-rating": "1", "settings-tags": "x"})
        tool = Tool.objects.get(pk=tool.pk)
        self.assertEqual((text_of(tool).name, str(tool.rating), list(tool.tags.names())), ("Renamed", "4.5", ["Chat"]))

    def test_freemium_is_only_offered_where_it_is_stored(self):
        tool = make_tool()
        option = '<option value="freemium"'
        self.assertNotContains(self.client.get(self.edit_url(tool)), option)
        Tool.objects.filter(pk=tool.pk).update(pricing_model="freemium")
        self.assertContains(self.client.get(self.edit_url(tool)), option)

    def test_who_edits_tools_says_whether_they_take_prompts(self):
        tool, decided = make_tool("Open tool"), make_tool("Decided tool")
        self.save(self.edit_url(decided), **{"settings-prompt_input": "no"})
        self.assertTrue(Tool.objects.get(pk=decided.pk).takes_no_prompts)
        self.assertContains(self.client.get(self.edit_url(tool)), "Not classified yet")
        everything = self.client.get(reverse("studio:tools"))
        self.assertContains(everything, "takes no prompts")
        self.assertContains(everything, "Open tool")
        still_open = self.client.get(reverse("studio:tools") + "?prompts=open")
        self.assertContains(still_open, "Open tool")
        self.assertNotContains(still_open, "Decided tool")
        self.assertEqual(self.save(self.edit_url(tool), **{"settings-prompt_input": "maybe"}).status_code, 422)

    def test_the_narrowed_list_keeps_its_choice_when_paging(self):
        for _number in range(26):
            make_tool()
        first_page = self.client.get(reverse("studio:tools") + "?prompts=open&q=Tool")
        self.assertContains(first_page, "?q=Tool&amp;prompts=open&amp;page=2")

    def test_a_free_pricing_model_sets_the_free_mark(self):
        tool = make_tool()
        self.save(self.edit_url(tool), **{"settings-pricing_model": "free"})
        self.assertTrue(Tool.objects.get(pk=tool.pk).free_tier)

    def test_languages_get_one_spelling_and_unknown_codes_are_refused(self):
        tool = make_tool()
        self.save(self.edit_url(tool), **{"settings-languages": "+, EN, jp, en, Latin"})
        self.assertEqual(Tool.objects.get(pk=tool.pk).language_support, ["en", "ja", "Latin", "+"])
        response = self.save(self.edit_url(tool), **{"settings-languages": "en, qq"})
        self.assertContains(response, "“qq” is not a known language code", status_code=422)

    def test_a_hidden_tool_shows_from_when_it_is_visible(self):
        tool = make_tool()
        self.assertFalse(self.client.get(self.edit_url(tool)).context["editor"].settings.technical_open)
        Tool.objects.filter(pk=tool.pk).update(published_at=timezone.now() + timedelta(days=30))
        self.assertTrue(self.client.get(self.edit_url(tool)).context["editor"].settings.technical_open)
        self.assertContains(self.client.get(reverse("studio:tools")), "hidden until")

    def test_editing_one_language_keeps_the_other(self):
        tool = make_tool("Both")
        tier = PricingTier.objects.create(tool=tool)
        tier.create_translation("en", name="Pro", features=["a"])
        url = reverse("studio:tools_edit", args=(tool.pk,))
        self.assertEqual(self.save(url + "?content=de", **{"text-name": "Beide"}).status_code, 302)
        tool, tier = Tool.objects.get(pk=tool.pk), PricingTier.objects.get(pk=tier.pk)
        self.assertEqual((text_of(tool).name, text_of(tool, "de").name), ("Both", "Beide"))
        self.assertEqual(list(tier.get_available_languages()), ["en"])

    def test_foreign_plans_are_refused(self):
        mine, other = make_tool(), make_tool()
        tier = PricingTier.objects.create(tool=other)
        response = self.save(reverse("studio:tools_edit", args=(mine.pk,)), tier=[str(tier.pk)])
        self.assertEqual(response.status_code, 400)
        self.assertEqual(PricingTier.objects.get().tool, other)

    def test_conflict_keeps_input_and_can_be_overruled(self):
        tool = make_tool()
        url = reverse("studio:tools_edit", args=(tool.pk,)) + "?content=en"
        old = form_data(self.client.get(url))
        self.save(url, **{"text-name": "First"})
        response = self.client.post(url, {**old, "text-name": "Second"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(text_of(tool).name, "First")
        self.client.post(url, form_data(response))
        self.assertEqual(text_of(tool).name, "Second")

    def test_tool_used_in_a_comparison_cannot_be_deleted(self):
        tool = make_tool()
        make_stored_comparison(self.author, tools=[tool], title="Uses it")
        url = reverse("studio:tools_delete", args=(tool.pk,))
        self.assertContains(self.client.get(url), "Uses it")
        self.assertRedirects(self.client.post(url), url)
        self.assertTrue(Tool.objects.filter(pk=tool.pk).exists())
        self.assertEqual(ComparisonToolEntry.objects.count(), 1)

    def test_unused_tool_goes_with_its_plans_and_content_stays(self):
        tool = make_tool()
        PricingTier.objects.create(tool=tool)
        AffiliateProgram.objects.create(tool=tool, network="n", program_url="https://example.com/")
        prompt = make_content("prompts", self.author, tools=[tool])
        self.client.post(reverse("studio:tools_delete", args=(tool.pk,)))
        self.assertFalse(Tool.objects.exists() or PricingTier.objects.exists() or AffiliateProgram.objects.exists())
        self.assertTrue(type(prompt).objects.filter(pk=prompt.pk).exists())
        self.assertTrue(Version.objects.get_deleted(Tool).exists())


class GlossaryTests(ReferenceTestCase):
    def term(self, language, text, **extra):
        return GlossaryTerm.objects.create(term=text, slug=text.lower(), language=language, short_definition="d", **extra)

    def test_missing_language_joins_the_same_group(self):
        term = self.term("en", "Prompt")
        url = reverse("studio:glossary_edit", args=(term.pk,)) + "?content=de"
        self.assertEqual(self.save(url, **{"settings-term": "Eingabe", "settings-short_definition": "x"}).status_code, 302)
        german = GlossaryTerm.objects.get(language="de")
        self.assertEqual((german.translation_group, german.slug), (term.translation_group, "eingabe"))

    def test_a_missing_language_starts_with_the_topic_of_that_language(self):
        both = self.term("en", "Token", category="Language")
        self.term("de", "Token", category="Sprache", translation_group=both.translation_group)
        for topic, expected in (("Language", "Sprache"), ("Only English", ""), ("", "")):
            with self.subTest(topic=topic):
                term = self.term("en", f"Term {topic or 'none'}", category=topic)
                page = self.client.get(reverse("studio:glossary_edit", args=(term.pk,)) + "?content=de")
                self.assertEqual(form_data(page)["settings-category"], [expected])

    def test_a_second_entry_with_the_same_name_is_refused(self):
        self.term("en", "Model")
        german = self.term("de", "Modell")
        response = self.save(reverse("studio:glossary_new") + "?content=en", **{"settings-term": "  model", "settings-short_definition": "x"})
        self.assertContains(response, "already exists", status_code=422)
        # The other language may use the word, and an entry keeps its own name.
        url = reverse("studio:glossary_edit", args=(german.pk,)) + "?content=de"
        self.assertEqual(self.save(url, **{"settings-term": "Model"}).status_code, 302)
        self.assertEqual(self.save(url, **{"settings-short_definition": "y"}).status_code, 302)

    def test_existing_terms_can_be_linked_and_unlinked(self):
        english, german = self.term("en", "Model"), self.term("de", "Modell")
        url = reverse("studio:glossary_edit", args=(german.pk,)) + "?content=de"
        self.save(url, **{"settings-translation_of": str(english.pk)})
        german.refresh_from_db()
        self.assertEqual(german.translation_group, english.translation_group)
        self.save(url, **{"settings-translation_of": ""})
        german.refresh_from_db()
        self.assertNotEqual(german.translation_group, english.translation_group)

    def test_term_already_linked_elsewhere_is_not_offered(self):
        english, german = self.term("en", "Model"), self.term("de", "Modell")
        self.term("de", "Vorbild", translation_group=english.translation_group)
        url = reverse("studio:glossary_edit", args=(german.pk,)) + "?content=de"
        self.assertEqual(self.save(url, **{"settings-translation_of": str(english.pk)}).status_code, 422)

    def test_same_address_in_one_language_is_refused(self):
        self.term("en", "Prompt")
        response = self.save(reverse("studio:glossary_new") + "?content=en", **{
            "settings-term": "Prompt", "settings-slug": "prompt", "settings-short_definition": "x"})
        self.assertEqual(response.status_code, 422)

    def test_adding_a_language_needs_the_right_to_add(self):
        term = self.term("en", "Prompt")
        person = make_user("terms")
        person.user_permissions.add(Permission.objects.get(codename="change_glossaryterm"))
        client = signed_in(person)
        url = reverse("studio:glossary_edit", args=(term.pk,)) + "?content=de"
        data = form_data(client.get(reverse("studio:glossary_edit", args=(term.pk,)) + "?content=en"))
        self.assertEqual(client.post(url, {**data, "content_language": "de"}).status_code, 403)
        self.assertEqual(GlossaryTerm.objects.count(), 1)


class ExplanationTests(ReferenceTestCase):
    """The explanation of a term is rich text, and online once it is saved."""

    OLDER = "<strong>Token</strong> sind Teile &amp; mehr: ü.\n<ul>\n<li>Eins</li>\n</ul>"
    FIELD = "settings-long_definition"

    def setUp(self):
        super().setUp()
        self.term = GlossaryTerm.objects.create(
            term="Token", slug="token", language="de", short_definition="d", long_definition=self.OLDER
        )
        self.url = reverse("studio:glossary_edit", args=(self.term.pk,)) + "?content=de"

    def stored(self):
        self.term.refresh_from_db()
        return self.term.long_definition

    def public(self):
        return self.client_class().get("/de/glossary/token/").content.decode()

    def test_only_the_explanation_has_the_editor(self):
        page = self.client.get(self.url)
        self.assertContains(page, 'data-richtext="full"', count=1)
        self.assertContains(page, "data-blueprints")
        self.assertContains(page, 'data-loading="', count=len(page.context["editor"].settings.fields))
        self.assertIn("data-richtext", page.context["editor"].settings["long_definition"].as_widget())
        self.assertNotIn("data-richtext", page.context["editor"].settings["short_definition"].as_widget())

    def test_an_older_text_opens_with_paragraphs_and_stays_as_it_is(self):
        """Somebody corrects the short definition; the editor sends the
        explanation in its own notation."""
        (opened,) = form_data(self.client.get(self.url))[self.FIELD]
        self.assertTrue(opened.startswith("<p><strong>Token</strong>"))
        for sent in (opened, opened.replace("ü", "&uuml;").replace("\n", "\r\n")):
            with self.subTest(sent=sent):
                self.assertEqual(self.save(self.url, **{"settings-short_definition": "neu", self.FIELD: sent}).status_code, 302)
                self.assertEqual(self.stored(), self.OLDER)
                self.assertEqual(self.term.short_definition, "neu")

    def test_formatted_text_is_saved_shown_and_opened_again(self):
        text = (
            "<h2>&Uuml;berblick</h2>\n<p>H<sub>2</sub>O, <em>kursiv</em>, <a href=\"https://example.org/\">Link</a></p>\n"
            "<table><tbody><tr><td>Zelle</td></tr></tbody></table>\n<blockquote><p>Zitat</p></blockquote>\n"
            "<pre class=\"language-python\"><code>a = 1\n\nb = 2</code></pre>"
        )
        self.save(self.url, **{self.FIELD: text})
        self.assertEqual(self.stored(), text.replace("&Uuml;", "Ü"))
        self.assertEqual(form_data(self.client.get(self.url))[self.FIELD], [self.stored()])
        for part in ("Überblick</h2>", "<sub>2</sub>", "Zelle", "Zitat", "a = 1\n\nb = 2"):
            self.assertIn(part, self.public())

    def test_an_emptied_editor_is_stored_as_empty(self):
        for empty in ("", "<p>&nbsp;</p>", "<p><br></p>"):
            self.save(self.url, **{self.FIELD: "<p>x</p>"})
            self.save(self.url, **{self.FIELD: empty})
            self.assertEqual(self.stored(), "")

    def test_a_forged_request_reaches_nobody(self):
        self.save(self.url, **{self.FIELD: (
            '<p onclick="alert(1)">Text</p><script>alert(2)</script><img src=x onerror=alert(3) alt="Bild">'
            '<a href="javascript:alert(4)">Link</a>'
        )})
        page = self.public()
        self.assertIn("Text", page)
        for trace in ("alert(1)", "<script>alert(2)", "alert(3)", "javascript:alert"):
            self.assertNotIn(trace, page)

    def test_html_written_as_text_is_saved_as_text(self):
        """An explanation of HTML shows tags. None of them may become one."""
        text = '<p>&Uuml;ber &LT;script&GT;alert(1)&LT;/script&GT; und <a href="/x/" title="&QUOT; onclick=&QUOT;alert(2)">Link</a></p>'
        self.save(self.url, **{self.FIELD: text})
        self.assertEqual(self.stored(), text.replace("&Uuml;", "Ü"))
        page = self.public()
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", page)
        self.assertNotIn("<script>alert(1)", page)
        self.assertNotRegex(page, r'<a [^>]*" onclick=')

    def test_examples_and_images_without_description_are_refused(self):
        for text in (blueprint_html("infobox_tip", "de"), '<p>x</p><img src="/media/new.png" alt="">'):
            with self.subTest(text=text[:40]):
                self.assertEqual(self.save(self.url, **{self.FIELD: text}).status_code, 422)
                self.assertEqual(self.stored(), self.OLDER)
        self.save(self.url, **{self.FIELD: '<p>x</p><img src="/media/new.png" alt="Ein Bild">'})
        self.assertIn("new.png", self.stored())

    def test_who_may_only_look_sees_the_text_and_no_editor(self):
        person = make_user("looks")
        person.user_permissions.add(Permission.objects.get(codename="view_glossaryterm"))
        client = signed_in(person)
        page = client.get(self.url)
        self.assertContains(page, "<li>Eins</li>")
        self.assertNotContains(page, "data-richtext")
        self.assertEqual(client.post(self.url, {self.FIELD: "<p>x</p>"}).status_code, 403)
        self.assertEqual(self.stored(), self.OLDER)

    def test_topics_in_use_are_offered_and_an_unlinked_twin_is_named(self):
        GlossaryTerm.objects.create(term="A", slug="a", language="de", short_definition="d", category="Sprache")
        GlossaryTerm.objects.create(term="B", slug="b", language="en", short_definition="d", category="Language")
        self.assertNotContains(self.client.get(self.url), "data-link-suggestion")
        GlossaryTerm.objects.create(term="Token (AI)", slug="token", language="en", short_definition="d")
        page = self.client.get(self.url)
        self.assertContains(page, '<option value="Sprache"></option>', html=True)
        self.assertNotContains(page, '<option value="Language"></option>', html=True)
        self.assertContains(page, "data-link-suggestion")

    def test_versions_show_formatting_and_only_real_changes(self):
        self.save(self.url, **{self.FIELD: "<p><strong>Token</strong> sind Teile &amp; mehr: ü.</p>\n<ul>\n<li>Zwei</li>\n</ul>"})
        first = Version.objects.get_for_object(self.term).order_by("pk").first()
        page = self.client.get(reverse("studio:glossary_version", args=(self.term.pk, first.pk)))
        self.assertContains(page, "<li>Eins</li>")
        self.assertNotContains(page, "&lt;strong")
        changes = page.context["changes"]
        self.assertEqual([change.label for change in changes], ["Detailed explanation"])
        self.client.post(
            reverse("studio:glossary_version", args=(self.term.pk, first.pk)), {"token": page.context["token"]}
        )
        self.assertEqual(self.stored(), self.OLDER)

    def test_an_old_version_with_unsafe_html_is_safe_everywhere(self):
        GlossaryTerm.objects.filter(pk=self.term.pk).update(long_definition="Alt<script>alert(1)</script>")
        self.save(self.url, **{self.FIELD: "<p>Neu</p>"})
        first = Version.objects.get_for_object(self.term).order_by("pk").first()
        url = reverse("studio:glossary_version", args=(self.term.pk, first.pk))
        page = self.client.get(url)
        self.assertNotContains(page, "<script>alert(1)")
        self.client.post(url, {"token": page.context["token"]})
        self.assertIn("Alt", self.stored())
        self.assertNotIn("<script>alert(1)", self.public())


class CategoryAndTagTests(ReferenceTestCase):
    def test_category_life_cycle(self):
        self.save(reverse("studio:categories_new") + "?content=en", **{"settings-name": "Images"})
        category = Category.objects.get()
        self.assertEqual(text_of(category).slug, "images")
        url = reverse("studio:categories_edit", args=(category.pk,))
        self.save(url + "?content=de", **{"settings-name": "Bilder"})
        self.assertEqual({row.name for row in category.translations.all()}, {"Images", "Bilder"})
        tool = make_tool()
        tool.categories.add(category)
        self.client.post(reverse("studio:categories_delete", args=(category.pk,)))
        self.assertFalse(Category.objects.exists())
        self.assertTrue(Tool.objects.filter(pk=tool.pk).exists())

    def test_a_tag_needs_no_web_address(self):
        """Like categories: left empty, it comes from the name."""
        url = reverse("studio:tags_new")
        self.assertEqual(self.save(url, settings__name="Long Texts").status_code, 302)
        self.assertEqual(Tag.objects.get().slug, "long-texts")
        self.save(url, settings__name="Long texts!")
        self.assertEqual(Tag.objects.get(name="Long texts!").slug, "long-texts-2")

    def test_a_second_category_or_tag_with_the_same_name_is_refused(self):
        category = Category.objects.create()
        category.create_translation("en", name="Images", slug="images")
        Tag.objects.create(name="Mail")
        for url, name in (("categories_new", "images"), ("tags_new", "MAIL ")):
            with self.subTest(url=url):
                response = self.save(reverse(f"studio:{url}") + "?content=en", **{"settings-name": name})
                self.assertContains(response, "already exists", status_code=422)
        self.assertEqual((Category.objects.count(), Tag.objects.count()), (1, 1))

    def test_authors_see_the_tags_in_use_and_reuse_them_in_any_spelling(self):
        make_content("prompts", self.author).tags.add("Mail")
        make_tool().tags.add("Only on a tool")
        prompt = make_content("prompts", self.author)
        url = reverse("studio:content_edit", args=("prompts", prompt.pk))
        page = self.client.get(url)
        self.assertContains(page, "Already in use: Mail.")
        self.assertNotContains(page, "Only on a tool")
        self.client.post(url, {**form_data(page), "settings-tags": "mail, New"})
        self.assertEqual(set(prompt.tags.names()), {"Mail", "New"})

    def test_lists_say_where_a_category_or_tag_is_used(self):
        category = Category.objects.create()
        category.create_translation("en", name="Images", slug="images")
        make_tool().categories.add(category)
        make_content("guides", self.author).categories.add(category)
        make_content("prompts", self.author).tags.add("Mail")
        page = self.client.get(reverse("studio:categories"))
        self.assertContains(page, "1 tools")
        self.assertContains(page, "1 guides")
        self.assertContains(self.client.get(reverse("studio:tags")), "1 prompts")

    def test_tag_rename_and_delete(self):
        prompt = make_content("prompts", self.author)
        prompt.tags.add("Mail")
        tag = Tag.objects.get()
        self.save(reverse("studio:tags_edit", args=(tag.pk,)), **{"settings-name": "E-mail"})
        self.assertEqual(list(prompt.tags.names()), ["E-mail"])
        self.client.post(reverse("studio:tags_delete", args=(tag.pk,)))
        self.assertFalse(Tag.objects.exists())

    def test_lists_search_and_survive_odd_input(self):
        make_tool("Findable")
        for name in NAMES:
            for params in ({}, {"q": "Findable"}, {"q": "\x00%"}, {"page": "zzz"}):
                with self.subTest(name=name, params=params):
                    self.assertEqual(self.client.get(reverse(f"studio:{name}"), params).status_code, 200)
        self.assertContains(self.client.get(reverse("studio:tools"), {"q": "Findable"}), "Findable")


class ReferenceHistoryTests(ReferenceTestCase):
    def edit_url(self, name, obj, language="en"):
        return reverse(f"studio:{name}_edit", args=(obj.pk,)) + f"?content={language}"

    def version_url(self, name, obj, index):
        version = Version.objects.get_for_object(obj)[index]
        return reverse(f"studio:{name}_version", args=(obj.pk, version.pk))

    def restore(self, url):
        return self.client.post(url, form_data(self.client.get(url), "restore-form"))

    def make_full_tool(self):
        tool = make_tool("Old name")
        category = Category.objects.create()
        category.create_translation("en", name="Chat", slug="chat")
        tool.categories.set([category])
        tool.tags.set(["old tag"])
        tier = PricingTier.objects.create(tool=tool)
        tier.create_translation("en", name="Pro", price_month="20.00", features=["Fast"])
        AffiliateProgram.objects.create(tool=tool, network="Old network", program_url="https://example.com/")
        return Tool.objects.get(pk=tool.pk)

    def test_first_edit_of_an_older_entry_records_what_was_there(self):
        tool = self.make_full_tool()
        self.assertFalse(Version.objects.get_for_object(tool).exists())
        self.save(self.edit_url("tools", tool), **{"text-name": "New name"})
        self.assertEqual(Version.objects.get_for_object(tool).count(), 2)
        page = self.client.get(reverse("studio:tools_history", args=(tool.pk,)))
        self.assertContains(page, "State before the first recorded change")
        self.assertContains(self.client.get(self.version_url("tools", tool, 1)), "Old name")

    def test_tool_returns_with_plans_affiliate_data_categories_and_tags(self):
        tool = self.make_full_tool()
        before = current_payload(tool)
        data = form_data(self.client.get(self.edit_url("tools", tool)))
        for name in ("tier", "affiliate", "settings-categories"):
            data.pop(name)
        response = self.client.post(self.edit_url("tools", tool), {
            **data, "text-name": "New name", "settings-vendor": "New vendor",
            "tier": ["new-a"], "tier-new-a-name": "Later plan",
        })
        self.assertEqual(response.status_code, 302)
        published_at = Tool.objects.get(pk=tool.pk).published_at
        url = self.version_url("tools", tool, 1)
        page = self.client.get(url)
        for text in ("Later plan", "Old network", "20.00", "Chat"):
            self.assertContains(page, text)
        self.assertRedirects(self.restore(url), reverse("studio:tools_edit", args=(tool.pk,)))
        after = current_payload(Tool.objects.get(pk=tool.pk))
        for payload in (before, after):
            for row in (*payload["pricing"], *payload["affiliates"]):
                row.pop("id")
        self.assertEqual(after, before)
        self.assertEqual(Tool.objects.get(pk=tool.pk).published_at, published_at)
        self.assertContains(self.client_class().get(tool.get_absolute_url()), "Old name")

    def test_a_version_from_before_the_field_does_not_undo_the_classification(self):
        tool = self.make_full_tool()
        self.save(self.edit_url("tools", tool), **{"text-name": "New name"})
        for version in Version.objects.get_for_object(tool):
            data = json.loads(version.serialized_data)
            del data[0]["fields"]["prompt_input"]
            Version.objects.filter(pk=version.pk).update(serialized_data=json.dumps(data))
        # The missing value alone is no reason for another version.
        self.save(self.edit_url("tools", tool), **{"settings-prompt_input": "some"})
        self.assertEqual(Version.objects.get_for_object(tool).count(), 3)
        url = self.version_url("tools", tool, 2)
        self.assertNotContains(self.client.get(url), "Only in some functions")
        self.assertEqual(self.restore(url).status_code, 302)
        restored = Tool.objects.get(pk=tool.pk)
        self.assertEqual((str(restored), restored.prompt_input), ("Old name", "some"))

    def test_a_recorded_classification_comes_back(self):
        tool = self.make_full_tool()
        self.save(self.edit_url("tools", tool), **{"settings-prompt_input": "no"})
        self.save(self.edit_url("tools", tool), **{"settings-prompt_input": "yes"})
        self.restore(self.version_url("tools", tool, 1))
        self.assertEqual(Tool.objects.get(pk=tool.pk).prompt_input, "no")

    def test_category_and_glossary_term_return(self):
        category = Category.objects.create()
        category.create_translation("en", name="Old", slug="old")
        term = GlossaryTerm.objects.create(term="Old", slug="old", language="en", short_definition="d")
        for name, obj, field in (("categories", category, "settings-name"), ("glossary", term, "settings-term")):
            with self.subTest(type=name):
                self.save(self.edit_url(name, obj), **{field: "New"})
                self.assertEqual(str(type(obj).objects.get(pk=obj.pk)), "New")
                url = self.version_url(name, obj, 1)
                self.assertContains(self.client.get(url), "Old")
                self.restore(url)
                self.assertEqual(str(type(obj).objects.get(pk=obj.pk)), "Old")
                self.assertEqual(Version.objects.get_for_object(obj).count(), 3)

    def test_history_follows_the_same_permissions_as_the_entry(self):
        tool = self.make_full_tool()
        self.save(self.edit_url("tools", tool), **{"text-name": "New name"})
        urls = [reverse("studio:tools_history", args=(tool.pk,)), self.version_url("tools", tool, 1)]
        data = form_data(self.client.get(urls[1]), "restore-form")
        reader = make_user("reader")
        reader.user_permissions.add(Permission.objects.get(codename="view_tool"))
        for person, expected in ((self.author, 403), (self.editor, 403), (reader, 200)):
            client = signed_in(person)
            with self.subTest(person=person.username):
                self.assertEqual([client.get(url).status_code for url in urls], [expected] * 2)
                self.assertEqual(client.post(urls[1], data).status_code, 403)
        self.assertNotContains(signed_in(reader).get(urls[1]), "restore-form")
        self.assertEqual(text_of(tool).name, "New name")
        # A version belongs to its own entry only.
        other = make_tool()
        version = Version.objects.get_for_object(tool).first()
        self.assertEqual(self.client.get(reverse("studio:tools_version", args=(other.pk, version.pk))).status_code, 404)

    def test_restoring_from_an_outdated_page_is_refused(self):
        category = Category.objects.create()
        category.create_translation("en", name="One", slug="one")
        self.save(self.edit_url("categories", category), **{"settings-name": "Two"})
        url = self.version_url("categories", category, 1)
        data = form_data(self.client.get(url), "restore-form")
        self.save(self.edit_url("categories", category), **{"settings-name": "Three"})
        self.client.post(url, data)
        self.assertEqual(text_of(category).name, "Three")

    def test_categories_notice_a_change_by_somebody_else(self):
        category = Category.objects.create()
        category.create_translation("en", name="One", slug="one")
        old = form_data(self.client.get(self.edit_url("categories", category)))
        self.save(self.edit_url("categories", category), **{"settings-name": "Two"})
        response = self.client.post(self.edit_url("categories", category), {**old, "settings-name": "Three"})
        self.assertEqual(response.status_code, 409)
        self.assertEqual(text_of(category).name, "Two")

    def test_taken_address_and_missing_logo_do_not_block_the_restore(self):
        tool = self.make_full_tool()
        Tool.objects.filter(pk=tool.pk).update(logo="logos/not-there.png", slug="wanted")
        self.save(self.edit_url("tools", tool), **{"text-name": "New name", "settings-slug": "moved"})
        Tool.objects.filter(pk=tool.pk).update(logo="")
        Tool.objects.create(slug="wanted")
        self.restore(self.version_url("tools", tool, 1))
        tool = Tool.objects.get(pk=tool.pk)
        self.assertEqual((text_of(tool).name, tool.slug, tool.logo.name), ("Old name", "moved", ""))
