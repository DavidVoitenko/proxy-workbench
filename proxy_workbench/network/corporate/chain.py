"""Offline diagnosis of an HTTPS certificate chain against supplied CA PEMs or Python TLS roots."""
from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import ipaddress
import json
from pathlib import Path
import re
import socket
import ssl
import sys
from urllib.parse import urlsplit

from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization

from proxy_workbench.base import local_files as corporate_bundle
from . import ca as corporate_ca
from .ca import CorporateCAError


MAX_PEM_BYTES = corporate_ca.MAX_PEM_BYTES
MAX_CERTIFICATES = corporate_ca.MAX_CERTIFICATES
MAX_CA_FILES = 16

_PRIVATE_KEY = re.compile(rb'-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----', re.IGNORECASE)
_DNS_LABEL = re.compile(r'[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?')
_TRUST_SCOPE = 'supplied_private_ca_only'

_REASON_PRIORITY = (
    'unsupported_critical_extension',
    'leaf_is_ca',
    'missing_san',
    'hostname_mismatch',
    'certificate_expired',
    'certificate_not_yet_valid',
    'purpose_mismatch',
    'missing_required_extension',
    'signature_mismatch',
    'intermediate_expired',
    'intermediate_not_yet_valid',
    'intermediate_signing_not_allowed',
    'intermediate_not_ca',
    'path_length_exceeded',
    'name_constraints_violation',
    'certificate_outside_validity',
    'ca_outside_validity',
    'ca_signing_not_allowed',
    'ca_required',
    'invalid_ca_chain',
    'untrusted_issuer',
    'missing_intermediate_or_untrusted_issuer',
    'verification_failed',
)
_REASON_RANK = {code: index for index, code in enumerate(_REASON_PRIORITY)}


@dataclass(frozen=True)
class _CACandidate:
    index: int
    file_sha256: str
    compatible: bool
    policy_code: str | None
    bundle_sha256: str | None = None
    count: int = 0
    roots: tuple[x509.Certificate, ...] = ()
    intermediates: tuple[x509.Certificate, ...] = ()


def _parse_host(host):
    if not isinstance(host, str) or not host or not host.isascii() or host != host.strip() or len(host) > 253:
        raise CorporateCAError('invalid_host')
    if any(ch in host for ch in ('%', '[', ']', '/', '\\', ' ', '\t', '\r', '\n')):
        raise CorporateCAError('invalid_host')
    try:
        return 'ip', ipaddress.ip_address(host)
    except ValueError:
        pass
    normalized = host.lower()
    labels = normalized.split('.')
    if any(not _DNS_LABEL.fullmatch(label) for label in labels):
        raise CorporateCAError('invalid_host')
    return 'dns', normalized


def _read_local_pem(path):
    if not isinstance(path, (str, Path)):
        raise CorporateCAError('local_pem_required')
    text = str(path)
    if not text or text.startswith(('//', '\\\\')) or not Path(path).is_absolute():
        raise CorporateCAError('local_pem_required')
    try:
        resolved = corporate_bundle.local_path(path)
    except (TypeError, ValueError):
        raise CorporateCAError('local_pem_required') from None
    except OSError:
        raise CorporateCAError('pem_unavailable') from None
    return corporate_ca._read(resolved)


def _parse_certificates(raw):
    if _PRIVATE_KEY.search(raw):
        raise CorporateCAError('private_key_forbidden')
    try:
        certs = corporate_ca._certificates(raw)
    except CorporateCAError:
        raise
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise CorporateCAError('invalid_certificate') from None
    seen = set()
    for cert in certs:
        fingerprint = cert.fingerprint(hashes.SHA256()).hex()
        if fingerprint in seen:
            raise CorporateCAError('duplicate_certificate')
        seen.add(fingerprint)
    return certs


def _load_verifier_api():
    verification = getattr(x509, 'verification', None)
    required = ('PolicyBuilder', 'Store', 'DNSName', 'IPAddress', 'VerificationError')
    if verification is None or any(not hasattr(verification, name) for name in required):
        raise CorporateCAError('unsupported_verification')
    return verification


def _is_self_signed(cert):
    if cert.subject != cert.issuer:
        return False
    try:
        cert.verify_directly_issued_by(cert)
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (InvalidSignature, ValueError, TypeError):
        return False
    return True


def _is_ca_cert(cert):
    try:
        return bool(cert.extensions.get_extension_for_class(x509.BasicConstraints).value.ca)
    except x509.ExtensionNotFound:
        return False


