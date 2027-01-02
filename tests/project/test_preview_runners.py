"""Unit tests for weekly preview runner discovery and workflow."""
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'packaging'))

import preview_runners


SAMPLE_TABLE = """# Runner Images

## Available Images

| Image | Architecture | Included Software | Labels |
| --- | --- | --- | --- |
| macOS 15 | arm64 | `macos-15` | [macOS](https://example.invalid) |
| macOS 26 Preview | arm64 | `macos-26-preview` | [macOS](https://example.invalid) |
| macOS 26 Large | arm64 | `macos-26-xlarge` | [macOS](https://example.invalid) |
| Windows Server 2025 | x64 | `windows-2025` | [Win](https://example.invalid) |
| Windows Server 2025 Preview | x64 | `windows-2025-preview` | [Win](https://example.invalid) |
| Windows ARM | arm64 | `windows-2025` | [Win](https://example.invalid) |

### Notes
"""

FALLBACK_TABLE = """## Available Images

| Image | Architecture | Labels | Notes |
| --- | --- | --- | --- |
| macOS 15 | arm64 | `macos-15` | standard |
| Windows Server 2025 | x64 | `windows-2025` | standard |

### Notes
"""


class PreviewRunnersTests(unittest.TestCase):
    def test_prefers_preview_images_and_ignores_paid_or_wrong_arch(self):
        rows = preview_runners.matrix(SAMPLE_TABLE.replace('| Image | Architecture | Included Software | Labels |',
                                                           '| Image | Architecture | Labels | Notes |').encode('utf-8'))
        # Normalize fixture to match columns[1:4] = name, arch, labels
        self.assertEqual(rows['include'], [
            dict(runner='windows-2025-preview', track='preview'),
            dict(runner='macos-26-preview', track='preview'),
        ])

    def test_falls_back_to_newest_standard_images(self):
        rows = preview_runners.matrix(FALLBACK_TABLE.encode('utf-8'))
        self.assertEqual(rows['include'], [
            dict(runner='windows-2025', track='newest available'),
            dict(runner='macos-15', track='newest available'),
        ])

    def test_reads_the_table_of_january_2027_and_finds_macos_27_in_the_image_of_xcode(self):
        # The image "Xcode 27" runs macOS 27.0.1. It had no row of its own among the macOS images.
        rows = preview_runners.matrix("""## Available Images

| Image | Architecture | YAML Label | Included Software |
| --------------------|--------------|---------------------|------------------|
| Ubuntu 26.04<br>![Endpoint Badge](https://example.invalid/a) | x64 | `ubuntu-latest` or `ubuntu-26.04` | [ubuntu-26.04] |
| Xcode 27<br>![Endpoint Badge](https://example.invalid/a) | arm64 | `xcode-27` or `xcode-27-xlarge` | [xcode-27] |
| macOS 26<br>![Endpoint Badge](https://example.invalid/a) | x64 | `macos-latest-large`, `macos-26-intel`, `macos-26-large` | [macOS-26] |
| macOS 26 Arm64<br>![Endpoint Badge](https://example.invalid/a) | arm64 | `macos-latest`, `macos-26` or `macos-26-xlarge` | [macOS-26-arm64] |
| Windows Server 2025<br>![Endpoint Badge](https://example.invalid/a) | x64 | `windows-latest`, `windows-2025`, or `windows-2025-vs2026` | [windows-2025-vs2026] |
| Windows 11 Arm64 with Visual Studio 2026<br>![Endpoint Badge](https://example.invalid/a) | arm64 | `windows-11-arm` or `windows-11-vs2026-arm` | [windows-11-vs2026-arm64] |

### Label scheme
""".encode('utf-8'))
        self.assertEqual(rows['include'], [dict(runner='windows-2025-vs2026', track='newest available'),
                                           dict(runner='xcode-27', track='newest available')])

    def test_rejects_custom_paid_and_invalid_inputs(self):
        with self.assertRaisesRegex(ValueError, 'too large'):
            preview_runners.matrix(b'x' * (preview_runners.LIMIT + 1))
        with self.assertRaisesRegex(ValueError, 'UTF-8'):
            preview_runners.matrix(b'\xff\xfe')
        only_mac = """## Available Images
| Image | Architecture | Labels | Notes |
| macOS 26 Large | arm64 | `macos-26-large` | paid |
| macOS 15 | arm64 | `macos-15` | ok |
### End
"""
        with self.assertRaisesRegex(ValueError, 'Expected both Windows and macOS'):
            preview_runners.matrix(only_mac.encode('utf-8'))

    def test_workflow_is_weekly_non_blocking_and_isolated_from_release(self):
        wf = (ROOT / '.github/workflows/preview-systems.yml').read_text(encoding='utf-8')
        self.assertIn('schedule:', wf)
        self.assertIn('cron:', wf)
        self.assertIn('fail-fast: false', wf)
        self.assertIn('contents: read', wf)
        rel = (ROOT / '.github/workflows/release.yml').read_text(encoding='utf-8')
        self.assertNotIn('preview-systems.yml', rel)


if __name__ == '__main__':
    unittest.main()
