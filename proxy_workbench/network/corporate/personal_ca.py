"""One owner-approved CA for manual personal GETs to one exact HTTPS origin.

The CLI and owner-only Desktop panel manage the same private approval.
No check profile or environment variable can grant trust.
"""
from __future__ import annotations

import argparse
import base64
from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import secrets
import ssl
import stat
import tempfile

import httpx

from proxy_workbench.base import local_files as corporate_bundle, route_policy
from proxy_workbench.base.file_vault import _durable_file, _sync_directory
from proxy_workbench.base.maintenance import exclusive_lock


_FILE = 'personal-ca-approval.json'
_SCHEMA = 'personal-ca/1'
_HEX = re.compile('[a-f0-9]{64}')
_KEYS = {'schema', 'origin_sha256', 'pem', 'pem_sha256', 'ca_sha256', 'revision'}
_IMPORT = 'personal-ca/2'
_IMPORT_KEYS = (_KEYS - {'pem'}) | {'origin', 'certificate_pem'}
_MAX_IMPORT = 16384
_BLOCK = re.compile(rb'-----BEGIN CERTIFICATE-----\r?\n([A-Za-z0-9+/\r\n=]+)\r?\n-----END CERTIFICATE-----(?:\r?\n)?')


class ApprovalError(ValueError):
    """Only fixed diagnostics leave the private CA boundary."""

    def __init__(self, code):
        self.code = code
        super().__init__(code)


def _ca():
    # Keep ordinary personal checks independent of optional X.509 support.
    try:
        from . import ca as corporate_ca
    except ImportError:
        raise ApprovalError('ca_unavailable') from None
    return corporate_ca


def _url(value, *, origin=False):
    from . import check as corporate_check
    from proxy_workbench.proxies.checks import engine as proxytool
    try:
        url = corporate_check._url(value, origin=origin)
        literal = proxytool._source_ip_literal(url.host)
        if (proxytool._is_blocked_source_hostname(url.host)
                or literal is not None and proxytool._is_blocked_source_ip(literal)):
            raise ValueError
        return url
    except (ValueError, httpx.InvalidURL):
        raise ApprovalError('invalid_origin' if origin else 'invalid_target') from None


def _scope(url):
    return hashlib.sha256(b'pwb-personal-ca-origin-v1\0https://' + url.netloc).hexdigest()


def _location(data):
    if not str(data).strip() or '://' in str(data) or str(data).replace('\\', '/').startswith('//'):
        raise ApprovalError('unsafe_storage')
    path = corporate_bundle.local_path(Path(data) / _FILE)
    parent = path.parent.stat()
    if os.name == 'posix' and (parent.st_uid != os.geteuid() or parent.st_mode & 0o022):
        raise ApprovalError('unsafe_storage')
    return path


def _pem_path(value):
    if (type(value) is not str or len(value) > 4096 or not Path(value).is_absolute()
            or not value.isprintable()):
        raise ApprovalError('local_pem_required')
    try:
        return corporate_bundle.local_path(value)
    except (ValueError, OSError):
        raise ApprovalError('local_pem_required') from None


def _check_tls(context):
    context.hostname_checks_common_name = False
    if (context.verify_mode != ssl.CERT_REQUIRED or not context.check_hostname
            or context.minimum_version < ssl.TLSVersion.TLSv1_2):
        raise ApprovalError('invalid_target_tls')


def _material(path, pin=None):
    ca = _ca()
    try:
        if pin is None:
            report = ca.preview(path)
            context = None
        else:
            report, context, _ = ca._confirmed(path, pin, bundle=True)
            _check_tls(context)
    except ca.CorporateCAError as exc:
        raise ApprovalError(exc.code) from None
    # The existing validator requires a full CA path. With exactly one
    # certificate, only a valid self-signed signing root can pass.
    if report['count'] != 1:
        raise ApprovalError('single_root_required')
    cert = report['certificates'][0]
    return dict(pem_sha256=report['sha256'], ca_sha256=cert['sha256'],
                not_before=cert['not_before'], not_after=cert['not_after']), context


