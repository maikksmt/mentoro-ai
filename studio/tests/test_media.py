"""Image upload and library."""
import io
import tempfile
from io import StringIO
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from filer.models import Folder
from filer.models import Image as FilerImage
from filer.settings import (
    FILER_PRIVATEMEDIA_STORAGE,
    FILER_PRIVATEMEDIA_THUMBNAIL_STORAGE,
)
from PIL import Image

from catalog.models import Tool
from core.editorial_revisions import history
from glossary.models import GlossaryTerm
from studio.tests.helpers import (
    APPROVE,
    PUBLISH,
    SUBMIT,
    act,
    edit,
    form_data,
    make_content,
    make_people,
    make_published,
    make_tool,
    public_url,
    signed_in,
)
from studio.views.media import thumbnail_url


def image_bytes(kind="PNG", size=(20, 20)):
    buffer = io.BytesIO()
    Image.new("RGB", size, (255, 0, 0)).save(buffer, format=kind)
    return buffer.getvalue()


PNG = image_bytes()


class MediaTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        make_people(cls)

    def setUp(self):
        translation.activate("en")
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        settings = override_settings(MEDIA_ROOT=folder.name)
        settings.enable()
        self.addCleanup(settings.disable)
        # Private files have a folder of their own, chosen when filer is loaded.
        for storage in (FILER_PRIVATEMEDIA_STORAGE, FILER_PRIVATEMEDIA_THUMBNAIL_STORAGE):
            private = mock.patch.object(storage, "location", str(self.folder / "private"))
            private.start()
            self.addCleanup(private.stop)
        self.client.force_login(self.author)

    def upload(self, name="photo.png", content=PNG, kind="image/png", client=None):
        file = SimpleUploadedFile(name, content, content_type=kind)
        return (client or self.client).post(reverse("studio:media_upload"), {"file": file})

    def stored(self):
        return [path for path in self.folder.rglob("*") if path.is_file()]


