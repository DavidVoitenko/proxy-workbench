"""Match an HTTPS certificate chain against public CAs from a Python TLS context."""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import hmac
import os
from pathlib import Path
import re
import ssl

from cryptography import x509
from cryptography.exceptions import InvalidSignature, UnsupportedAlgorithm
from cryptography.hazmat.primitives import hashes, serialization

from proxy_workbench.base import local_files as corporate_bundle
from . import ca as corporate_ca, chain as corporate_chain
from .ca import CorporateCAError


MAX_SYSTEM_ROOTS = 2048
TRUST_SCOPE = 'python_default_tls_context_only'
_PIN_RE = re.compile(r'[a-fA-F0-9]{64}')


def _validate_pin(confirm_sha256):
    if not isinstance(confirm_sha256, str) or not _PIN_RE.fullmatch(confirm_sha256):
        raise CorporateCAError('pem_pin_required')
    return confirm_sha256.lower()


def _validate_bundle_dir_syntax(directory):
    if not isinstance(directory, (str, Path)):
        raise CorporateCAError('local_bundle_required')
    text = str(directory)
    if (not text or not text.isprintable() or text.startswith(('//', '\\\\'))
            or '://' in text or '..' in Path(directory).parts or not Path(directory).is_absolute()):
        raise CorporateCAError('local_bundle_required')


def _local_bundle_path(directory):
    _validate_bundle_dir_syntax(directory)
    try:
        return corporate_bundle.local_path(directory)
    except (TypeError, ValueError, OSError):
        raise CorporateCAError('local_bundle_required') from None


def _load_store_certificates(context_factory=None):
    try:
        # create_default_context() can open a key log just by being called.
        # Load the same default CAs directly when key logging is configured.
        if context_factory is None and os.environ.get('SSLKEYLOGFILE'):
            context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
            context.load_default_certs(ssl.Purpose.SERVER_AUTH)
        else:
            context = (context_factory or ssl.create_default_context)()
        raw_certs = list(context.get_ca_certs(binary_form=True))
    except (OSError, ssl.SSLError, ValueError, AttributeError, TypeError):
        raise CorporateCAError('system_roots_unavailable') from None

    if not raw_certs:
        raise CorporateCAError('system_roots_empty')
    if len(raw_certs) > MAX_SYSTEM_ROOTS:
        raise CorporateCAError('too_many_system_roots')

    certs = []
    seen = set()
    for der in raw_certs:
        if not isinstance(der, (bytes, bytearray)):
            raise CorporateCAError('invalid_certificate')
        try:
            cert = x509.load_der_x509_certificate(bytes(der))
        except UnsupportedAlgorithm:
            raise CorporateCAError('unsupported_verification') from None
        except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
            raise CorporateCAError('invalid_certificate') from None
        fingerprint = cert.fingerprint(hashes.SHA256()).hex()
        if fingerprint not in seen:
            seen.add(fingerprint)
            certs.append(cert)
    return certs


def _classify_store_cert(cert):
    try:
        corporate_ca._validate([cert])
    except CorporateCAError as exc:
        if exc.code == 'certificate_outside_validity':
            return False, 'ca_outside_validity'
        if exc.code in ('ca_required', 'ca_signing_not_allowed', 'invalid_ca_chain'):
            return False, exc.code
        raise
    except InvalidSignature:
        return False, 'invalid_ca_chain'
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        raise CorporateCAError('invalid_certificate') from None
    return True, None


def _check_path_constraints(verified_chain):
    # The WebPKI verifier enforces pathLen, DNS/IP constraints and critical
    # extensions. It does not evaluate arbitrary certificate policy trees.
    for cert in verified_chain:
        for ext in cert.extensions:
            if ext.oid in (x509.ExtensionOID.POLICY_CONSTRAINTS,
                           x509.ExtensionOID.POLICY_MAPPINGS,
                           x509.ExtensionOID.INHIBIT_ANY_POLICY):
                raise CorporateCAError('unsupported_verification')
            if isinstance(ext.value, x509.NameConstraints):
                names = (ext.value.permitted_subtrees or []) + (ext.value.excluded_subtrees or [])
                if not ext.critical or not names or any(
                        not isinstance(name, (x509.DNSName, x509.IPAddress)) for name in names):
                    raise CorporateCAError('unsupported_verification')
            if isinstance(ext.value, x509.ExtendedKeyUsage):
                # anyExtendedKeyUsage alone is not explicit TLS server authorization.
                if x509.ExtendedKeyUsageOID.SERVER_AUTH not in ext.value:
                    raise CorporateCAError('purpose_mismatch')


def _verify_openssl_loadable(canonical_pem):
    try:
        context = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
        context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
        context.load_verify_locations(cadata=canonical_pem)
    except (OSError, ssl.SSLError, ValueError):
        raise CorporateCAError('ca_load_failed') from None


def _publish_confirmed_bundle(bundle_dir, canonical_pem):
    target = _local_bundle_path(bundle_dir)
    try:
        return corporate_bundle.publish(target, canonical_pem)
    except FileExistsError:
        raise CorporateCAError('bundle_exists') from None
    except NotImplementedError:
        raise CorporateCAError('bundle_unsupported') from None
    except (TypeError, ValueError):
        raise CorporateCAError('local_bundle_required') from None
    except OSError:
        raise CorporateCAError('bundle_write_failed') from None


