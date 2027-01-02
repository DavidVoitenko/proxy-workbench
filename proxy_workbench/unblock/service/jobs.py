"""Background work of the service: one asyncio loop, jobs, confirmations, error codes and the action registry.

The asyncio modules of the package share one loop in a daemon thread. Blocking
calls get daemon threads of their own, so a stuck one never delays the exit of
the application. An error leaves here as a code from `CODES` and nothing else.
"""
from __future__ import annotations

import asyncio
from collections import OrderedDict
import contextvars
from contextlib import suppress
from dataclasses import dataclass, field, replace
import logging
from pathlib import Path
import re
import secrets
import threading
import time
import traceback

from ..nodes.model import UnblockError


HISTORY = 20                        # finished jobs that stay visible
PARALLEL = 8                        # jobs at the same time
REVIEW_SECONDS = 600                # how long a preview may be confirmed
WAIT = 55.0                         # the longest reply; the page gives up after a minute
_LOG = logging.getLogger('proxy_workbench.unblock')

# The interface has a text for the code on the right. The exact one stays next to it as `reason`.
ALIASES = {
    **dict.fromkeys(('not_installed', 'core_not_installed'), 'core_missing'),
    **dict.fromkeys(('source_failed', 'source_timeout', 'source_forbidden', 'source_http_error', 'source_not_found',
                     'source_dns_error', 'source_tls_error', 'source_unreachable', 'source_too_large',
                     'source_redirects', 'source_invalid', 'source_private_address', 'subscription_inactive'),
                    'subscription_failed'),
    **dict.fromkeys(('store_unwritable', 'store_unreadable', 'store_damaged', 'store_newer', 'store_unavailable',
                     'storage_error'), 'storage_failed'),
    **dict.fromkeys(('no_router', 'router_refused', 'no_port_control', 'no_home_network'), 'port_map_failed'),
    'store_busy': 'store_locked', 'nothing_recognized': 'invalid_link', 'unknown_id': 'unknown_node',
    'cdn_not_eligible': 'not_eligible', 'login_refused': 'ssh_auth_failed', 'invalid_login': 'ssh_auth_failed',
    'sudo_without_password_required': 'ssh_auth_failed', 'private_identity_required': 'invalid_identity',
    'server_timeout': 'ssh_unavailable', 'tor_transport_missing': 'transport_missing',
    'archive_unavailable': 'download_failed', 'download_timeout': 'download_failed',
    'profile_too_large': 'too_many_nodes', 'invalid_core_config': 'invalid_config', 'port_closed': 'server_unavailable', 'dns_failed': 'no_working_resolver',
}