class UploadTests(MediaTestCase):
    def test_images_are_stored_under_a_name_of_our_own(self):
        for name, kind, extension in (
            ("photo.png", "PNG", ".png"), ("photo.jpg", "JPEG", ".jpg"), ("photo.webp", "WEBP", ".webp"),
            ("mislabelled.png", "JPEG", ".jpg"), ("../../evil.png", "PNG", ".png"), ("fotö ½ (1).png", "PNG", ".png"),
        ):
            with self.subTest(name=name):
                before = set(self.stored())
                response = self.upload(name, image_bytes(kind))
                self.assertEqual(response.status_code, 200)
                (path,) = set(self.stored()) - before
                self.assertRegex(path.name, rf"^[0-9a-f]{{32}}\{extension}$")
                self.assertIn(path.name, response.json()["location"])
                self.assertNotIn(str(self.folder), response.json()["location"])
        self.assertEqual({image.owner for image in FilerImage.objects.all()}, {self.author})

    def test_anything_but_a_whole_raster_image_is_refused(self):
        svg = b'<svg xmlns="http://www.w3.org/2000/svg"><script>alert(1)</script></svg>'
        for name, content, kind in (
            ("notes.txt", b"text", "text/plain"), ("fake.png", b"not a png", "image/png"),
            ("page.html", b"<html><script>alert(1)</script></html>", "text/html"), ("fake.png", svg, "image/png"),
            ("vector.svg", svg, "image/svg+xml"), ("empty.png", b"", "image/png"),
            ("broken.png", PNG[: len(PNG) // 2], "image/png"), ("anim.gif", image_bytes("GIF"), "image/gif"),
        ):
            with self.subTest(name=name, kind=kind):
                response = self.upload(name, content, kind)
                self.assertEqual(response.status_code, 400)
                self.assertNotIn("PIL", response.json()["error"])
        self.assertEqual(self.stored(), [])
        self.assertFalse(FilerImage.objects.exists())

    def test_too_large_in_bytes_or_pixels(self):
        with override_settings(TINYMCE_UPLOAD_MAX_BYTES=50):
            self.assertEqual(self.upload().status_code, 400)
        with mock.patch("studio.views.media.MAX_PIXELS", 10):
            self.assertEqual(self.upload().status_code, 400)
        self.assertEqual(self.stored(), [])

    def test_missing_file(self):
        self.assertEqual(self.client.post(reverse("studio:media_upload")).status_code, 400)

    def test_several_files_from_the_library_page(self):
        files = [SimpleUploadedFile("a.png", PNG), SimpleUploadedFile("b.txt", b"x"), SimpleUploadedFile("c.png", PNG)]
        response = self.client.post(reverse("studio:media"), {"files": files}, follow=True)
        self.assertContains(response, "2 uploaded")
        self.assertContains(response, "b.txt")


class LibraryTests(MediaTestCase):
    def setUp(self):
        super().setUp()
        for person, name in ((self.author, "mine.png"), (self.other_author, "theirs.png"), (self.admin, "shared.png")):
            self.upload(name, client=signed_in(person))
        self.images = {image.name: image for image in FilerImage.objects.all()}

    def test_who_sees_which_images(self):
        for url in (reverse("studio:media"), reverse("studio:media_picker")):
            page = self.client.get(url)
            with self.subTest(url=url):
                self.assertContains(page, ">mine<")
                self.assertContains(page, ">shared<")
                self.assertNotContains(page, "theirs")
        self.assertNotContains(self.client.get(reverse("studio:media"), {"q": "theirs"}), self.images["theirs"].url)
        self.assertContains(signed_in(self.admin).get(reverse("studio:media")), "theirs")

    def test_foreign_images_cannot_be_opened_changed_or_deleted(self):
        theirs, shared, mine = self.images["theirs"], self.images["shared"], self.images["mine"]
        self.assertEqual(self.client.get(reverse("studio:media_detail", args=(theirs.pk,))).status_code, 404)
        self.assertEqual(self.client.get(reverse("studio:media_detail", args=(shared.pk,))).status_code, 200)
        for image in (theirs, shared):
            response = self.client.post(reverse("studio:media_detail", args=(image.pk,)), {"name": "x"})
            self.assertEqual(response.status_code, 404)
        for image in (theirs, shared, mine):
            self.assertEqual(self.client.post(reverse("studio:media_delete", args=(image.pk,))).status_code, 404)
        self.assertEqual(FilerImage.objects.count(), 3)

    def test_description(self):
        url = reverse("studio:media_detail", args=(self.images["mine"].pk,))
        data = form_data(self.client.get(url), "image-form")
        self.client.post(url, {**data, "default_alt_text": "A red square", "owner": self.other_author.pk})
        image = FilerImage.objects.get(pk=self.images["mine"].pk)
        self.assertEqual((image.default_alt_text, image.owner), ("A red square", self.author))

    def test_used_images_are_kept(self):
        admin = signed_in(self.admin)
        image = self.images["mine"]
        url = reverse("studio:media_delete", args=(image.pk,))
        obj = make_published("guides", self.author, self.editor)
        section = obj.sections.first()
        section.translations.update(body=f'<img src="{image.url}">')
        admin.post(url)
        self.assertTrue(FilerImage.objects.filter(pk=image.pk).exists())
        section.translations.update(body="")
        admin.post(url)
        self.assertFalse(FilerImage.objects.filter(pk=image.pk).exists())

    def test_image_in_the_published_version_only_is_still_used(self):
        image = self.images["mine"]
        obj = make_content("prompts", self.author)
        edit(self.client, obj, body=f'<p><img src="{image.url}" alt="a"></p>')
        act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
        edit(self.client, obj, body="<p>Gone</p>")
        signed_in(self.admin).post(reverse("studio:media_delete", args=(image.pk,)))
        self.assertTrue(FilerImage.objects.filter(pk=image.pk).exists())


class ExistingMediaTests(MediaTestCase):
    """Images from before the Studio: Filer entries under their original names
    and files of the old TinyMCE upload without any library entry."""

    def filer_image(self, filename="Büro Foto (1).png", content=PNG, **extra):
        image = FilerImage.objects.create(
            owner=self.author, original_filename=filename, file=SimpleUploadedFile(filename, content), **extra
        )
        return FilerImage.objects.get(pk=image.pk)

    def tinymce_file(self, name="0123456789abcdef0123456789abcdef.png", content=PNG):
        path = self.folder / "tinymce" / name
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
        return f"/media/tinymce/{name}"

    def delete(self, image, **data):
        signed_in(self.admin).post(reverse("studio:media_delete", args=(image.pk,)), data)
        return not FilerImage.objects.filter(pk=image.pk).exists()

    def test_old_tinymce_images_survive_editing_publishing_and_restoring(self):
        address = self.tinymce_file()
        for key in ("guides", "prompts", "usecases", "comparisons"):
            obj = make_content(key, self.author)
            edit(self.client, obj, body=f'<p><img src="{address}" alt="Old"></p>')
            old = history(obj).first()
            act(obj, (SUBMIT, self.author), (APPROVE, self.editor), (PUBLISH, self.author))
            with self.subTest(type=key):
                self.assertContains(self.client_class().get(public_url(obj)), f'src="{address}"')
                edit(self.client, obj, title="Newer", body="<p>None</p>")
                self.assertContains(self.client_class().get(public_url(obj)), f'src="{address}"')
                url = reverse("studio:content_version", args=(key, obj.pk, old.pk))
                self.assertContains(self.client.get(url), address)
                self.client.post(url, form_data(self.client.get(url), "restore-form"))
                self.assertIn(address, obj.translations.get(language_code="en").body)
        self.assertEqual(len(self.stored()), 1)

    def test_every_form_of_an_address_counts_as_use(self):
        image = self.filer_image()
        thumbnail = f"/media/filer_public_thumbnails/{image.file.name}__480x480_q85.png"
        obj = make_content("prompts", self.author)
        rows = obj.translations.filter(language_code="en")
        for address in (image.url, f"https://mentoroai.example{image.url}", thumbnail, image.canonical_url,
                        image.canonical_url.replace("/en/", "/de/"), f"/media/{image.file.name}"):
            rows.update(body=f'<img src="{address}">')
            with self.subTest(address=address):
                self.assertFalse(self.delete(image))
        rows.update(body="")
        self.assertTrue(self.delete(image))

    def test_catalogue_glossary_and_old_section_snapshots_count_as_use(self):
        image = self.filer_image("plain.png")
        text = f'<img src="{image.url}">'
        guide = make_content("guides", self.author)
        tool = make_tool()
        term = GlossaryTerm.objects.create(term="T", slug="t", language="en", short_definition="d")
        section = guide.sections.first()

        def set_section(value):
            section.live_i18n = {"en": {"title": "", "body": value}}
            section.save()

        for name, change in (
            ("tool", lambda value: tool.translations.update(long_description=value)),
            ("glossary", lambda value: GlossaryTerm.objects.filter(pk=term.pk).update(long_definition=value)),
            ("section", set_section),
        ):
            with self.subTest(place=name):
                change(text)
                self.assertFalse(self.delete(image))
                change("")
        self.assertTrue(Tool.objects.exists())
        self.assertTrue(self.delete(image))

    def test_image_in_old_versions_needs_a_confirmation(self):
        image = self.filer_image("plain.png")
        obj = make_content("prompts", self.author)
        edit(self.client, obj, body=f'<p><img src="{image.url}" alt="a"></p>')
        edit(self.client, obj, body="<p>Gone</p>")
        page = signed_in(self.admin).get(reverse("studio:media_detail", args=(image.pk,)))
        self.assertContains(page, "1 older version in the history")
        self.assertFalse(self.delete(image))
        self.assertTrue(self.delete(image, accept_history="1"))

    def test_private_and_damaged_files_do_not_break_the_library(self):
        self.filer_image("secretfile.png", name="secretfile", is_public=False)
        damaged = self.filer_image("lost.png", name="lost")
        Path(damaged.file.path).unlink()
        page = self.client.get(reverse("studio:media"))
        self.assertContains(page, "secretfile")
        self.assertContains(page, "lost")
        picker = self.client.get(reverse("studio:media_picker"))
        self.assertNotContains(picker, "secretfile")
        self.assertContains(self.client.get(reverse("studio:media_detail", args=(damaged.pk,))), "lost")

    def test_svg_images_of_the_old_library_are_shown(self):
        drawing = b'<svg xmlns="http://www.w3.org/2000/svg" width="800" height="400" viewBox="0 0 800 400"/>'
        image = self.filer_image("logo.svg", drawing)
        self.assertRegex(thumbnail_url(image), r"logo.*480x480.*\.svg$")
        broken = self.filer_image("broken.svg", drawing)
        Path(broken.file.path).write_bytes(b"not a drawing")
        self.assertEqual(thumbnail_url(broken), broken.url)
        self.assertContains(self.client.get(reverse("studio:media")), "logo.svg")

    def adopt(self, *arguments):
        output = StringIO()
        call_command("adopt_tinymce_images", *arguments, stdout=output)
        return output.getvalue()

    def test_adopting_old_files_adds_entries_and_touches_no_file(self):
        self.assertIn("no media/tinymce", self.adopt())
        used, unused = self.tinymce_file("a" * 32 + ".png"), self.tinymce_file("b" * 32 + ".png")
        self.tinymce_file("notes.txt", b"text")
        obj = make_content("prompts", self.author)
        edit(self.client, obj, body=f'<p><img src="{used}" alt="a"></p>')
        before = {path: path.read_bytes() for path in self.stored()}
        self.assertIn("2 to add", self.adopt())
        self.assertFalse(FilerImage.objects.exists() or Folder.objects.exists())
        self.assertIn("2 added", self.adopt("--apply"))
        self.assertIn("0 added, 2 already listed", self.adopt("--apply"))
        self.assertEqual({path: path.read_bytes() for path in self.stored()}, before)

        images = {image.url: image for image in FilerImage.objects.all()}
        self.assertEqual(set(images), {used, unused})
        self.assertEqual((images[used].owner, images[unused].owner), (self.author, None))
        # Nobody knows whose draft the second one belongs to.
        page = self.client.get(reverse("studio:media_picker"))
        self.assertContains(page, used)
        self.assertNotContains(page, unused)
        self.assertContains(signed_in(self.admin).get(reverse("studio:media_picker")), unused)
        self.assertFalse(self.delete(images[used]))
