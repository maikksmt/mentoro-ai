"""Image upload and library."""
import io
import tempfile
from pathlib import Path
from unittest import mock

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation
from filer.models import Image as FilerImage
from PIL import Image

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
    signed_in,
)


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
