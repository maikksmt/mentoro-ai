"""Uploaded images reach readers in a suitable size, and the copies go with them."""
import io
import re
from unittest import mock

from django.conf import settings
from django.core.management import call_command
from django.urls import reverse
from filer.models import Image as FilerImage
from PIL import Image

from core import image_variants
from core.image_variants import picture
from core.richtext import render_page_content
from studio.tests.helpers import make_published, public_url, signed_in
from studio.tests.test_media import MediaTestCase, image_bytes
from studio.views.media import store_image


def photo(size=(3000, 2000), kind="JPEG", orientation=None):
    """Something that does not compress to nothing."""
    image = Image.effect_noise((size[0] // 10, size[1] // 10), 60).convert("RGB").resize(size)
    buffer = io.BytesIO()
    options = {}
    if orientation:
        options["exif"] = Image.Exif()
        options["exif"][0x0112] = orientation
    image.save(buffer, kind, **options)
    buffer.seek(0)
    buffer.name, buffer.size = "photo", len(buffer.getvalue())
    return buffer


class ImageVariantTests(MediaTestCase):
    def setUp(self):
        super().setUp()
        image_variants._known.clear()

    def stored(self, **kwargs):
        return store_image(photo(**kwargs), owner=self.author)

    def files(self):
        return sorted(path for path in self.folder.rglob("*") if re.search(r"\.w\d+\.webp$", path.name))

    def attributes(self, html, number=0):
        return dict(re.findall(r'([\w-]+)="([^"]*)"', re.findall(r"<img[^>]*>", html)[number]))

    def test_an_upload_gets_two_smaller_copies(self):
        image = self.stored()
        found = picture(image.file.name)
        self.assertEqual((found.width, found.height), (3000, 2000))
        self.assertEqual([width for width, _name in found.copies], [640, 1280])
        for width, name in found.copies:
            with Image.open(self.folder / name) as copy:
                self.assertEqual((copy.format, copy.width, copy.height), ("WEBP", width, round(width * 2 / 3)))
            self.assertLess((self.folder / name).stat().st_size, image.file.size)

    def test_small_images_are_not_enlarged_and_useless_copies_not_kept(self):
        self.assertEqual([width for width, _n in picture(self.stored(size=(900, 300)).file.name).copies], [640, 900])
        before = len(self.files())
        self.assertEqual(picture(self.stored(size=(300, 300)).file.name).copies, ())
        store_image(photo(size=(300, 300), kind="WEBP"), owner=self.author)
        self.assertEqual(len(self.files()), before)

    def test_a_photo_taken_sideways_stands_upright(self):
        found = picture(self.stored(orientation=6).file.name)
        self.assertEqual((found.width, found.height), (2000, 3000))
        with Image.open(self.folder / found.copies[0][1]) as copy:
            self.assertEqual(copy.size, (640, 960))

    def test_transparency_is_kept(self):
        buffer = io.BytesIO()
        Image.new("RGBA", (1000, 500), (255, 0, 0, 0)).save(buffer, "PNG", compress_level=0)
        buffer.seek(0)
        buffer.name, buffer.size = "logo.png", len(buffer.getvalue())
        found = picture(store_image(buffer, owner=self.author).file.name)
        with Image.open(self.folder / found.copies[0][1]) as copy:
            self.assertEqual(copy.convert("RGBA").getpixel((5, 5))[3], 0)

    def test_an_upload_works_without_copies_when_they_fail(self):
        with mock.patch("core.image_variants.ImageOps.exif_transpose", side_effect=MemoryError), self.assertLogs("core.image_variants"):
            image = self.stored()
        shown = self.attributes(render_page_content(f'<img src="{image.url}" alt="x">'))
        self.assertEqual((shown["src"], shown["width"]), (image.url, "3000"))
        self.assertNotIn("srcset", shown)

    def test_a_page_offers_the_sizes_and_reserves_the_space(self):
        image = self.stored()
        shown = self.attributes(render_page_content(f'<p><img src="{image.url}" alt="A &quot;b&quot;"></p>'))
        self.assertEqual(shown["alt"], "A &quot;b&quot;")
        self.assertEqual((shown["src"], shown["width"], shown["height"]), (image.url, "3000", "2000"))
        self.assertEqual(re.findall(r"(\S+) (\d+w)", shown["srcset"]),
                         [(f"{image.url}.w640.webp", "640w"), (f"{image.url}.w1280.webp", "1280w")])
        self.assertIn("41rem", shown["sizes"])

    def test_only_later_images_wait_until_they_come_near(self):
        image = self.stored()
        two = f'<img src="{image.url}" alt="1"><p>Text</p><img src="{image.url}" alt="2">'
        self.assertEqual([self.attributes(render_page_content(two), n).get("loading") for n in (0, 1)], [None, "lazy"])
        self.assertEqual(self.attributes(render_page_content(two, below_fold=True))["loading"], "lazy")
        self.assertEqual(self.attributes(render_page_content(f'<img src="{image.url}" loading="eager">', below_fold=True))["loading"], "eager")

    def test_what_the_author_has_set_stays(self):
        image = self.stored()
        shown = self.attributes(render_page_content(f'<img src="{image.url}" width="300" height="200" alt="">'))
        self.assertEqual((shown["width"], shown["height"]), ("300", "200"))
        self.assertIn("300px", shown["sizes"])
        shown = self.attributes(render_page_content(f'<img src="{image.url}" class="max-h-48 object-contain" alt="">'))
        self.assertNotIn("width", shown)
        self.assertIn("srcset", shown)

    def test_addresses_that_are_not_ours_or_lead_out_are_left_alone(self):
        for address in ("/static/img/x.png", "https://example.com/media/x.png", "data:image/png;base64,AA=="):
            text = f'<img src="{address}" alt="">'
            self.assertHTMLEqual(render_page_content(text), text)
        for address in ("/media/../manage.py", "/media/%2e%2e/%2e%2e/etc/passwd", "/media/gone.png", "/media/%00.png", "/media/"):
            self.assertNotIn("srcset", render_page_content(f'<img src="{address}" alt="">'), address)
        image = self.stored()
        self.assertIn("srcset", render_page_content(f'<img src="{settings.SITE_URL}{image.url}" alt="">'))

    def test_published_text_is_delivered_with_sizes_and_stored_without(self):
        image = self.stored()
        text = f'<p><img src="{image.url}" alt="Photo"></p>'
        obj = make_published("usecases", self.author, self.editor)
        type(obj)._default_manager.filter(pk=obj.pk).update(live_i18n={**obj.live_i18n, "en": {**obj.live_i18n["en"], "body": text}})
        with self.assertNumQueries(0):
            render_page_content(text)
        self.assertContains(self.client.get(public_url(obj)), f"{image.url}.w640.webp 640w")
        self.assertEqual(type(obj)._default_manager.get(pk=obj.pk).live_i18n["en"]["body"], text)

    def test_the_copies_go_with_the_image(self):
        admin = signed_in(self.admin)
        image = self.stored()
        self.assertEqual(len(self.files()), 2)
        admin.post(reverse("studio:media_delete", args=[image.pk]))
        self.assertFalse(FilerImage.objects.filter(pk=image.pk).exists())
        self.assertEqual(self.files(), [])

    def test_a_changed_description_keeps_them_and_a_withdrawn_image_does_not(self):
        image = self.stored()
        image.default_alt_text = "New"
        image.save()
        self.assertEqual(len(self.files()), 2)
        image.is_public = False
        with mock.patch.object(type(image), "_move_file", create=True):
            image.save()
        self.assertEqual(self.files(), [])

    def test_older_images_get_theirs_with_the_command_and_only_once(self):
        with mock.patch("studio.views.media.build_quietly"):
            self.stored()
            store_image(io_named(image_bytes("WEBP")), owner=self.author)
        call_command("build_image_variants", stdout=(out := io.StringIO()))
        self.assertIn("2 images without", out.getvalue())
        self.assertEqual(self.files(), [])
        call_command("build_image_variants", "--apply", stdout=(out := io.StringIO()))
        self.assertIn("1 of 2", out.getvalue())
        files = [(path, path.stat().st_mtime_ns) for path in self.files()]
        self.assertEqual(len(files), 2)
        call_command("build_image_variants", "--apply", stdout=io.StringIO())
        self.assertEqual([(path, path.stat().st_mtime_ns) for path in self.files()], files)


def io_named(content):
    buffer = io.BytesIO(content)
    buffer.name, buffer.size = "small.webp", len(content)
    return buffer