def _presented_ends_at_self_signed(presented):
    if _is_self_signed(presented[0]):
        return True
    for cert in presented[1:]:
        if not _is_self_signed(cert):
            continue
        for child in presented:
            if child is cert or child.issuer != cert.subject:
                continue
            try:
                child.verify_directly_issued_by(cert)
            except UnsupportedAlgorithm:
                raise CorporateCAError('unsupported_verification') from None
            except (InvalidSignature, ValueError, TypeError):
                continue
            return True
    return False


def _dedup_certs(certs):
    seen = set()
    unique = []
    for cert in certs:
        fingerprint = cert.fingerprint(hashes.SHA256()).hex()
        if fingerprint not in seen:
            seen.add(fingerprint)
            unique.append(cert)
    return unique


def _load_ca(index, path):
    raw = _read_local_pem(path)
    file_sha256 = hashlib.sha256(raw).hexdigest()
    certs = _parse_certificates(raw)
    try:
        corporate_ca._validate(certs)
    except CorporateCAError as exc:
        if exc.code in ('duplicate_certificate', 'ambiguous_issuer'):
            raise
        if exc.code == 'certificate_outside_validity':
            return _CACandidate(index=index, file_sha256=file_sha256, compatible=False,
                                policy_code='ca_outside_validity', count=len(certs))
        if exc.code in ('ca_required', 'ca_signing_not_allowed', 'invalid_ca_chain'):
            return _CACandidate(index=index, file_sha256=file_sha256, compatible=False,
                                policy_code=exc.code, count=len(certs))
        raise
    except InvalidSignature:
        return _CACandidate(index=index, file_sha256=file_sha256, compatible=False,
                            policy_code='invalid_ca_chain', count=len(certs))
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise CorporateCAError('invalid_certificate') from None

    canonical = b''.join(cert.public_bytes(serialization.Encoding.PEM) for cert in certs)
    bundle_sha256 = hashlib.sha256(canonical).hexdigest()
    roots = tuple(cert for cert in certs if cert.subject == cert.issuer)
    intermediates = tuple(cert for cert in certs if cert.subject != cert.issuer)
    if not roots:
        return _CACandidate(index=index, file_sha256=file_sha256, compatible=False,
                            policy_code='invalid_ca_chain', count=len(certs))
    return _CACandidate(
        index=index,
        file_sha256=file_sha256,
        compatible=True,
        policy_code=None,
        bundle_sha256=bundle_sha256,
        count=len(certs),
        roots=roots,
        intermediates=intermediates,
    )


def _classify_verification_error(exc, *, leaf, presented, intermediates, now):
    # Never expose raw exception text (contains certificate subjects and hostnames).
    message = str(exc).lower()
    if 'forbidden public key algorithm' in message or 'unsupported' in message:
        return 'unsupported_verification'
    if 'unaccounted-for critical extensions' in message:
        return 'unsupported_critical_extension'
    if 'basicconstraints.ca must not be asserted in an ee certificate' in message:
        return 'leaf_is_ca'
    if 'has no subjectaltname' in message:
        return 'leaf_is_ca' if _is_ca_cert(leaf) else 'missing_san'
    if 'has no matching subjectaltname' in message:
        return 'hostname_mismatch'
    if 'cert is not valid at validation time' in message:
        if leaf.not_valid_after_utc <= now:
            return 'certificate_expired'
        if leaf.not_valid_before_utc > now:
            return 'certificate_not_yet_valid'
        if any(cert.not_valid_after_utc <= now for cert in intermediates):
            return 'intermediate_expired'
        if any(cert.not_valid_before_utc > now for cert in intermediates):
            return 'intermediate_not_yet_valid'
        return 'certificate_outside_validity'
    if ('required eku not found' in message
            or 'neither eku nor anyeku' in message
            or 'ee keyusage must not assert keycertsign' in message):
        return 'purpose_mismatch'
    if 'keyusage.keycertsign must be asserted' in message:
        return 'intermediate_signing_not_allowed'
    if 'basicconstraints.ca must be asserted' in message:
        return 'intermediate_not_ca'
    if 'path length constraint violated' in message:
        return 'path_length_exceeded'
    if 'name constraint' in message:
        return 'name_constraints_violation'
    if 'missing required extension' in message:
        return 'missing_required_extension'
    if 'signature does not match' in message:
        return 'signature_mismatch'
    if 'all candidates exhausted' in message:
        if _presented_ends_at_self_signed(presented):
            return 'untrusted_issuer'
        return 'missing_intermediate_or_untrusted_issuer'
    return 'verification_failed'


