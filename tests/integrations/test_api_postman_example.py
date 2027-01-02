"""Keep the read-only Postman collection aligned with the HTTP client example."""

import json
from pathlib import Path
import re
import unittest

EXAMPLES = Path(__file__).resolve().parents[2] / "examples" / "api"


class PostmanCollectionTests(unittest.TestCase):
    def setUp(self):
        self.collection = json.loads(
            (EXAMPLES / "proxy-workbench.postman_collection.json").read_text(encoding="utf-8")
        )

    def test_variables_contain_only_safe_defaults(self):
        self.assertEqual(
            self.collection["info"]["schema"],
            "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
        )
        self.assertEqual(
            self.collection["variable"],
            [
                {"key": "baseUrl", "value": "http://127.0.0.1:8765", "type": "string"},
                {"key": "token", "value": "", "type": "string"},
                {"key": "collectionId", "value": "replace-with-collection-id", "type": "string"},
            ],
        )

    def test_requests_mirror_the_read_only_http_example(self):
        source = (EXAMPLES / "requests.http").read_text(encoding="utf-8")
        blocks = re.split(r"^### ", source, flags=re.MULTILINE)[1:]
        expected = []
        for block in blocks:
            lines = block.splitlines()
            method, url = lines[1].split(" ", 1)
            headers = []
            for line in lines[2:]:
                if line:
                    key, value = line.split(": ", 1)
                    headers.append({"key": key, "value": value, "type": "text"})
            expected.append(
                {"name": lines[0], "request": {
                    "method": method, "header": headers,
                    "url": url.replace("{{host}}", "{{baseUrl}}"),
                }}
            )
        self.assertEqual(len(expected), 9)
        self.assertEqual(self.collection["item"], expected)
        self.assertTrue(all(item["request"]["method"] == "GET" for item in expected))
        self.assertEqual(sum(bool(item["request"]["header"]) for item in expected), 7)
        self.assertTrue(all(
            header == {"key": "Authorization", "value": "Bearer {{token}}", "type": "text"}
            for item in expected for header in item["request"]["header"]
        ))
        self.assertNotIn("auth", self.collection)
        self.assertNotIn("event", self.collection)


if __name__ == "__main__":
    unittest.main()