# Every code the interface can receive. A code outside this list becomes `unavailable`, and its
# name goes to the log. tests/unblock/service/test_unblock_service.py compares the list with the modules.
CODES = frozenset('''
access_not_active already_bound api_unavailable blocked_by_protection
finish_rotation_first firewall_required go_build_failed no_rotation output_exists source_checkout_required
device_exists device_not_found domain_required
invalid_access invalid_cert_mode invalid_device invalid_endpoint invalid_label invalid_peer_id invalid_platform invalid_preset invalid_relay peer_not_found too_many_accesses too_many_peers
account_failed account_required activation_callback_failed adb_command_failed adb_server_required
adb_server_version_mismatch address_ambiguous address_attached address_changed
address_lost_after_switch address_not_allowed address_not_found address_open address_required address_slot_taken
address_unknown address_unreachable address_visible admin admin_required administrator_required airplane
allocation_unknown allow_public already_installed already_on already_open already_running already_started already_used altered
ambiguous_proxy android_install_refused android_too_old android_tools_changed android_verification_failed
api_missing apk_signature_failed app_only_starts archive_mismatch at auth auth_not_enforced auth_unconfirmed
allocation_unknown allow_public already_on already_open already_running already_started already_used altered
ambiguous_proxy api_missing app_only_starts apps_need_device apps_required apps_unsupported archive_mismatch at auth auth_not_enforced auth_unconfirmed
authorization_denied auto autostart bad_key bad_request binary_changed binary_mismatch binary_missing
binary_not_executable block_page browser_missing bundle_altered bundle_damaged bundle_too_large busy cancelled
blocked_by_protection clock_unavailable
carrier_nat cdn_edge_not_verified cdn_invalid_address cdn_invalid_limits cdn_invalid_range cdn_list_invalid
cdn_list_unavailable cdn_no_ranges cdn_reveals_name cdn_too_many_addresses cdn_too_many_ranges cdn_unknown_provider
chain_local_not_first chain_needs_udp chain_not_checked chain_repeats chain_too_short chain_unknown_node
chain_unsupported changed_file check_failed check_from_limited_network choose_archive_or_download choose_one_login
chunk_damaged chunks_missing cleanup_unconfirmed clock_skew clock_wrong cloud_action_failed cloud_auth
cloud_bad_response cloud_busy cloud_forbidden cloud_not_found cloud_protected cloud_quota cloud_rate_limited
cloud_rejected cloud_timeout cloud_unavailable cloud_unreachable component_not_in_file conf_changed
conf_extension_required configure_failed confirm_changed confirm_expired confirm_required confirmation_required
connect_failed connect_refused connect_timeout connected connecting connection_closed connection_failed
connection_refused connection_reset connection_timeout consent_required control_secret_required controller_denied
controller_failed controller_unavailable core_check_failed core_crashed core_download_failed core_mismatch
core_missing core_required core_start_failed core_timeout countries_avoided cover_unsuitable daily_limit_reached
daily_limit_required dataswitch debian_or_ubuntu_required degraded denied destination_exists destination_unavailable device device_busy device_failed
device_folder_unavailable device_lost device_needs_server device_refused device_timeout device_unavailable
device_without_geoip different_series disabled disconnected disk_full dnat_needs_ipv4 dns dns_method_unavailable
device_changed device_offline device_policy_refused downgrade_refused
dns_not_found dns_poisoned domain_too_long domains_required down download_failed download_refused duplicate_exit
duplicate_file duplicate_profile empty_file enabled entry_blocked entry_down entry_needed entry_not_needed event
exit_down exit_has_second_address exit_name_cannot_move exit_not_encrypted expired expired_or_incomplete_list fatal file_altered file_changed
file_dialog_unavailable file_exists file_manager_failed file_mismatch file_too_large file_unreadable file_unwritable
fingerprint_mismatch folder_missing forbidden fragment_needs_desync gateway_changed gateway_unavailable geoip_missing
guard_failed guest_not_found helper_copy_failed helper_does_not_start helper_failed helper_folder_unavailable helper_left helper_needs_app
helper_needs_systemd helper_newer helper_not_needed helper_not_registered helper_other helper_silent http_refused https_exit_required https_required identity_unavailable in_use
incompatible_update incomplete_pack insecure_api_address installation_cancelled installation_unconfirmed insufficient_storage
interrupted invalid invalid_account invalid_address invalid_answer invalid_apk
invalid_app
invalid_architecture invalid_archive invalid_arguments invalid_attempt invalid_binary invalid_bridge
invalid_capability invalid_cdn_sources invalid_certificate invalid_change_url invalid_checksum invalid_config
invalid_country invalid_cover invalid_credentials invalid_dns invalid_dns_catalog invalid_dns_options invalid_domain
invalid_ech invalid_encryption invalid_endpoint invalid_event invalid_exit invalid_expiry invalid_field invalid_file
invalid_file_name invalid_fingerprint invalid_format invalid_hash invalid_host_key invalid_identity invalid_interval
invalid_invite invalid_invite_ttl invalid_key invalid_kind invalid_kit invalid_label invalid_lifetime invalid_limit
invalid_limits invalid_link invalid_list invalid_list_signature invalid_lists invalid_manifest invalid_method invalid_minutes
invalid_mirror invalid_mirrors invalid_mode invalid_mtu invalid_name invalid_network invalid_node invalid_operator
invalid_option invalid_pack invalid_pack_signature invalid_pack_size invalid_password invalid_path invalid_peer_id invalid_pin
invalid_plan invalid_plugin invalid_pool invalid_port invalid_ports invalid_preset invalid_price invalid_private_key
invalid_probe invalid_profile invalid_protocol invalid_provider invalid_proxy invalid_public_key invalid_range invalid_reality
invalid_recovery_journal invalid_relay
invalid_region invalid_release invalid_reply invalid_request invalid_resolver invalid_result invalid_rules
invalid_scan_option invalid_secret invalid_selection invalid_server invalid_settings invalid_sha256 invalid_size
invalid_source invalid_strategy invalid_streams invalid_target invalid_task invalid_test_url invalid_timeout invalid_ttl
invalid_token invalid_tor_settings invalid_tun_dns invalid_turn_credentials invalid_turn_url invalid_upstream
invalid_url invalid_user invalid_utls invalid_vantage invalid_via invalid_way invalid_whitelist invalid_wifi
invalid_wifi_name invalid_window invalid_wg_config invalid_zone invite_already_used invite_expired ip_blocked ipv6_brackets issues_invalid job_missing
journal_cleanup_failed journal_write_failed key_passphrase_required key_required keychain_unavailable keys_damaged
keys_not_encrypted keys_too_large kill_switch_needs_server kill_switch_unavailable lan_needs_password last_user
launcher_unverified left_files length_mismatch limit_reached limited link_address_required link_too_long
linux_required list_invalid list_shrunk list_unavailable listen_needs_restart listener_unverified missing_or_unknown_file
local_helper_needs_bypass local_key_file local_only local_server looking_for_another_way
invalid_meeting meeting_denied meeting_full meeting_random meeting_silent meeting_taken meeting_udp door_open mirrors_failed
moat_country_unknown moat_failed moat_invalid_reply moat_no_transport moat_rejected moat_unavailable modem_adb_many
modem_adb_wireless modem_address modem_busy modem_data_off modem_exit_unknown modem_interval modem_kind
modem_left_offline modem_locked modem_method modem_missing modem_name modem_only_exit modem_options modem_password
modem_password_change modem_password_wrong modem_permission modem_probe modem_redirect modem_refused modem_reply
modem_timeout modem_tool_missing modem_unreachable modem_unsupported multiple_phones name_belongs_to_exit name_not_on_server
name_rejected name_required names_only network_unclear newer_result newer_task no_adb no_answer no_answer_here no_answers
no_bridges no_calls_server no_chunks no_cover_name no_exit_in_country no_first_server no_free_proxies no_mirrors
no_address no_name_passed no_names no_network no_nodes no_other_server no_own_proxies no_pair no_phone no_proxies_there
no_public_address no_ranges no_reachable_address no_route no_server_there no_sources no_subscription no_usable_servers
no_working_node no_working_resolver
node_loops_back node_unavailable nodes not_a_home_address not_a_program not_a_snowflake_proxy not_allowed not_applied
not_eligible not_encrypted not_found not_needed not_owned not_running not_started_yet nothing_supported
nothing_to_change nothing_to_merge nothing_to_report nothing_to_restore nothing_to_share nothing_worked off offline
old_address_gone one_owner openssh_required ordinary_user_required other_country other_vpn own_not_encrypted
own_proxies_unavailable own_server_forges own_silent pac_in_use pack_too_large package_state_unavailable passed_here
password_error password_required past_stopped peer_dns_failed peer_not_found pkexec_missing plan_not_found plan_outdated plan_required
platform_mismatch port_busy port_conflict
port_in_use port_map_failed port_requires_admin port_unavailable power ppp_disconnected ppp_status precheck_failed
primary_user_required private_conf_required private_key_stdin_required private_storage_unavailable probe_inconclusive problem profile_too_large
profile_without_proxy program_changed program_missing program_not_connected program_not_found program_start_failed
program_too_large protocol_not_offered proxies_running_low proxy_address_refused proxy_busy proxy_certificate
proxy_closed proxy_forbids proxy_kind_needed proxy_login_needed proxy_login_wrong proxy_no_https proxy_no_way
proxy_other_kind proxy_paid_out proxy_silent psiphon_config_incomplete psiphon_config_invalid psiphon_exited
psiphon_not_running psiphon_program_changed psiphon_program_missing psiphon_start_failed psiphon_storage
psiphon_timeout public public_address_required public_network public_nodes_need_consent
public_pool_requires_separate_consent public_sources_unavailable qr_too_long quic_blocked rate_limited read_failed
ready reality_required reason recovery_available recovery_pending recovery_requires_consent refused relay_closed
relay_identity relay_running relay_start_failed release_requires_consent remote_login_lost remote_login_tunnel
remote_port_unknown replace report_invalid report_rejected reserve_empty resolver_certificate resolver_failed resolver_no_answer
resolver_unreachable resource_limit restore_failed restore_unverified retained_package_or_state_changed review_changed review_required revoked rollback_unavailable root_required
rotation_check rotation_declined rotation_exit rotation_host rotation_in_progress rotation_in_use rotation_interval
rotation_invalid rotation_link rotation_link_http rotation_loop rotation_method rotation_off rotation_private
rotation_record_unreadable rotation_record_unwritable rotation_unfinished rotation_with_cache route_already_present
same_country same_server scan_of_another_server scope_changed second_server_seen server_ambiguous server_error
server_forged server_in_chain server_not_found server_not_running server_silent server_unavailable serversignature
session session_busy session_required settings_changed shield_on shows_address sign_in_first signature signer_mismatch
single_profile_and_service_required site_captcha site_country site_error site_rate_limited site_refused
site_refuses_all site_stopped_opening site_unclear site_unreachable sites_not_open sni_blocked socks4
socks4_unsupported socks_local_only source_empty ssh_auth_failed ssh_storage ssh_unavailable stage stale_preview
stale_review start_failed state stop_first stopped storage_failed store_locked subdomain_required subscription_device_required subscription_empty
subscription_failed subscription_link success summary_from_future summary_invalid summary_mismatch summary_not_saved
summary_outdated summary_unavailable summary_untrusted switch_failed switch_requires_consent system_proxy_changed
system_proxy_failed system_proxy_needs_open_port system_proxy_restored system_proxy_unsupported system_timeout
system_tool_missing systemd_required task_expired tcp_node_required telegram_proxy telegram_storage_failed
terms_required threshold_too_low throttled timeout tls tls_failed tls_intercepted token_missing too_large
too_large_for_qr too_many_attempts too_many_bridges too_many_devices too_many_domains too_many_entries too_many_files
too_many_guests too_many_nodes too_many_peers too_many_ports too_many_reports too_many_rows too_many_sites too_many_subscriptions
too_many_users tool_timeout tor_already_running tor_bootstrap_timeout tor_changed tor_circuits_remain tor_config_rejected
tor_control_refused tor_failed tor_geoip_missing tor_identity_pause tor_invalid tor_missing tor_not_allowed
tor_not_ready tor_not_running tor_outdated tor_ready tor_running tor_signature_invalid tor_start_failed
tor_start_timeout transfer_incomplete transport_failed transport_missing tripkit_no_servers truncated tun_failed tunnel_closed
tunnel_exited tunnel_not_ready tunnel_start_failed turn_algorithm_unsupported turn_auth_failed turn_bad_request turn_bad_response
turn_capacity turn_credentials_required turn_dns_failed turn_downgrade turn_family_unsupported turn_forbidden
turn_integrity turn_lost turn_needs_udp_node turn_peer_forbidden turn_quota turn_redirect turn_server_error turn_tls_failed
turn_transport_unsupported turn_unreachable unapproved_exit unauthorized unavailable unexpected_container unexpected_file unknown unknown_action unknown_client
unknown_device unknown_export unknown_format unknown_node unknown_provider unknown_resolver unknown_service
unknown_source unknown_task unlisted unreachable unsafe_binary unsafe_path unsafe_permissions unsafe_storage
unsupported_abi unsupported_adb unsupported_amnezia unsupported_binary unsupported_chain unsupported_cipher unsupported_command unsupported_ech unsupported_encryption
unsupported_field unsupported_flow unsupported_key_file unsupported_link unsupported_node unsupported_obfs
unsupported_pin unsupported_platform unsupported_plugin unsupported_protocol unsupported_scheme unsupported_security
unsupported_app_format unsupported_settings unsupported_system unsupported_tls unsupported_transport unsupported_type unsupported_version
until untrusted_version unverified up upload_damaged upload_incomplete upload_missing upload_out_of_order user_exists
user_not_found vault_key_lost vault_locked vault_unavailable vpn_is_on warp_account_gone warp_amnezia_incompatible
warp_invalid_account warp_invalid_response warp_no_endpoint warp_not_allowed warp_rate_limited warp_rejected
warp_storage warp_unavailable warp_unreachable watch_failed weak_password weak_secret wg_invalid_preshared_key
wg_missing_endpoint wg_missing_interface wg_missing_peer wg_not_conf
link_gone links_not_changed ovpn_beside ovpn_certificate ovpn_certificate_expired ovpn_code ovpn_damaged ovpn_files
ovpn_key ovpn_key_elsewhere ovpn_key_password ovpn_login ovpn_no_remote ovpn_not_file ovpn_script ovpn_server_file
ovpn_setting ovpn_static_key ovpn_tap ovpn_through_proxy ovpn_tls_key whitelist_off whitelist_only
whitelist_unclear windows_check_unavailable withdrawn wizard_changed wizard_file_damaged wizard_file_newer
write_failed wrong_answer wrong_checksum wrong_code wrong_password wrong_step wrong_version
'''.split())


