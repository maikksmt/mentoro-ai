from django.test import TestCase


class ContentSitemapsTests(TestCase):
    def test_static_routes_present_in_content_sitemaps(self):
        index = self.client.get("/sitemap.xml").content.decode()
        for language in ("de", "en"):
            self.assertIn(f"/{language}/sitemap.xml</loc>", index)
        resp = self.client.get("/en/sitemap.xml")
        self.assertEqual(resp.status_code, 200)

        xml = resp.content.decode()
        expected = [
            "/",
            "/en/legal/legal-notice/",
            "/en/legal/privacy/",
            "/en/legal/cookies/",
            "/en/legal/terms/",
            "/en/legal/copyright/",
        ]
        for frag in expected:
            with self.subTest(fragment=frag):
                self.assertIn(frag, xml)
