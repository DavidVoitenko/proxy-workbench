"""Neutral product identity and request profiles.

The profiles describe HTTP request metadata only.  They do not change TLS,
HTTP protocol, or browser behaviour and must not be used as an anonymity
claim.
"""
from __future__ import annotations

import hashlib
import json
import re

PRODUCT_NAME = "Proxy Workbench"
PRODUCT_ID = "ProxyWorkbench"
PRODUCT_VERSION = "4.6.1"
DEFAULT_REQUEST_PROFILE = "workbench"
PROJECT_URL = "https://github.com/DavidVoitenko/proxy-workbench"
# Where people write to us. Change frontend/contacts.json, then `frontend/build.py --write` writes these four lines. They stand here
# and not in a file beside the program: a package that has lost the file would not start.
MAIL_ADDRESS = "contact@proxyworkbench.com"
TELEGRAM_URL = "https://t.me/david1799"
TELEGRAM_HANDLE = "@david1799"
DISCUSSIONS_URL = "https://github.com/DavidVoitenko/proxy-workbench/discussions"


def contacts():
    """The public contacts in the shape of frontend/contacts.json."""
    return {
        "mail": MAIL_ADDRESS,
        "telegram": TELEGRAM_URL,
        "telegram_handle": TELEGRAM_HANDLE,
        "github_discussions": DISCUSSIONS_URL,
    }


# Newest built-in source list, fetched only when the user asks for it.  This is
# the flat list of URLs the app has always read; the catalog below is a
# different document and has its own name, so neither can be mistaken for the
# other.
SOURCES_URL = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/main/proxy_workbench/sources.json"
#: The source *catalog*: the versioned object of researched sources with roles,
#: access conditions and adapters.  It is a different file from the flat list
#: and must be published under its own name -- pointing the catalog update at
#: ``sources.json`` downloads a list of URLs and fails validation, which is how
#: "the catalog update does nothing" used to present itself.
SOURCE_CATALOG_URL = "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/main/proxy_workbench/source-catalog.json"

REQUEST_PROFILES = {
    "workbench": {
        "User-Agent": f"{PRODUCT_ID}/{PRODUCT_VERSION}",
        "Accept": "*/*",
        "Accept-Encoding": "identity",
    },
    "standard": {
        "User-Agent": f"{PRODUCT_ID}/{PRODUCT_VERSION}",
        "Accept": "application/json, text/plain, */*",
        "Accept-Encoding": "identity",
    },
    "minimal": {
        "User-Agent": f"{PRODUCT_ID}/{PRODUCT_VERSION}",
    },
}

REQUEST_PROFILE_LABELS = {
    "workbench": "Рабочий профиль",
    "standard": "Стандартный",
    "minimal": "Минимальный",
}


def validate_profile(profile):
    if profile not in REQUEST_PROFILES:
        raise ValueError("Неизвестный request-профиль.")
    return profile


def profile_digest(profile):
    validate_profile(profile)
    encoded = json.dumps(REQUEST_PROFILES[profile], sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(encoded.encode()).hexdigest()[:20]


def merge_headers(profile, overrides=None):
    """Return a fresh case-insensitive header merge for one request."""
    validate_profile(profile)
    headers = dict(REQUEST_PROFILES[profile])
    for name, value in (overrides or {}).items():
        for existing in tuple(headers):
            if existing.lower() == name.lower():
                del headers[existing]
        headers[name] = value
    return headers


def profile_metadata(profile):
    validate_profile(profile)
    return {"id": profile, "label": REQUEST_PROFILE_LABELS[profile]}
