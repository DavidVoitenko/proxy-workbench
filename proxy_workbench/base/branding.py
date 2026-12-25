"""Neutral product identity and request profiles.

The profiles describe HTTP request metadata only.  They do not change TLS,
HTTP protocol, or browser behaviour and must not be used as an anonymity
claim.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path
import re

PRODUCT_NAME = "Proxy Workbench"
PRODUCT_ID = "ProxyWorkbench"
PRODUCT_VERSION = "4.2.0"
DEFAULT_REQUEST_PROFILE = "workbench"
PROJECT_URL = "https://github.com/DavidVoitenko/proxy-workbench"
CONTACTS_PATH = Path(__file__).resolve().parents[1] / "data" / "contacts.json"
_MAIL_RE = re.compile(r"^[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}$")


def contacts():
    """Public contact channels loaded from the single JSON shared with Desktop, Android and tests."""
    data = json.loads(CONTACTS_PATH.read_text(encoding="utf-8"))
    if (not isinstance(data, dict)
            or not isinstance(data.get("mail"), str)
            or (data["mail"] != "" and (len(data["mail"]) > 254 or not _MAIL_RE.fullmatch(data["mail"])))
            or not isinstance(data.get("telegram"), str) or not data["telegram"].startswith("https://t.me/")
            or not isinstance(data.get("telegram_handle"), str) or not data["telegram_handle"].startswith("@")
            or not isinstance(data.get("github_discussions"), str)
            or not data["github_discussions"].startswith("https://github.com/")):
        raise ValueError("Invalid contacts.json")
    return {
        "mail": data["mail"],
        "telegram": data["telegram"],
        "telegram_handle": data["telegram_handle"],
        "github_discussions": data["github_discussions"],
    }


_CONTACTS = contacts()
MAIL_ADDRESS = _CONTACTS["mail"]
TELEGRAM_URL = _CONTACTS["telegram"]
TELEGRAM_HANDLE = _CONTACTS["telegram_handle"]
DISCUSSIONS_URL = _CONTACTS["github_discussions"]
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