def diagnose_system_roots(chain, host, *, confirm_sha256=None, bundle_dir=None, context_factory=None):
    """Verify a presented HTTPS chain offline against public roots from Python's default TLS context."""
    if bundle_dir is not None and confirm_sha256 is None:
        raise CorporateCAError('pem_pin_required')
    pin = _validate_pin(confirm_sha256) if confirm_sha256 is not None else None
    if bundle_dir is not None:
        _validate_bundle_dir_syntax(bundle_dir)

    try:
        return _diagnose(chain, host, pin, bundle_dir, context_factory)
    except CorporateCAError:
        raise
    except UnsupportedAlgorithm:
        raise CorporateCAError('unsupported_verification') from None
    except (ValueError, TypeError, x509.DuplicateExtension, x509.UnsupportedGeneralNameType):
        # Names and extensions may only be parsed when the verifier uses them.
        raise CorporateCAError('invalid_certificate') from None


def _diagnose(chain, host, pin, bundle_dir, context_factory):
    verification = corporate_chain._load_verifier_api()
    host_kind, host_val = corporate_chain._parse_host(host)
    chain_raw = corporate_chain._read_local_pem(chain)
    presented = corporate_chain._parse_certificates(chain_raw)
    store_certs = _load_store_certificates(context_factory=context_factory)
    return _diagnose_certificates(verification, host_kind, host_val, presented, store_certs,
                                  pin=pin, bundle_dir=bundle_dir)


def _diagnose_certificates(verification, host_kind, host_val, presented, store_certs, *,
                           pin, bundle_dir, tls_path=None):
    """Only material from the local store can become a bundle's trust anchor."""
    leaf = presented[0]
    leaf_sha256 = leaf.fingerprint(hashes.SHA256()).hex()
    presented_inters = [cert for cert in presented[1:] if not corporate_chain._is_self_signed(cert)]

    # A path must finish at an issuer of the leaf or a supplied intermediate.
    # This is only a prefilter. Never choose between same-name anchors by DN.
    presented_issuers = {cert.issuer for cert in (leaf, *presented_inters)}
    summary = {
        'trust_scope': TRUST_SCOPE,
        'external_trust_policies_checked': False,
        'interception_proven': False,
        'corporate_ca_proven': False,
        'leaf_sha256': leaf_sha256,
        'presented_chain_length': len(presented),
        'system_root_count': len(store_certs),
    }

    compatible_roots = []
    incompatible = []
    for cert in store_certs:
        if cert.subject not in presented_issuers:
            continue
        ok, policy_code = _classify_store_cert(cert)
        if ok:
            compatible_roots.append(cert)
        else:
            incompatible.append((cert, policy_code))

    subject = verification.IPAddress(host_val) if host_kind == 'ip' else verification.DNSName(host_val)
    matched_roots, errors = corporate_chain._verify_roots(
        verification, compatible_roots, leaf=leaf, presented=presented,
        intermediates=presented_inters, subject=subject, now=datetime.now(timezone.utc),
    )

    if len(matched_roots) > 1:
        return dict(summary, ok=False, code='ambiguous_ca_match',
                    chain_provenance='ambiguous_system_root_match', matched_count=len(matched_roots))

    if not matched_roots:
        for cert, policy_code in incompatible:
            for candidate in (leaf, *presented_inters):
                if candidate.issuer != cert.subject:
                    continue
                try:
                    candidate.verify_directly_issued_by(cert)
                except (InvalidSignature, ValueError, TypeError):
                    continue
                errors.append(policy_code)
                break

        if not errors:
            errors.append('untrusted_issuer' if corporate_chain._presented_ends_at_self_signed(presented)
                          else 'missing_intermediate_or_untrusted_issuer')
        unique_reasons = sorted(set(errors), key=lambda code: corporate_chain._REASON_RANK.get(
            code, len(corporate_chain._REASON_RANK)))
        return dict(summary, ok=False, code=unique_reasons[0],
                    chain_provenance='unverified_against_system_roots', reasons=unique_reasons)

    root, verified_chain = matched_roots[0]
    _check_path_constraints(verified_chain)
    if tls_path is not None:
        if [cert.public_bytes(serialization.Encoding.DER) for cert in verified_chain] != tls_path:
            raise CorporateCAError('tls_chain_inconsistent')
        summary.update(
            verified_chain_sha256=[hashlib.sha256(der).hexdigest() for der in tls_path],
            root_not_after=root.not_valid_after_utc.isoformat(),
        )
    canonical_bytes = root.public_bytes(serialization.Encoding.PEM)
    if len(canonical_bytes) > corporate_ca.MAX_PEM_BYTES:
        raise CorporateCAError('pem_too_large')
    canonical_pem = canonical_bytes.decode('ascii')
    ca_sha256 = hashlib.sha256(canonical_bytes).hexdigest()
    anchor_sha256 = root.fingerprint(hashes.SHA256()).hex()

    if pin is not None:
        if not hmac.compare_digest(ca_sha256, pin):
            raise CorporateCAError('pem_pin_mismatch')
        _verify_openssl_loadable(canonical_pem)

    report = {
        'ok': True,
        'code': 'matched',
        **summary,
        'chain_provenance': 'matches_system_root',
        'ca_sha256': ca_sha256,
        'ca_bundle_sha256': ca_sha256,
        'anchor_sha256': anchor_sha256,
        'ca_certificate_count': 1,
        'verified_chain_length': len(verified_chain),
        'corporate_ca_compatible': True,
        'confirmed': pin is not None,
    }
    if bundle_dir is not None:
        if pin is None:
            raise CorporateCAError('pem_pin_required')
        report['files'] = _publish_confirmed_bundle(bundle_dir, canonical_pem)
        report['code'] = 'bundle_created'
    return report