class Reported(UnblockError):
    """A failure whose code was already translated for the interface."""

    def __init__(self, code, reason=None):
        super().__init__(code)
        self.reason = reason


def report(error, where):
    """One log line about an unexpected failure: its type and place. Never its text, which can quote a key."""
    frames = traceback.extract_tb(error.__traceback__)
    place = next((f'{Path(frame.filename).name}:{frame.lineno}' for frame in reversed(frames)
                  if 'proxy_workbench' in frame.filename), 'unknown')
    _LOG.warning('%s failed: %s at %s', where, type(error).__name__, place)


def code_of(error, where='unblock'):
    """The closed code of a failure and the module's more exact code, or None."""
    from proxy_workbench.network.system_proxy import ProxyError
    from proxy_workbench.vpn.exits import VpnError

    if isinstance(error, asyncio.CancelledError):
        return 'cancelled', None
    if isinstance(error, Reported):
        return error.code, error.reason
    code = str(error) if isinstance(error, ProxyError) else getattr(error, 'code', None)
    if not isinstance(error, (UnblockError, VpnError, ProxyError)) or type(code) is not str:
        report(error, where)
        return 'unavailable', None
    if code in ALIASES:
        return ALIASES[code], code if ALIASES[code] != code else None
    if code in CODES:
        # Why a network counts as public is a list of closed codes too, and the person has to see it.
        detail = str(getattr(error, 'detail', None) or '') if code == 'public_network' else ''
        return code, detail if re.fullmatch('[a-z_]+(, [a-z_]+)*', detail) else None
    _LOG.warning('%s failed: unlisted code %s', where, code if re.fullmatch('[a-z][a-z0-9_]{0,63}', code) else '?')
    return 'unavailable', None


