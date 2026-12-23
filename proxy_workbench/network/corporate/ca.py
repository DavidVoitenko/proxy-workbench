"""Preview an administrator's local PEM and add confirmed CAs to one HTTPS context."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import ssl
import stat
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization

from proxy_workbench.base import tls


MAX_PEM_BYTES = 256 * 1024
MAX_CERTIFICATES = 16
_BLOCK = re.compile(rb'-----BEGIN CERTIFICATE-----\r?\n[A-Za-z0-9+/=\r\n]+-----END CERTIFICATE-----')


class CorporateCAError(ValueError):
    """A stable reason code that never embeds a path or untrusted PEM contents."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _read(path):
    if not isinstance(path, (str, Path)):
        raise CorporateCAError('local_pem_required')
    path = Path(path)
    if not path.is_absolute() or str(path).startswith(('//', '\\\\')):
        raise CorporateCAError('local_pem_required')
    try:
        before = path.lstat()
        if not stat.S_ISREG(before.st_mode) or not before.st_size:
            raise CorporateCAError('local_pem_required')
        if before.st_size > MAX_PEM_BYTES:
            raise CorporateCAError('pem_too_large')
        flags = os.O_RDONLY | getattr(os, 'O_BINARY', 0) | getattr(os, 'O_NOFOLLOW', 0) | getattr(os, 'O_NONBLOCK', 0)
        with os.fdopen(os.open(path, flags), 'rb') as stream:
            opened = os.fstat(stream.fileno())
            if not os.path.samestat(before, opened):
                raise CorporateCAError('pem_changed')
            raw = stream.read(MAX_PEM_BYTES + 1)
            after = os.fstat(stream.fileno())
            if (len(raw) != before.st_size or after.st_size != before.st_size
                    or before.st_mtime_ns != after.st_mtime_ns or opened.st_ctime_ns != after.st_ctime_ns
                    or not os.path.samestat(before, path.lstat())):
                raise CorporateCAError('pem_changed')
            return raw
    except CorporateCAError:
        raise
    except (OSError, ValueError):
        raise CorporateCAError('pem_unavailable') from None


def _certificates(raw):
    # PEM loaders may skip unrelated blocks. Never pass an unparsed key, comment
    # or other object to the TLS loader, even if a valid certificate precedes it.
    certs = []
    end = 0
    for block in _BLOCK.finditer(raw):
        if raw[end:block.start()].strip():
            raise CorporateCAError('certificates_only')
        if len(certs) >= MAX_CERTIFICATES:
            raise CorporateCAError('too_many_certificates')
        certs.append(x509.load_pem_x509_certificate(block.group()))
        end = block.end()
    if not certs or raw[end:].strip():
        raise CorporateCAError('certificates_only')
    return certs


def _validate(certs):
    now = datetime.now(timezone.utc)
    issuers = {}
    seen = set()
    rows = []
    for cert in certs:
        fingerprint = cert.fingerprint(hashes.SHA256()).hex()
        if fingerprint in seen:
            raise CorporateCAError('duplicate_certificate')
        seen.add(fingerprint)
        if cert.not_valid_before_utc > now or cert.not_valid_after_utc <= now:
            raise CorporateCAError('certificate_outside_validity')
        try:
            constraints = cert.extensions.get_extension_for_class(x509.BasicConstraints).value
        except x509.ExtensionNotFound:
            raise CorporateCAError('ca_required') from None
        if not constraints.ca:
            raise CorporateCAError('ca_required')
        try:
            usage = cert.extensions.get_extension_for_class(x509.KeyUsage).value
        except x509.ExtensionNotFound:
            pass
        else:
            if not usage.key_cert_sign:
                raise CorporateCAError('ca_signing_not_allowed')
        if cert.subject in issuers:
            raise CorporateCAError('ambiguous_issuer')
        issuers[cert.subject] = (cert, constraints.path_length)
        rows.append(dict(subject=cert.subject.rfc4514_string(), issuer=cert.issuer.rfc4514_string(),
                         sha256=fingerprint, not_before=cert.not_valid_before_utc.isoformat(),
                         not_after=cert.not_valid_after_utc.isoformat()))

    # Require a complete CA path. Never silently promote an intermediate to a root.
    for cert in certs:
        visited = set()
        if cert.issuer not in issuers:
            raise CorporateCAError('invalid_ca_chain')
        cert.verify_directly_issued_by(issuers[cert.issuer][0])
        while cert.subject != cert.issuer:
            if cert.subject in visited or cert.issuer not in issuers:
                raise CorporateCAError('invalid_ca_chain')
            visited.add(cert.subject)
            cert, limit = issuers[cert.issuer]
            if limit is not None and len(visited) > limit:
                raise CorporateCAError('invalid_ca_chain')
    return rows