def _best_reason(codes):
    return min(codes, key=lambda code: _REASON_RANK.get(code, len(_REASON_RANK)))


def _verify_roots(verification, roots, *, leaf, presented, intermediates, subject, now):
    # A store containing all candidates could select the first valid path and
    # hide another valid anchor. Check each separately, even with a known pin.
    matched_roots = []
    errors = []

    for root in roots:
        verifier = (
            verification.PolicyBuilder()
            .store(verification.Store([root]))
            .time(now)
            .build_server_verifier(subject)
        )
        try:
            verified_chain = verifier.verify(leaf, intermediates)
        except UnsupportedAlgorithm:
            raise CorporateCAError('unsupported_verification') from None
        except verification.VerificationError as exc:
            code = _classify_verification_error(
                exc,
                leaf=leaf,
                presented=presented,
                intermediates=intermediates,
                now=now,
            )
            if code == 'unsupported_verification':
                raise CorporateCAError('unsupported_verification') from None
            errors.append(code)
        else:
            matched_roots.append((root, verified_chain))

    return matched_roots, errors


def _verify_candidate(verification, candidate, *, leaf, presented, presented_inters, subject, now):
    if not candidate.compatible:
        return {
            'ca_index': candidate.index,
            'ca_sha256': candidate.file_sha256,
            'corporate_ca_compatible': False,
            'matched': False,
            'ambiguous_within_file': False,
            'code': candidate.policy_code,
        }

    all_inters = _dedup_certs([*presented_inters, *candidate.intermediates])
    matched_roots, errors = _verify_roots(
        verification, candidate.roots, leaf=leaf, presented=presented,
        intermediates=all_inters, subject=subject, now=now,
    )

    if len(matched_roots) > 1:
        return {
            'ca_index': candidate.index,
            'ca_sha256': candidate.file_sha256,
            'ca_bundle_sha256': candidate.bundle_sha256,
            'corporate_ca_compatible': True,
            'matched': True,
            'ambiguous_within_file': True,
            'code': 'ambiguous_ca_match',
        }

    if len(matched_roots) == 1:
        root, verified_chain = matched_roots[0]
        used_ca_intermediates = False
        if candidate.intermediates:
            verifier = (
                verification.PolicyBuilder()
                .store(verification.Store([root]))
                .time(now)
                .build_server_verifier(subject)
            )
            try:
                verifier.verify(leaf, presented_inters)
            except verification.VerificationError:
                used_ca_intermediates = True
        return {
            'ca_index': candidate.index,
            'ca_sha256': candidate.file_sha256,
            'ca_bundle_sha256': candidate.bundle_sha256,
            'anchor_sha256': root.fingerprint(hashes.SHA256()).hex(),
            'ca_certificate_count': candidate.count,
            'verified_chain_length': len(verified_chain),
            '_verified_path': verified_chain,
            'used_ca_intermediates': used_ca_intermediates,
            'corporate_ca_compatible': True,
            'matched': True,
            'ambiguous_within_file': False,
            'code': 'matched',
        }

    return {
        'ca_index': candidate.index,
        'ca_sha256': candidate.file_sha256,
        'corporate_ca_compatible': True,
        'matched': False,
        'ambiguous_within_file': False,
        'code': _best_reason(errors or ('verification_failed',)),
    }


def _validate_ca_files(ca_files):
    if isinstance(ca_files, (str, bytes)) or not isinstance(ca_files, Sequence) or not ca_files:
        raise CorporateCAError('ca_required')
    if len(ca_files) > MAX_CA_FILES:
        raise CorporateCAError('too_many_ca_files')


def diagnose(chain, host, ca_files):
    """Verify a supplied HTTPS chain PEM strictly offline against supplied CA PEMs."""
    verification = _load_verifier_api()
    host_kind, host_val = _parse_host(host)
    _validate_ca_files(ca_files)
    presented = _parse_certificates(_read_local_pem(chain))
    candidates = [_load_ca(index, path) for index, path in enumerate(ca_files)]
    return _diagnose_presented(verification, host_kind, host_val, presented, candidates)


