"""Verify one owned HTTPS service using Python's default TLS roots and prepare a per-task CA bundle."""
from __future__ import annotations

import argparse
import hashlib
import hmac
import json
import os
import ssl

from cryptography import x509
from cryptography.exceptions import UnsupportedAlgorithm

from . import corporate_chain as chain, corporate_roots as roots
from .corporate_ca import CorporateCAError


def _system_context():
    # A previous bundle's session.env must never supply its own trust anchor.
    if 'SSL_CERT_FILE' in os.environ or 'SSL_CERT_DIR' in os.environ:
        raise CorporateCAError('system_roots_overridden')
    try:
        context = chain._strict_client()
        context.load_default_certs(ssl.Purpose.SERVER_AUTH)
    except (OSError, ValueError):
        raise CorporateCAError('system_roots_unavailable') from None
    return context


def _fingerprint(value):
    if value is None:
        return None
    if not isinstance(value, str) or not roots._PIN_RE.fullmatch(value):
        raise CorporateCAError('invalid_fingerprint')
    return value.lower()


def setup(*, origin, confirm_owner, expected_leaf_sha256=None, root_sha256=None,
          confirm_sha256=None, bundle_dir=None):
    """Preview or re-check the selected root, without changing application or OS trust."""
    host, port, pin, verification = chain._live_parameters(origin, confirm_owner, confirm_sha256, bundle_dir)
    selected = _fingerprint(root_sha256)
    expected = _fingerprint(expected_leaf_sha256)
    if (selected is None) != (pin is None):
        raise CorporateCAError('root_and_confirmation_required')

    context = _system_context()
    presented, verified = chain._probe_live(context, host, port)
    # Use the same context after the verified handshake, including any CAs
    # loaded lazily from default certificate directories by OpenSSL.
    store = roots._load_store_certificates(context_factory=lambda: context)
    if selected is not None and not hmac.compare_digest(selected, hashlib.sha256(verified[-1]).hexdigest()):
        raise CorporateCAError('root_fingerprint_mismatch')
    changed = expected is not None and not hmac.compare_digest(expected, hashlib.sha256(verified[0]).hexdigest())
    try:
        result = roots._diagnose_certificates(
            verification, *chain._parse_host(host), presented, store, tls_path=verified,
            pin=None if changed else pin, bundle_dir=None if changed else bundle_dir,
        )
    except CorporateCAError:
        raise
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise CorporateCAError('invalid_certificate') from None
    if result['ok']:
        result.update(root_pem_sha256=result['ca_sha256'],
                      leaf_matches_expected=None if expected is None else not changed)
        if changed:
            result.update(ok=False, code='unexpected_leaf')
    return result


def _parser():
    parser = argparse.ArgumentParser(
        prog='proxy-workbench corporate-setup', description=__doc__, allow_abbrev=False,
        epilog='Direct TLS only. No HTTP, proxy, installation or global changes. Review docs/gateway/corporate-setup.md.',
    )
    parser.add_argument('--origin', action='append', required=True, help='one exact HTTPS origin, optionally with port')
    parser.add_argument('--confirm-owner', action='append', required=True,
                        help='repeat the hostname or IP you own and authorize for a direct TLS connection')
    parser.add_argument('--expected-leaf-sha256', action='append',
                        help='compare with a known server certificate fingerprint (DER) and stop on change')
    parser.add_argument('--root-sha256', action='append', help='select the approved root by SHA-256 fingerprint (DER)')
    parser.add_argument('--confirm-sha256', action='append',
                        help='independently confirmed SHA-256 of that single canonical root PEM')
    parser.add_argument('--bundle-dir', action='append',
                        help='new absolute local directory, requires --root-sha256 and --confirm-sha256')
    return parser


def main(argv=None):
    parser = _parser()
    args, unknown = parser.parse_known_args(argv)
    if unknown or any(len(values) > 1 for values in vars(args).values() if values):
        parser.error('specify each supported option at most once')
    if bool(args.root_sha256) != bool(args.confirm_sha256) or (args.bundle_dir and not args.root_sha256):
        parser.error('select and confirm a root together with --root-sha256 and --confirm-sha256 before export')
    try:
        report = setup(**{key: values[0] for key, values in vars(args).items() if values})
    except CorporateCAError as exc:
        report = dict(ok=False, code=exc.code, trust_scope=roots.TRUST_SCOPE,
                      external_trust_policies_checked=False, interception_proven=False, corporate_ca_proven=False)
    print(json.dumps(dict(report, mode='live_system_tls'), indent=2))
    return 0 if report['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
