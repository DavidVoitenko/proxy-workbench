"""Apply a previously approved DNS Lab choice to a sing-box selector."""
from __future__ import annotations

from contextlib import ExitStack, suppress
import hashlib
import hmac
import json
import os
import re

from proxy_workbench.base import local_files as corporate_bundle
from ..corporate import ca as corporate_ca
from proxy_workbench.vpn.devices import bundle as device_bundle, bundle_check as device_bundle_check
from . import lab, lab_profile as dns_lab_profile
from proxy_workbench.proxies.export import service as exportsvc
from proxy_workbench.vpn import core as vpn_core
from . import lab_refresh as dns_lab_refresh
from proxy_workbench.sites.regions import presets as region_presets
from proxy_workbench.vpn import distribution as vpn_distribution
from proxy_workbench.vpn.exits import VpnError
from proxy_workbench.workspace.transfer import _stat_stamp


_MIN_TLS_VERSION = '1.2'


def _once(values):
    if not values or len(values) != 1:
        raise lab.LabInputError('invalid_option')
    return values[0]


def _checker(args, version):
    if bool(args.check_client) != args.confirm_client_check:
        raise lab.LabInputError('client_confirmation_required')
    if not args.check_client:
        return None
    target, path, digest = _once(args.check_client)
    if target != 'sing-box@' + version:
        raise lab.LabInputError('invalid_client_pin')
    try:
        return device_bundle_check.Pin(path, digest.lower())
    except VpnError as error:
        raise lab.LabInputError(error.code) from None


def _render(source, version, port, transport, ca, credentials):
    # Reuse the reviewed selector converter. It retains original exit IDs,
    # even when an omitted login would change a recomputed ID or default.
    if 'proxy-groups' not in source:
        raise lab.LabInputError('unsupported_sing_box_profile')
    try:
        pool, tags, policy = device_bundle._profile(vpn_core._encode(source).to_bytes(), 'clash')
        _, data = device_bundle._client('sing-box', version, pool, tags, policy, credentials)
        if data is None:
            raise ValueError
        document = json.loads(data)
    except (ValueError, KeyError, TypeError):
        raise lab.LabInputError('unsupported_sing_box_profile') from None
    return with_dns(document, version, port, transport, ca)


def with_dns(document, version, port, transport, ca):
    """Add the same resolver to a freshly reviewed selector for export or delivery."""
    try:
        # Only embed public CA certificates from the exact approved snapshot.
        _, pem = corporate_ca._inspect(ca.path, ca.sha256)
    except (OSError, ValueError):
        raise lab.LabInputError('invalid_ca') from None

    tag = 'dns-lab'
    server = dict(type={'dot': 'tls', 'doh': 'https'}[transport], tag=tag,
                  server=lab.HOST, server_port=port,
                  tls=dict(enabled=True, server_name=lab.HOST, min_version=_MIN_TLS_VERSION,
                           insecure=False, certificate=[pem]))
    if transport == 'doh':
        server['path'] = '/dns-query'
    # The DNS endpoint itself is numeric. Resolve outbound hostnames with
    # the same server as internal lookups, without a bootstrap resolver.
    document['dns'] = dict(servers=[server], final=tag)
    document['route']['default_domain_resolver'] = tag
    if not exportsvc.check_singbox(document, version)[0]:
        raise lab.LabInputError('incompatible_target')
    return vpn_core._encode(document).to_bytes()


def _exact_file(path, content):
    with vpn_distribution._read(path) as (stream, info):
        if info.st_size != len(content) or stream.read(info.st_size + 1) != content:
            raise ValueError
        return _stat_stamp(info)