def failure(error, where='unblock'):
    """The answer of the interface for a failure."""
    code, reason = code_of(error, where)
    return dict(ok=False, code=code, **({'reason': reason} if reason else {}))


async def blocking(function, *args, **options):
    """Run a blocking call outside the loop. A cancelled caller leaves it to end by itself."""
    loop = asyncio.get_running_loop()
    done, context = loop.create_future(), contextvars.copy_context()

    def finish(result, error):
        if done.done():
            return
        if error is None:
            done.set_result(result)
        else:
            done.set_exception(error)

    def work():
        result = error = None
        try:
            result = context.run(function, *args, **options)
        except BaseException as exc:
            error = exc
        with suppress(RuntimeError):        # The loop has closed, nobody waits any more.
            loop.call_soon_threadsafe(finish, result, error)

    threading.Thread(target=work, name='unblock-call', daemon=True).start()
    return await done


class Loop:
    """One asyncio loop in a daemon thread, started by the first coroutine."""

    def __init__(self):
        self._lock = threading.Lock()
        self._loop = self._thread = None
        self._closed = False

    def _ready(self):
        with self._lock:
            if self._closed:
                raise UnblockError('disabled')
            if self._loop is None:
                self._loop = asyncio.new_event_loop()
                self._thread = threading.Thread(target=self._loop.run_forever, name='unblock-loop', daemon=True)
                self._thread.start()
            return self._loop

    def submit(self, coroutine):
        """Start a coroutine from any thread and return its concurrent future."""
        try:
            return asyncio.run_coroutine_threadsafe(coroutine, self._ready())
        except BaseException:
            coroutine.close()
            raise

    def run(self, coroutine, timeout=10.0):
        """The result of a short coroutine, for a thread that may wait."""
        future = self.submit(coroutine)
        try:
            return future.result(timeout)
        except TimeoutError:
            if future.done():
                raise
            future.cancel()
            raise UnblockError('timeout') from None

    def soon(self, coroutine, patience=.8):
        """Wait briefly. None means the work goes on in the background."""
        future = self.submit(coroutine)
        try:
            return future.result(patience)
        except TimeoutError:
            if future.done():
                raise
            future.add_done_callback(_noted)
            return None

    def close(self, timeout=5.0):
        with self._lock:
            self._closed = True
            loop, thread, self._loop = self._loop, self._thread, None
        if loop is None:
            return

        async def drain():
            tasks = [task for task in asyncio.all_tasks() if task is not asyncio.current_task()]
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            await loop.shutdown_asyncgens()

        with suppress(TimeoutError, RuntimeError):
            asyncio.run_coroutine_threadsafe(drain(), loop).result(timeout)
        loop.call_soon_threadsafe(loop.stop)
        thread.join(timeout)
        if not thread.is_alive():
            loop.close()


