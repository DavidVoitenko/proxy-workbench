// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

/** What happened and what to do, for the closed codes of the other classes. A code itself is never shown. */
public final class Problem {
    private static final String[][] GROUPS = {
        {"error_key", "nothing_recognized", "invalid_credentials", "invalid_ech", "invalid_field", "invalid_link", "invalid_pin", "invalid_plugin",
            "invalid_port", "invalid_reality", "invalid_server", "invalid_address", "invalid_text", "invalid_json"},
        {"error_key_kind", "unsupported_field", "unsupported_flow", "unsupported_plugin", "unsupported_security", "unsupported_transport",
            "unsupported_type"},
        {"error_other_app", "unsupported_format"},
        {"error_socks4", "socks4_unsupported"},
        {"error_telegram", "telegram_proxy"},
        {"error_brackets", "ipv6_brackets"},
        {"error_too_many", "too_large"},
        {"error_subscription", "subscription_unreachable", "subscription_refused"},
        {"error_password", "wrong_password"},
        {"error_file", "bundle_damaged", "bundle_altered", "bundle_too_large", "not_encrypted", "chunk_damaged", "invalid_file"},
        {"error_newer", "unsupported_version", "newer_task"},
        {"error_task", "invalid_task", "invalid_result"},
        {"error_no_network", "no_network", "network_changed"},
        {"error_vpn_on", "vpn_is_on"},
        {"error_codes", "too_large_for_qr"},
        {"error_nothing_to_share", "nothing_to_share", "no_nodes"},
        {"error_nothing_to_report", "nothing_to_report"},
        {"error_unverified", "unverified"},
        {"kit_foreign", "kit_foreign"},
        {"update_gone", "update_gone"},
        {"error_mirrors", "mirrors_failed"},
        {"error_site", "invalid_site"},
        {"error_storage", "not_saved"},
        {"ovpn_err_script", "ovpn_script"},
        {"ovpn_err_setting", "ovpn_setting"},
        {"ovpn_err_files", "ovpn_files"},
        {"ovpn_err_locked", "ovpn_locked"},
        {"ovpn_err_expired", "ovpn_expired"},
        {"ovpn_err_damaged", "ovpn_damaged"},
        {"ovpn_err_login", "ovpn_login"},
        {"scan_nothing", "no_code"},
        {"error_bridges", "no_bridges"},
        {"family_bad_code", "family_code"},
        {"family_wifi", "family_network"},
        {"family_none", "family_empty"},
        {"family_move_old", "family_old"},
        {"family_move_foreign", "family_foreign"},
        {"warp_kept", "warp_unreachable", "warp_busy", "warp_down", "warp_refused", "warp_answer", "warp_invalid", "warp_silent", "warp_cut"},
    };

    private Problem() { }

    public static String name(String code) {
        for (String[] group : GROUPS) for (int i = 1; i < group.length; i++) if (group[i].equals(code)) return group[0];
        return "error_generic";
    }

    public static String text(String code) { return Lang.t(name(code)); }
}