def _diagnose_presented(verification, host_kind, host_val, presented, candidates, *, tls_path=None):
    leaf = presented[0]
    leaf_sha256 = leaf.fingerprint(hashes.SHA256()).hex()
    # Keep only non-self-signed intermediates from the presented chain so an
    # untrusted self-signed root sent by the server does not trigger path loops.
    presented_inters = [cert for cert in presented[1:] if not _is_self_signed(cert)]

    subject = verification.IPAddress(host_val) if host_kind == 'ip' else verification.DNSName(host_val)
    now = datetime.now(timezone.utc)

    results = [
        _verify_candidate(
            verification,
            candidate,
            leaf=leaf,
            presented=presented,
            presented_inters=presented_inters,
            subject=subject,
            now=now,
        )
        for candidate in candidates
    ]

    matches = [item for item in results if item['matched']]
    if len(matches) > 1 or any(item['ambiguous_within_file'] for item in matches):
        return {
            'ok': False,
            'code': 'ambiguous_ca_match',
            'trust_scope': _TRUST_SCOPE,
            'interception_proven': False,
            'chain_provenance': 'ambiguous_supplied_ca_match',
            'matched_count': len(matches),
            'leaf_sha256': leaf_sha256,
            'presented_chain_length': len(presented),
            'ca_count': len(candidates),
            'candidates': [
                {
                    'ca_index': item['ca_index'],
                    'ca_sha256': item['ca_sha256'],
                    'matched': item['matched'],
                    'corporate_ca_compatible': item['corporate_ca_compatible'],
                    'code': item['code'],
                }
                for item in results
            ],
        }

    if len(matches) == 1:
        match = matches[0]
        if tls_path is not None:
            from .roots import _check_path_constraints

            path = match['_verified_path']
            if [cert.public_bytes(serialization.Encoding.DER) for cert in path] != tls_path:
                raise CorporateCAError('tls_chain_inconsistent')
            _check_path_constraints(path)
        return {
            'ok': True,
            'code': 'matched',
            'trust_scope': _TRUST_SCOPE,
            'interception_proven': False,
            'chain_provenance': 'matches_supplied_ca',
            'ca_index': match['ca_index'],
            'ca_sha256': match['ca_sha256'],
            'ca_bundle_sha256': match['ca_bundle_sha256'],
            'anchor_sha256': match['anchor_sha256'],
            'leaf_sha256': leaf_sha256,
            'ca_certificate_count': match['ca_certificate_count'],
            'verified_chain_length': match['verified_chain_length'],
            'presented_chain_length': len(presented),
            'ca_count': len(candidates),
            'corporate_ca_compatible': True,
            'used_ca_intermediates': match['used_ca_intermediates'],
        }

    unique_reasons = sorted(
        {item['code'] for item in results},
        key=lambda code: _REASON_RANK.get(code, len(_REASON_RANK)),
    )
    return {
        'ok': False,
        'code': unique_reasons[0],
        'trust_scope': _TRUST_SCOPE,
        'interception_proven': False,
        'chain_provenance': 'unverified_against_supplied_ca',
        'leaf_sha256': leaf_sha256,
        'presented_chain_length': len(presented),
        'ca_count': len(candidates),
        'reasons': unique_reasons,
        'candidates': [
            {
                'ca_index': item['ca_index'],
                'ca_sha256': item['ca_sha256'],
                'corporate_ca_compatible': item['corporate_ca_compatible'],
                'code': item['code'],
            }
            for item in results
        ],
    }


def _live_destination(origin, confirm_owner):
    if not isinstance(origin, str) or not origin.isascii() or not 1 <= len(origin) <= 300:
        raise CorporateCAError('invalid_origin')
    try:
        parts = urlsplit(origin)
        port = parts.port
        kind, parsed = _parse_host(parts.hostname)
    except ValueError:
        raise CorporateCAError('invalid_origin') from None
    host = str(parsed)
    if kind == 'dns':
        # The system resolver may accept shorthand IPv4, octal and hex addresses.
        try:
            socket.inet_aton(host)
        except OSError:
            pass
        else:
            raise CorporateCAError('invalid_origin')
    authority = f'[{host}]' if ':' in host else host
    if port is not None:
        authority += f':{port}'
    if port == 0 or origin.removesuffix('/') != 'https://' + authority:
        raise CorporateCAError('invalid_origin')
    if not confirm_owner or confirm_owner != host:
        raise CorporateCAError('ownership_confirmation_required')
    return host, port or 443