def _noted(future):
    """A background step has its own way to tell about a failure. This only keeps the log honest."""
    if not future.cancelled() and (error := future.exception()) is not None:
        code_of(error, 'background')


@dataclass(eq=False)
class Job:
    """One long action. `result` is public, `answer` goes only to the request that waits for it."""

    action: str
    key: str
    id: str = field(default_factory=lambda: secrets.token_hex(8))
    done: int = 0
    total: int | None = None
    state: str = 'running'
    code: str | None = None
    reason: str | None = None
    result: dict | None = None
    answer: dict | None = field(default=None, repr=False)
    ended: float | None = None

    def __post_init__(self):
        self._stop, self._finished, self.future = threading.Event(), threading.Event(), None

    def progress(self, done, total=None, *_):
        self.done = int(done or 0)
        self.total = self.total if total is None else int(total)

    def stopped(self):
        """For blocking calls that ask whether to go on."""
        return self._stop.is_set()

    def public(self):
        return dict(id=self.id, action=self.action, done=self.done, total=self.total, state=self.state,
                    code=self.code, reason=self.reason, result=self.result,
                    # A confirmation, a password or an invitation waits for whoever has started this, see the action `answer`.
                    **({'more': True} if self.answer is not None else {}))


class Jobs:
    """Running jobs and a bounded history of the finished ones."""

    def __init__(self, loop, clock=time.time):
        self._loop, self._clock = loop, clock
        self._lock, self._rows = threading.RLock(), OrderedDict()

    def start(self, action, work, *, key=None, begun=None):
        """Run `await work(job)`. The same `key` never runs twice at once. `begun()` is called when nothing refuses it any
        more, before the first step and before the answer to the request.
        """
        job = Job(action, key or action)
        with self._lock:
            running = [row for row in self._rows.values() if row.state == 'running']
            if len(running) >= PARALLEL or any(row.key == job.key for row in running):
                raise UnblockError('busy')
            self._rows[job.id] = job
        try:
            if begun is not None:
                begun()
            job.future = self._loop.submit(self._run(job, work))
        except BaseException:
            self._finish(job, 'failed', 'disabled')
            raise
        # A job cancelled before its first step never reaches `_run`.
        job.future.add_done_callback(lambda _: self._finish(job, 'cancelled', 'cancelled'))
        return job

    async def _run(self, job, work):
        try:
            job.result = await work(job)
            self._finish(job, 'done')
        except asyncio.CancelledError:
            self._finish(job, 'cancelled', 'cancelled')
        except Exception as exc:
            if job.stopped():
                return self._finish(job, 'cancelled', 'cancelled')
            self._finish(job, 'failed', *code_of(exc, job.action))

    def _finish(self, job, state, code=None, reason=None):
        with self._lock:
            if job.state != 'running':
                return
            job.state, job.code, job.reason, job.ended = state, code, reason, self._clock()
            ended = [row for row in self._rows.values() if row.state != 'running']
            for row in sorted(ended, key=lambda row: row.ended)[:-HISTORY]:
                del self._rows[row.id]
        job._finished.set()

    def get(self, ident):
        with self._lock:
            job = self._rows.get(ident)
        if job is None:
            raise UnblockError('job_missing')
        return job

    def cancel(self, ident):
        job = self.get(ident)
        job._stop.set()
        if job.future is not None:
            job.future.cancel()
        return job

    def cancel_all(self, key=None):
        """Cancel everything that runs, or only the job with this key."""
        with self._lock:
            rows = [row.id for row in self._rows.values() if row.state == 'running' and key in (None, row.key)]
        for ident in rows:
            with suppress(UnblockError):
                self.cancel(ident)

    @staticmethod
    def wait(job, timeout=None):
        """True once the job has ended."""
        return job._finished.wait(timeout)

    @property
    def running(self):
        with self._lock:
            return any(row.state == 'running' for row in self._rows.values())

    def rows(self):
        with self._lock:
            return [row.public() for row in self._rows.values()]