def _import_material(pem, pin=None):
    """Validate an exact public file snapshot without staging untrusted input on disk."""
    ca = _ca()
    if type(pem) is not str or len(pem) > _MAX_IMPORT or not pem.isascii():
        raise ApprovalError('certificates_only')
    raw = pem.encode('ascii')
    block = _BLOCK.fullmatch(raw)
    if not block:
        raise ApprovalError('certificates_only')
    digest = hashlib.sha256(raw).hexdigest()
    if pin is not None and not hmac.compare_digest(digest, pin):
        raise ApprovalError('pem_pin_mismatch')
    try:
        encoded = block[1].replace(b'\r', b'').replace(b'\n', b'')
        cert, = ca._certificates(raw)
        if base64.b64encode(cert.public_bytes(ca.serialization.Encoding.DER)) != encoded:
            raise ApprovalError('certificates_only')
        facts, = ca._validate([cert])
        public = cert.public_bytes(ca.serialization.Encoding.PEM).decode('ascii')
    except ca.CorporateCAError as exc:
        raise ApprovalError(exc.code) from None
    except ApprovalError:
        raise
    except (ValueError, TypeError, OverflowError, ca.InvalidSignature, ca.UnsupportedAlgorithm,
            ca.x509.DuplicateExtension, ca.x509.UnsupportedGeneralNameType):
        raise ApprovalError('invalid_certificate') from None
    context = None
    if pin is not None:
        try:
            context = ca.tls.default_context()
            context.verify_flags &= ~ssl.VERIFY_X509_PARTIAL_CHAIN
            context.load_verify_locations(cadata=public)
        except (OSError, ValueError):
            raise ApprovalError('ca_load_failed') from None
        _check_tls(context)
    return dict(pem_sha256=digest, ca_sha256=facts['sha256'],
                not_before=facts['not_before'], not_after=facts['not_after']), context


def _origin(value):
    url = _url(value, origin=True)
    return 'https://' + url.netloc.decode('ascii'), _scope(url)


def _load(path):
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size > 32768
            or os.name == 'posix' and (info.st_uid != os.geteuid() or info.st_mode & 0o077)):
        raise ApprovalError('unsafe_storage')
    try:
        raw = _ca()._read(path)
        doc = json.loads(raw.decode('ascii'), object_pairs_hook=route_policy.unique_fields)
        if type(doc) is not dict or any(type(v) is not str for v in doc.values()):
            raise ValueError
        if doc.get('schema') == _IMPORT:
            if (set(doc) != _IMPORT_KEYS or len(doc['certificate_pem']) > _MAX_IMPORT
                    or _origin(doc['origin']) != (doc['origin'], doc['origin_sha256'])):
                raise ValueError
        elif doc.get('schema') != _SCHEMA or set(doc) != _KEYS or len(raw) > 16384:
            raise ValueError
        if (any(not _HEX.fullmatch(doc[key])
                for key in ('origin_sha256', 'pem_sha256', 'ca_sha256', 'revision'))
                or not os.path.samestat(info, path.lstat())):
            raise ValueError
        return doc
    except (ValueError, OSError, RecursionError):
        raise ApprovalError('invalid_approval') from None


def _validated(record):
    if record['schema'] == _IMPORT:
        facts, context = _import_material(record['certificate_pem'], record['pem_sha256'])
    else:
        facts, context = _material(_pem_path(record['pem']), record['pem_sha256'])
    if not hmac.compare_digest(record['ca_sha256'], facts['ca_sha256']):
        raise ApprovalError('ca_changed')
    return facts, context


def _writer(path):
    lock = path.with_name('personal-ca.lock')
    if lock.is_symlink() or lock.exists() and not lock.is_file():
        raise ApprovalError('unsafe_storage')
    return exclusive_lock(lock)