def _previous(args, target, source, ca_file, version):
    """Prove that DNS is the only change. An archived release never authorizes a new export."""
    if not args.refresh_from:
        lab.validate_output_path(target)
        return {}, None
    revision, name, selection, binding = _once(args.refresh_from)
    if (not re.fullmatch('[1-9][0-9]{0,15}', revision) or int(revision) >= args.region_revision
            or not re.fullmatch('[a-fA-F0-9]{64}', binding)):
        raise lab.LabInputError('invalid_previous_profile')
    try:
        folder = region_presets._directory(args.data)
        release, = folder.glob(f'{int(revision):016d}-*.json')
    except (ValueError, OSError):
        raise lab.LabInputError('invalid_previous_release') from None
    reference = dns_lab_refresh.check_history(args, release)
    if reference['profile'] != name:
        raise lab.LabInputError('invalid_previous_release')
    old, port, transport, ca = dns_lab_profile._load_selection(
        (source, selection), ca_file, confirm_credentials=args.confirm_credentials, expected_binding=binding.lower())
    if reference['transport'] != transport:
        raise lab.LabInputError('dns_transport_mismatch')
    expected = _render(old, version, port, transport, ca, args.confirm_credentials)
    try:
        stamp = _exact_file(target, expected)
    except (ValueError, OSError):
        raise lab.LabInputError('invalid_previous_profile') from None
    details = dict(previous_revision=int(revision), previous_profile=name, previous_transport=transport)
    return details, (stamp, release.name, binding.lower(), hashlib.sha256(expected).hexdigest())


def _publish_region(args, target, parent, content, recheck, previous):
    """Stage privately, then serialize final consent checks and activation with catalog installs."""
    if os.name == 'nt':
        from . import lab_windows as dns_lab_windows

        try:
            with ExitStack() as publication:
                def confirm():
                    folder = region_presets._directory(args.data)
                    publication.enter_context(region_presets._install_lock(folder, blocking=False))
                    recheck()

                dns_lab_windows.publish_file(target, parent, content, confirm,
                                             previous_stamp=previous[0] if previous else None)
        except region_presets.PresetError as error:
            raise lab.LabInputError(error.code) from None
        except RuntimeError:
            raise lab.LabInputError('output_unwritable') from None
        return []

    with corporate_bundle._directory(target.parent) as fd:
        if fd is not None and not os.path.samestat(parent, os.fstat(fd)):
            raise lab.LabInputError('plan_changed')
        name = '.pwb-dns-' + os.urandom(16).hex()
        stage = name if fd is not None else target.parent / name
        dest = target.name if fd is not None else target
        created = {}
        try:
            corporate_bundle._write(fd, stage, content, created)
            folder = region_presets._directory(args.data)
            with region_presets._install_lock(folder, blocking=False):
                staged = _exact_file(target.parent / name, content)
                recheck()
                current = lab._local_path(target).parent.lstat()
                vpn_distribution._safe(current, directory=True)
                if (not os.path.samestat(parent, current) or staged[:2] != _stat_stamp(created[stage])[:2]
                        or staged != _stat_stamp(os.stat(stage, dir_fd=fd, follow_symlinks=False))):
                    raise lab.LabInputError('plan_changed')
                if previous:
                    if previous[0] != _stat_stamp(os.stat(dest, dir_fd=fd, follow_symlinks=False)):
                        raise lab.LabInputError('plan_changed')
                    os.replace(stage, dest, src_dir_fd=fd, dst_dir_fd=fd)
                else:
                    corporate_bundle._publish(fd, stage, dest)
        except region_presets.PresetError as error:
            raise lab.LabInputError(error.code) from None
        except RuntimeError:
            raise lab.LabInputError('output_unwritable') from None
        finally:
            if stage in created:
                with suppress(OSError):
                    if os.path.samestat(created[stage], os.stat(stage, dir_fd=fd, follow_symlinks=False)):
                        os.unlink(stage, dir_fd=fd)
        if fd is not None:
            try:
                os.fsync(fd)
            except OSError:
                return ['directory_sync_failed']
    return []