def _live_chains(tls):
    presented = tls.get_unverified_chain()
    verified = tls.get_verified_chain()
    for chain in (presented, verified):
        if (not isinstance(chain, list) or not chain or len(chain) > MAX_CERTIFICATES
                or any(not isinstance(der, bytes) or not der for der in chain)
                or sum(map(len, chain)) > MAX_PEM_BYTES or len(set(chain)) != len(chain)):
            raise CorporateCAError('tls_chain_unavailable')
    leaf = tls.getpeercert(binary_form=True)
    if len(verified) < 2 or presented[0] != leaf or verified[0] != leaf:
        raise CorporateCAError('tls_chain_inconsistent')
    return [x509.load_der_x509_certificate(der) for der in presented], verified


def _live_parameters(origin, confirm_owner, confirm_sha256, bundle_dir):
    from . import roots as corporate_roots

    host, port = _live_destination(origin, confirm_owner)
    if bundle_dir is not None and confirm_sha256 is None:
        raise CorporateCAError('pem_pin_required')
    pin = corporate_roots._validate_pin(confirm_sha256) if confirm_sha256 is not None else None
    if bundle_dir is not None:
        target = corporate_roots._local_bundle_path(bundle_dir)
        try:
            target.lstat()
        except FileNotFoundError:
            pass
        except OSError:
            raise CorporateCAError('local_bundle_required') from None
        else:
            raise CorporateCAError('bundle_exists')
    verification = _load_verifier_api()
    if not all(callable(getattr(ssl.SSLSocket, name, None))
               for name in ('get_unverified_chain', 'get_verified_chain')):
        raise CorporateCAError('unsupported_verification')
    return host, port, pin, verification


def _strict_client():
    # Avoid loading client keys or enabling session-key logging from the environment.
    context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    context.hostname_checks_common_name = False
    context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
    context.verify_flags |= ssl.VERIFY_X509_STRICT
    return context


def _probe_live(context, host, port):
    if not context.check_hostname or context.verify_mode != ssl.CERT_REQUIRED:
        raise CorporateCAError('unsupported_verification')
    try:
        with socket.create_connection((host, port), timeout=5) as conn:
            with context.wrap_socket(conn, server_hostname=host) as tls:
                return _live_chains(tls)
    except CorporateCAError:
        raise
    except ssl.SSLCertVerificationError as exc:
        # OpenSSL verification codes for DNS and IP mismatches.
        code = 'hostname_mismatch' if getattr(exc, 'verify_code', None) in (62, 64) else 'tls_certificate_rejected'
        raise CorporateCAError(code) from None
    except ssl.SSLError:
        raise CorporateCAError('tls_handshake_failed') from None
    except OSError:
        raise CorporateCAError('connection_failed') from None
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise CorporateCAError('invalid_certificate') from None


def diagnose_live(*, origin, confirm_owner, ca_files, confirm_sha256=None, bundle_dir=None):
    """One direct, verified TLS handshake for an explicitly authorized corporate service."""
    from . import roots as corporate_roots

    host, port, pin, verification = _live_parameters(origin, confirm_owner, confirm_sha256, bundle_dir)
    host_kind, host_val = _parse_host(host)
    _validate_ca_files(ca_files)

    # Use one in-memory snapshot for both validators. Never import trust from
    # the peer, a default store, or a CA file re-opened after the handshake.
    candidates = [_load_ca(index, path) for index, path in enumerate(ca_files)]
    local_cas = _dedup_certs([cert for ca in candidates if ca.compatible
                              for cert in (*ca.roots, *ca.intermediates)])
    if not local_cas:
        raise CorporateCAError(_best_reason([ca.policy_code for ca in candidates]))
    # Only local self-signed roots are eligible. With confirmation the actual
    # handshake must work with exactly the bytes destined for company-ca.pem.
    # Keep every candidate for independent ambiguity checks after the handshake.
    roots = {root.fingerprint(hashes.SHA256()).hex(): root.public_bytes(serialization.Encoding.PEM)
             for ca in candidates for root in ca.roots}
    if pin is None:
        trust = b''.join(cert.public_bytes(serialization.Encoding.PEM) for cert in local_cas)
    else:
        approved = [pem for pem in roots.values() if hmac.compare_digest(hashlib.sha256(pem).hexdigest(), pin)]
        if len(approved) != 1:
            raise CorporateCAError('pem_pin_mismatch')
        trust = approved[0]
    try:
        context = _strict_client()
        context.load_verify_locations(cadata=trust.decode('ascii'))
    except (OSError, ValueError):
        raise CorporateCAError('ca_load_failed') from None
    presented, verified = _probe_live(context, host, port)
    try:
        result = _diagnose_presented(verification, host_kind, host_val, presented, candidates,
                                     tls_path=verified)
    except CorporateCAError:
        raise
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise CorporateCAError('invalid_certificate') from None
    if result['ok']:
        root_pem = roots.get(result['anchor_sha256'])
        if root_pem is None or (pin is not None and not hmac.compare_digest(root_pem, trust)):
            raise CorporateCAError('tls_chain_inconsistent')
        root_pin = hashlib.sha256(root_pem).hexdigest()
        result.update(root_pem_sha256=root_pin, confirmed=pin is not None)
        if bundle_dir is not None:
            result['files'] = corporate_roots._publish_confirmed_bundle(bundle_dir, root_pem.decode('ascii'))
            # The bundle's README and corporate-ca use ca_sha256 for company-ca.pem.
            result.update(code='bundle_created', source_ca_sha256=result['ca_sha256'],
                          ca_sha256=root_pin, ca_bundle_sha256=root_pin, bundle_certificate_count=1)
    return dict(result, mode='live_tls', corporate_ca_proven=False)