class Confirmations:
    """Single-use tokens. Each belongs to the exact plan that was shown, and a new preview replaces it."""

    def __init__(self, clock=time.monotonic):
        self._clock, self._lock, self._plans = clock, threading.Lock(), {}

    def issue(self, action, plan):
        token = secrets.token_urlsafe(24)
        with self._lock:
            self._plans[action] = token, self._clock() + REVIEW_SECONDS, plan
        return token

    def take(self, action, token):
        if type(token) is not str or not token:
            raise UnblockError('confirm_required')
        with self._lock:
            saved = self._plans.get(action)
            if saved is None or not token.isascii() or not secrets.compare_digest(saved[0], token):
                raise UnblockError('confirm_expired')
            del self._plans[action]
        if self._clock() >= saved[1]:
            raise UnblockError('confirm_expired')
        return saved[2]

    def discard(self, action, token=None):
        with self._lock:
            if type(token) is str and token:
                saved = self._plans.get(action)
                if saved is None or not token.isascii() or not secrets.compare_digest(saved[0], token):
                    return
            self._plans.pop(action, None)

    def clear(self):
        with self._lock:
            self._plans.clear()


# Actions ----------------------------------------------------------------------

@dataclass(frozen=True)
class Action:
    name: str
    call: object
    fields: dict                    # name -> type, or (type, default) when it may be missing
    job: bool = False
    wait: bool = False
    local: bool = False             # needs only the saved list, so the owner of the folder is not asked
    key: str | None = None          # jobs with one key never run together
    begun: object = None            # for a job: what counts from the request on, see `Jobs.start`