def export(args):
    if not args.confirm_owner:
        raise lab.LabInputError('profile_confirmation_required')
    version = _once(args.client_version)
    try:
        # Typed DNS servers and route.default_domain_resolver require 1.12.
        if device_bundle_check.approved_minimum('sing-box', version) < device_bundle_check.TYPED_DNS_FROM:
            raise ValueError
    except ValueError:
        raise lab.LabInputError('incompatible_target') from None
    pin = _checker(args, version)
    regional = args.command == 'export-region-sing-box'
    if regional:
        try:
            args.data = lab._local_path(args.data)
        except (OSError, ValueError):
            raise lab.LabInputError('unsafe_storage') from None
        profile, binding, reference = choice = dns_lab_profile._region_choice(args)
    else:
        if not args.binding_sha256 or not re.fullmatch('[a-fA-F0-9]{64}', _once(args.binding_sha256)):
            raise lab.LabInputError('lab_binding_required')
        binding = args.binding_sha256[0].lower()
        profile = _once(args.profile)
    ca_file = _once(args.ca_file)
    destination = _once(args.output)
    try:
        target = lab._local_path(destination)
        parent = target.parent.lstat()
        if regional:
            vpn_distribution._safe(parent, directory=True)
            if os.path.samefile(target.parent, args.data / 'region-presets') or destination == '-':
                raise ValueError
    except (OSError, ValueError):
        raise lab.LabInputError('output_unwritable') from None
    if regional:
        history, previous = _previous(args, target, profile[0], ca_file, version)
    else:
        lab.validate_output_path(destination)

    def approved():
        return dns_lab_profile._load_selection(
            profile, ca_file, confirm_credentials=args.confirm_credentials, expected_binding=binding)

    def recheck():
        approved()
        if regional:
            if _previous(args, target, profile[0], ca_file, version) != (history, previous):
                raise lab.LabInputError('plan_changed')
            if dns_lab_profile._region_choice(args) != choice:
                raise lab.LabInputError('revision_changed')

    source, port, transport, ca = approved()
    if regional and transport != reference['transport']:
        raise lab.LabInputError('dns_transport_mismatch')
    content = _render(source, version, port, transport, ca, args.confirm_credentials)
    plan = dict(target='sing-box', client_version=version, transport=transport,
                trust='dns_server_ca', fallback=False, client_check='not_run',
                exits=len(source['proxies']), destination_restricted=source['rules'][-1] == 'MATCH,REJECT',
                credentials=any('username' in row for row in source['proxies']))
    if regional:
        plan.update(country=args.region_preset.upper(), revision=args.region_revision,
                    release_sha256=args.region_sha256.lower(), dns_profile=reference['profile'],
                    publisher_sha256=hashlib.sha256(bytes.fromhex(args.region_key)).hexdigest(), **history)
    if pin:
        check = device_bundle_check.check('sing-box', version, pin, content, typed_dns=True)
        plan.update(client_check=check['status'], client_check_details=check)
        if check['status'] != 'passed':
            plan.update(status='refused')
            return dict(version=lab.VERSION, verdict='fail', reason=check['status'], profile=plan)
    digest = hashlib.sha256(vpn_core._encode(plan).to_bytes())
    for value in (bytes.fromhex(binding), os.fsencode(target), content):
        digest.update(hashlib.sha256(value).digest())
    if pin:
        digest.update(hashlib.sha256(os.fsencode(pin.path)).digest())
        digest.update(bytes.fromhex(pin.sha256))
    if regional:
        digest.update(hashlib.sha256(os.fsencode(args.data)).digest())
        digest.update(vpn_core._encode([parent.st_dev, parent.st_ino, previous]).to_bytes())
    preview = digest.hexdigest()
    if args.confirm_export is None:
        if pin or regional:
            recheck()
        plan.update(status='preview', preview_sha256=preview)
    else:
        confirmation = _once(args.confirm_export)
        if not re.fullmatch('[a-f0-9]{64}', confirmation) or not hmac.compare_digest(confirmation, preview):
            raise lab.LabInputError('plan_changed')
        # Revalidate the binding to the original bytes after rendering.
        try:
            if regional:
                warnings = _publish_region(args, target, parent, content, recheck, previous)
                if warnings:
                    plan.update(warnings=warnings)
            elif os.name == 'nt':
                from . import lab_windows as dns_lab_windows
                dns_lab_windows.publish_file(target, parent, content, approved)
            else:
                approved()
                corporate_bundle.publish_private_file(target, content, expected_parent=parent)
        except lab.LabInputError:
            raise
        except FileExistsError:
            raise lab.LabInputError('output_exists') from None
        except (OSError, ValueError, NotImplementedError):
            raise lab.LabInputError('output_unwritable') from None
        plan.update(status='updated' if regional and previous else 'written')
    return dict(version=lab.VERSION, verdict='pass', profile=plan)