def _save_import(path, previous, record):
    """Called under the same writer lock as CLI enable and revoke."""
    raw = (json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
    if len(raw) > 32768:
        raise ApprovalError('invalid_approval')
    _validated(record)
    if previous is None:
        corporate_bundle.publish_private_file(path, raw)
    else:
        stream = tempfile.NamedTemporaryFile(dir=path.parent, prefix='.pwb-ca-', delete=False)
        stage = Path(stream.name)
        try:
            with stream:
                stream.write(raw)
                stream.flush()
                _durable_file(stream.fileno())
            if _load(path) != previous:
                raise ApprovalError('approval_changed')
            os.replace(stage, path)
        except BaseException:
            stage.unlink(missing_ok=True)
            raise
    _sync_directory(path.parent)


@dataclass(frozen=True, repr=False)
class Binding:
    """Process-local snapshot, never part of personal metadata or a saved task."""
    path: Path
    record: dict
    url: httpx.URL
    context: ssl.SSLContext
    not_before: datetime
    not_after: datetime

    @property
    def identity(self):
        parts = [self.record['schema'], self.record['origin_sha256'], self.record['pem_sha256'],
                 self.record['ca_sha256'], self.record['revision']]
        return hashlib.sha256(json.dumps(parts, separators=(',', ':')).encode('ascii')).hexdigest()

    def require_current(self, url):
        if (not self.not_before <= datetime.now(timezone.utc) < self.not_after
                or httpx.URL(url) != self.url or _scope(self.url) != self.record['origin_sha256']
                or _location(self.path.parent) != self.path or _load(self.path) != self.record):
            raise ApprovalError('approval_changed')
        if self.record['schema'] == _IMPORT:
            # The comparison above includes every byte of the approved public PEM.
            return
        try:
            # Reread only the approved public PEM. The context was built from
            # those exact bytes. OpenSSL checks the chain at handshake time.
            raw = _ca()._read(_pem_path(self.record['pem']))
            if not hmac.compare_digest(hashlib.sha256(raw).hexdigest(), self.record['pem_sha256']):
                raise ValueError
        except (ValueError, OSError):
            raise ApprovalError('ca_changed') from None


def binding_for(data, target):
    """Resolve local approval for this manual request. No fallback on a pin failure."""
    try:
        if not target['url'].lower().startswith('https://'):
            return None
        location = Path(data) / _FILE
        try:
            location.lstat()
        except FileNotFoundError:
            return None
        path = _location(data)
        record = _load(path)
        url = httpx.URL(target['url'])
        if record is None or url.scheme != 'https' or _scope(url) != record['origin_sha256']:
            return None
        expected = _url(target['url'])
        if (expected != url or target.get('method') != 'GET' or target.get('headers')
                or any(not 200 <= status < 300 for status in target['statuses'])):
            raise ApprovalError('invalid_target')
        facts, context = _validated(record)
        return Binding(path, record, expected, context, datetime.fromisoformat(facts['not_before']),
                       datetime.fromisoformat(facts['not_after']))
    except ApprovalError:
        raise
    except (KeyError, OSError, TypeError, ValueError, ImportError, httpx.InvalidURL):
        raise ApprovalError('invalid_approval') from None


class _Parser(argparse.ArgumentParser):
    def error(self, message):
        raise ApprovalError('invalid_arguments')


class _Once(argparse.Action):
    def __call__(self, parser, namespace, values, option_string=None):
        if getattr(namespace, self.dest) is not None:
            raise ApprovalError('invalid_arguments')
        setattr(namespace, self.dest, values)


def _parser():
    parser = _Parser(prog='proxy-workbench personal-ca', allow_abbrev=False, description=__doc__)
    commands = parser.add_subparsers(dest='operation', required=True)
    for operation in ('preview', 'enable', 'status', 'revoke'):
        cmd = commands.add_parser(operation, allow_abbrev=False)
        if operation != 'preview':
            cmd.add_argument('--data', required=True, action=_Once, help='existing private Workbench data directory')
        if operation in ('preview', 'enable'):
            cmd.add_argument('--origin', required=True, action=_Once, help='one authorized HTTPS origin')
            cmd.add_argument('--pem', required=True, action=_Once, help='absolute local path to one public CA root')
        if operation == 'enable':
            cmd.add_argument('--confirm-sha256', required=True, action=_Once,
                             help='independently verified SHA-256 of the entire PEM')
            cmd.add_argument('--confirm-owner', required=True, action='store_true',
                             help='approve this service and trust scope for manual personal checks')
        if operation == 'revoke':
            cmd.add_argument('--confirm', required=True, action='store_true')
    return parser


def _run(args):
    if args.operation in ('preview', 'enable'):
        _ca()
        scope = _scope(_url(args.origin, origin=True))
        pem = _pem_path(args.pem)
        facts, _ = _material(pem, getattr(args, 'confirm_sha256', None))
        if args.operation == 'preview':
            return dict(ok=True, code='preview', origin_sha256=scope, **facts)
    path = _location(args.data)
    if args.operation == 'status':
        record = _load(path)
        if record is None:
            return dict(ok=True, code='disabled')
        facts, _ = _validated(record)
        return dict(ok=True, code='enabled', origin_sha256=record['origin_sha256'], **facts)
    with _writer(path):
        if args.operation == 'revoke':
            # Revocation must also work if the selected PEM has gone away.
            if _load(path) is None:
                return dict(ok=True, code='disabled')
            path.unlink()
            _sync_directory(path.parent)
            return dict(ok=True, code='revoked')
        if os.path.lexists(path):
            raise ApprovalError('already_enabled')
        record = dict(schema=_SCHEMA, pem=str(pem), origin_sha256=scope, revision=secrets.token_hex(32),
                      pem_sha256=facts['pem_sha256'], ca_sha256=facts['ca_sha256'])
        raw = (json.dumps(record, sort_keys=True, separators=(',', ':')) + '\n').encode('ascii')
        if len(raw) > 16384:
            raise ApprovalError('invalid_approval')
        corporate_bundle.publish_private_file(path, raw)
    return dict(ok=True, code='enabled', origin_sha256=scope, **facts)


def main(argv=None):
    try:
        result = _run(_parser().parse_args(argv))
    except ApprovalError as exc:
        result = dict(ok=False, code=exc.code)
    except (OSError, ValueError, TypeError, RuntimeError, NotImplementedError):
        result = dict(ok=False, code='approval_unavailable')
    print(json.dumps(result, sort_keys=True))
    return 0 if result['ok'] else 2


if __name__ == '__main__':
    raise SystemExit(main())