def _live_parser():
    parser = argparse.ArgumentParser(
        prog='proxy-workbench corporate-chain live', allow_abbrev=False,
        description='Check one owned corporate HTTPS service directly via TLS. No HTTP, proxy or trust changes.',
    )
    parser.add_argument('--origin', required=True, action='append',
                        help='exact HTTPS origin, optionally including port')
    parser.add_argument('--confirm-owner', required=True, action='append',
                        help='exact hostname or IP you own and authorize')
    parser.add_argument('--ca', dest='ca_files', required=True, action='append',
                        help='absolute local path to an approved corporate CA PEM (repeatable)')
    parser.add_argument('--confirm-sha256', action='append',
                        help='independently confirmed SHA-256 of one canonical root PEM from --ca')
    parser.add_argument('--bundle-dir', action='append',
                        help='new local directory for that root only (requires --confirm-sha256)')
    return parser


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog='proxy-workbench corporate-chain',
        description=__doc__,
        epilog='For one explicitly authorized direct TLS check, see corporate-chain live --help.',
        allow_abbrev=False,
    )
    parser.add_argument(
        '--chain',
        required=True,
        help='absolute local path to presented HTTPS certificate chain PEM',
    )
    parser.add_argument(
        '--host',
        required=True,
        help='exact target HTTPS hostname (ASCII/Punycode) or IP literal',
    )
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument(
        '--ca',
        action='append',
        help='absolute local path to candidate corporate CA PEM (repeatable)',
    )
    source.add_argument(
        '--system-roots',
        action='store_true',
        help='check CA certificates loaded by Python default TLS settings (OS trust policies excluded)',
    )
    parser.add_argument(
        '--confirm-sha256',
        help='independently confirmed SHA-256 of the matched system root PEM (required for --bundle-dir)',
    )
    parser.add_argument(
        '--bundle-dir',
        help='create a new local directory for a confirmed matched system root bundle',
    )
    return parser


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    live = argv[:1] == ['live']
    parser = _live_parser() if live else _parser()
    args, unknown = parser.parse_known_args(argv[1:] if live else argv)
    if unknown:
        parser.error('unrecognized arguments')
    try:
        if live:
            if len(args.origin) != 1 or len(args.confirm_owner) != 1:
                parser.error('specify exactly one origin and one owner confirmation')
            if args.bundle_dir and not args.confirm_sha256:
                parser.error('--bundle-dir requires --confirm-sha256')
            if len(args.confirm_sha256 or []) > 1 or len(args.bundle_dir or []) > 1:
                parser.error('specify at most one root confirmation and one bundle directory')
            result = diagnose_live(
                origin=args.origin[0], confirm_owner=args.confirm_owner[0], ca_files=args.ca_files,
                confirm_sha256=args.confirm_sha256[0] if args.confirm_sha256 else None,
                bundle_dir=args.bundle_dir[0] if args.bundle_dir else None,
            )
        elif args.system_roots:
            from . import roots as corporate_roots
            result = corporate_roots.diagnose_system_roots(
                args.chain,
                args.host,
                confirm_sha256=args.confirm_sha256,
                bundle_dir=args.bundle_dir,
            )
        else:
            if args.confirm_sha256 is not None or args.bundle_dir is not None:
                raise CorporateCAError('system_roots_required')
            result = diagnose(args.chain, args.host, args.ca)
    except CorporateCAError as exc:
        result = {'ok': False, 'code': exc.code}
        if live:
            result.update(mode='live_tls', interception_proven=False, corporate_ca_proven=False)
    print(json.dumps(result, indent=2))
    return 0 if result['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
