"""Keep every integration directory discoverable through a non-empty README."""

from pathlib import Path
import re
import unittest


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
INTEGRATIONS_DIR = REPOSITORY_ROOT / "integrations"


class IntegrationReadmeTests(unittest.TestCase):
    def test_every_integration_directory_has_a_non_empty_readme(self):
        integration_dirs = sorted(
            path for path in INTEGRATIONS_DIR.iterdir() if path.is_dir()
        )

        for directory in integration_dirs:
            with self.subTest(integration=directory.name):
                readme = directory / "README.md"
                self.assertTrue(
                    readme.is_file(),
                    f"{directory.name} is missing integrations/{directory.name}/README.md",
                )
                self.assertTrue(
                    readme.read_text(encoding="utf-8").strip(),
                    f"integrations/{directory.name}/README.md is empty",
                )

    def test_monitor_instructions_match_compose_and_guide(self):
        guide = (REPOSITORY_ROOT / "docs/automation/change-monitor.md").read_text(encoding="utf-8")
        for name in ("changedetection", "crawl4ai", "firecrawl"):
            with self.subTest(integration=name):
                directory = INTEGRATIONS_DIR / name
                readme = (directory / "README.md").read_text(encoding="utf-8")
                if name == "changedetection":
                    stack = "integrations/changedetection/compose.yaml"
                    service = "monitor"
                    command = f'docker compose --env-file "$monitor/monitor.env" -f {stack} config --quiet'
                    section = "Run locally with Compose"
                else:
                    stack = "integrations/compose.monitors.yaml"
                    service = name
                    command = f"docker compose -f {stack} build {service}"
                    section = "Run the converters with Docker Compose"
                    self.assertTrue((directory / "Containerfile").is_file())
                compose = (REPOSITORY_ROOT / stack).read_text(encoding="utf-8")
                block = compose.split(f"\n  {service}:\n", 1)[1]
                image = re.search(r"^    image: (\S+)$", block, re.MULTILINE).group(1)
                self.assertIn(f"`{image}`", readme)
                self.assertIn(command, readme)
                self.assertIn(f"## {section}\n", guide)
                self.assertIn(f"change-monitor.md#{section.lower().replace(' ', '-')})", readme)


if __name__ == "__main__":
    unittest.main()
