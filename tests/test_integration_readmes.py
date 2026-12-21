"""Keep every integration directory discoverable through a non-empty README."""

from pathlib import Path
import unittest


REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
INTEGRATIONS_DIR = REPOSITORY_ROOT / "integrations"

ALLOWED_MISSING = {
    "browser",          # README is tracked by issue #47.
    "changedetection",  # README is tracked by issue #46.
    "crawl4ai",         # README is tracked by issue #46.
    "firecrawl",        # README is tracked by issue #46.
    "grafana",          # README is tracked by issue #45.
    "crawlee",          # README is tracked by issue #72.
    "home-assistant",   # README is tracked by issue #72.
    "proxmox",          # README is tracked by issue #72.
}


class IntegrationReadmeTests(unittest.TestCase):
    def test_every_integration_directory_has_a_non_empty_readme(self):
        """Every integration not covered by an open README issue has a README."""
        integration_dirs = sorted(
            path for path in INTEGRATIONS_DIR.iterdir() if path.is_dir()
        )

        for directory in integration_dirs:
            with self.subTest(integration=directory.name):
                if directory.name in ALLOWED_MISSING:
                    continue

                readme = directory / "README.md"
                self.assertTrue(
                    readme.is_file(),
                    f"{directory.name} is missing integrations/{directory.name}/README.md",
                )
                self.assertTrue(
                    readme.read_text(encoding="utf-8").strip(),
                    f"integrations/{directory.name}/README.md is empty",
                )

    def test_allowed_missing_entries_are_still_current(self):
        """Allowed exceptions must remain real folders without a README."""
        for name in sorted(ALLOWED_MISSING):
            directory = INTEGRATIONS_DIR / name
            with self.subTest(integration=name):
                self.assertTrue(
                    directory.is_dir(),
                    f"{name} is in ALLOWED_MISSING but integrations/{name} is not a directory",
                )
                self.assertFalse(
                    (directory / "README.md").is_file(),
                    f"{name} is in ALLOWED_MISSING but its README now exists; remove it from ALLOWED_MISSING",
                )


if __name__ == "__main__":
    unittest.main()