ACTIONS = {}


def action(name, /, *, local=False, **fields):
    def register(function):
        ACTIONS[name] = Action(name, function, fields, local=local)
        return function
    return register


def job(name, /, *, wait=False, key=None, begun=None, **fields):
    def register(function):
        ACTIONS[name] = Action(name, function, fields, job=True, wait=wait, key=key, begun=begun)
        return function
    return register


def _typed(value, kind):
    if kind is float:
        return type(value) in (int, float)
    if kind is list:
        return type(value) is list and len(value) <= 5000 and all(type(item) is str for item in value)
    return type(value) is kind


def read(payload):
    """The action of a request and its checked fields. Anything unknown is refused."""
    if type(payload) is not dict or type(payload.get('action')) is not str:
        raise UnblockError('invalid_request')
    chosen = ACTIONS.get(payload['action'])
    if chosen is None:
        raise UnblockError('unknown_action')
    given = {name: value for name, value in payload.items() if name != 'action' and value is not None}
    later = given.pop('async', False) if chosen.job else False
    if type(later) is not bool or given.keys() - chosen.fields.keys():
        raise UnblockError('invalid_request')
    values = {}
    for name, kind in chosen.fields.items():
        kind, default = kind if type(kind) is tuple else (kind, UnblockError)
        if name not in given:
            if default is UnblockError:
                raise UnblockError('invalid_request')
            values[name] = default
        elif not _typed(given[name], kind):
            raise UnblockError('invalid_request')
        else:
            values[name] = given[name]
    return (replace(chosen, wait=False) if later else chosen), values


def perform(service, chosen, fields):
    """The answer of an action without `ok`. A job that has to wait keeps the request, but not forever."""
    if not chosen.job:
        return chosen.call(service, **fields) or {}
    row = service.jobs.start(chosen.name, lambda row: chosen.call(service, row, **fields), key=chosen.key,
                             begun=chosen.begun and (lambda: chosen.begun(service, **fields)))
    if not chosen.wait or not service.jobs.wait(row, WAIT):
        return dict(job=row.id)
    return answer(row)


def answer(row):
    """The result of a finished job with its private part. The private part is given once."""
    if row.state == 'running':
        raise UnblockError('busy')
    if row.state != 'done':
        raise Reported(row.code, row.reason)
    private, row.answer = row.answer, None
    return {**(row.result or {}), **(private or {})}