def _inspect(path, pin=None):
    raw = _read(path)
    digest = hashlib.sha256(raw).hexdigest()
    if pin is not None and not hmac.compare_digest(digest, pin.lower()):
        raise CorporateCAError('pem_pin_mismatch')
    try:
        certs = _certificates(raw)
        rows = _validate(certs)
        pem = b''.join(cert.public_bytes(serialization.Encoding.PEM) for cert in certs)
    except CorporateCAError:
        raise
    except InvalidSignature:
        raise CorporateCAError('invalid_ca_chain') from None
    except (ValueError, TypeError, UnsupportedAlgorithm, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise CorporateCAError('invalid_certificate') from None
    return dict(ok=True, sha256=digest, certificates=rows, count=len(rows)), pem.decode('ascii')


def preview(path):
    """Validate public CAs and return the pin for independent confirmation. No trust changes."""
    return _inspect(path)[0]


def _confirmed(path, sha256, *, bundle=False):
    if not isinstance(sha256, str) or not re.fullmatch('[a-fA-F0-9]{64}', sha256):
        raise CorporateCAError('pem_pin_required')
    if bundle:
        from proxy_workbench.base import local_files as corporate_bundle
        try:
            if not Path(path).is_absolute():
                raise ValueError
            path = corporate_bundle.local_path(path)
        except (OSError, ValueError, TypeError):
            raise CorporateCAError('local_pem_required') from None
    report, pem = _inspect(path, sha256)
    try:
        context = tls.default_context()
        # A supplied intermediate must chain to a trusted root even on newer Python.
        context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
        context.load_verify_locations(cadata=pem)
    except (OSError, ValueError):
        raise CorporateCAError('ca_load_failed') from None
    return report, context, pem


def create_bundle(path, sha256, directory):
    """Publish only the certificate blocks from the verified in-memory snapshot."""
    from proxy_workbench.base import local_files as corporate_bundle
    report, _, pem = _confirmed(path, sha256, bundle=True)
    try:
        target = corporate_bundle.local_path(directory)
        files = corporate_bundle.publish(target, pem)
    except FileExistsError:
        raise CorporateCAError('bundle_exists') from None
    except NotImplementedError:
        raise CorporateCAError('bundle_unsupported') from None
    except (TypeError, ValueError):
        raise CorporateCAError('local_bundle_required') from None
    except OSError:
        raise CorporateCAError('bundle_write_failed') from None
    return dict(ok=True, code='bundle_created', sha256=report['sha256'], count=report['count'],
                ca_sha256=hashlib.sha256(pem.encode('ascii')).hexdigest(), files=files)


def build_context(path, sha256):
    """A fresh verifying SSL context, loading the exact snapshot approved by the caller."""
    return _confirmed(path, sha256)[1]


def context_for_url(url, profile):
    """Call only for the selected request. None means keep the caller's ordinary TLS policy."""
    if profile is None:
        return None
    if not isinstance(profile, dict) or set(profile) != {'path', 'sha256'}:
        raise CorporateCAError('invalid_ca_profile')
    try:
        target = urlsplit(url)
        if (not target.hostname or target.username is not None or target.port == 0
                or target.scheme not in ('http', 'https')):
            raise ValueError
    except (ValueError, TypeError, AttributeError):
        raise CorporateCAError('invalid_ca_url') from None
    if target.scheme == 'http':
        return None
    return build_context(profile['path'], profile['sha256'])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument('--pem', required=True, help='absolute local path to public CA certificates')
    parser.add_argument('--confirm-sha256', help='independently confirmed SHA-256 of the entire PEM file')
    parser.add_argument('--bundle-dir', help='create a new local directory for a confirmed public CA bundle')
    args = parser.parse_args(argv)
    try:
        if args.bundle_dir is not None:
            result = create_bundle(args.pem, args.confirm_sha256, args.bundle_dir)
        elif args.confirm_sha256 is None:
            result = dict(preview(args.pem), code='preview')
        else:
            report, _, _ = _confirmed(args.pem, args.confirm_sha256)
            result = dict(report, code='confirmed')
    except CorporateCAError as exc:
        result = dict(ok=False, code=exc.code)
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
