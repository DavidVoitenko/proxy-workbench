# SPDX-License-Identifier: MIT
"""Container entry point. Read a verified UTF-8 document and return only a digest."""
from contextlib import redirect_stdout
import hashlib
import sys


def fingerprint(body):
    # The SDK may log at import time. Keep stdout reserved for the wire format.
    with redirect_stdout(sys.stderr):
        from crawl4ai.markdown_generation_strategy import DefaultMarkdownGenerator

        result = DefaultMarkdownGenerator().generate_markdown(body.decode('utf-8-sig'), citations=False)
        text = result.raw_markdown
        if not text.strip() or text.startswith(('Error converting HTML to markdown:', 'Error in markdown generation:')):
            raise ValueError
        return hashlib.sha256(text.encode('utf-8')).hexdigest()


if __name__ == '__main__':
    try:
        body = sys.stdin.buffer.read(262145)
        if not 0 < len(body) <= 262144:
            raise ValueError
        print(fingerprint(body))
    except Exception:
        raise SystemExit(1) from None
