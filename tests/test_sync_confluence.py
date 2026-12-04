import importlib.util
import hashlib
from pathlib import Path
import unittest

module_path = Path(__file__).resolve().parents[1] / "scripts" / "sync_confluence.py"
spec = importlib.util.spec_from_file_location("sync_confluence", module_path)
sync = importlib.util.module_from_spec(spec)
spec.loader.exec_module(sync)


class ConverterTests(unittest.TestCase):
    def setUp(self):
        self.page = {"id": "123", "title": "Example"}
        self.converter = sync.Converter(self.page, {"123", "456", sync.ROOT})

    def convert(self, markup):
        self.converter.feed(markup)
        return "".join(self.converter.out)

    def test_links_to_mirrored_pages_and_attachments_are_local(self):
        result = self.convert(
            '<a href="https://wiki.tak.gov/spaces/ABC/pages/456/Title#part">page</a>'
            '<img src="/download/attachments/123/example.png?version=1">'
        )
        self.assertIn('href="../pages/456.html#part"', result)
        self.assertIn('src="../assets/', result)
        self.assertEqual(len(self.converter.assets), 1)

    def test_missing_source_image_is_visible_and_reported(self):
        result = self.convert('<img src="/plugins/servlet/confluence/placeholder/unknown-attachment" title="lost.png">')
        self.assertIn("Missing source screenshot: lost.png", result)
        self.assertIn("lost.png", self.converter.gaps[0])

    def test_hash_verified_recovery_replaces_placeholder(self):
        url = "https://wiki.tak.gov/download/attachments/456/image.png"
        self.converter.recovered["lost.png"] = url
        result = self.convert('<img src="/plugins/servlet/confluence/placeholder/unknown-attachment" title="lost.png">')
        self.assertIn('../assets/', result)
        self.assertEqual(self.converter.recoveries, ["lost.png"])
        self.assertEqual(self.converter.gaps, [])

    def test_unsafe_embeds_and_external_images_are_reported(self):
        result = self.convert('<script>alert(1)</script><img src="https://other.example/x.png"><p>Kept</p>')
        self.assertNotIn("alert", result)
        self.assertNotIn("other.example", result)
        self.assertIn("<p>Kept</p>", result)
        self.assertEqual(len(self.converter.gaps), 2)

    def test_external_confluence_page_link_is_preserved_and_reported(self):
        result = self.convert('<a href="/spaces/ABC/pages/999/Other">outside</a>')
        self.assertIn('href="https://wiki.tak.gov/spaces/ABC/pages/999/Other"', result)
        self.assertEqual(len(self.converter.gaps), 1)

    def test_credential_target_is_restricted(self):
        client = sync.Confluence("secret")
        for url in ("https://evil.example/x", "http://wiki.tak.gov/x", "https://wiki.tak.gov.evil.example/x"):
            with self.subTest(url=url), self.assertRaises(ValueError):
                client.fetch(url)

    def test_recovery_requires_matching_content_hash(self):
        good = b"matching screenshot"
        name = "worddav" + hashlib.md5(good).hexdigest() + ".png"
        bad_name = "worddav" + "0" * 32 + ".png"
        pages = [{"id": "123", "body": (
            f'<img src="/unknown-attachment" title="{name}">'
            f'<img src="/unknown-attachment" title="{bad_name}">'
        )}]

        class FakeClient:
            def json(self, url):
                return {"results": [
                    {"title": name, "_links": {"download": "/download/attachments/123/good.png"}},
                    {"title": bad_name, "_links": {"download": "/download/attachments/123/bad.png"}},
                ]}

            def fetch(self, url):
                return good if url.endswith("/good.png") else b"wrong bytes"

        recovered, cache = sync.recover_attachments(FakeClient(), pages)
        self.assertIn(name, recovered)
        self.assertNotIn(bad_name, recovered)
        self.assertEqual(cache[recovered[name]], good)


if __name__ == "__main__":
    unittest.main()
