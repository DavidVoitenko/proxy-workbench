// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Lang;

/**
 * Why a site does not open, with the codes of proxy_workbench/unblock/diagnosis/diagnose.py. The core
 * measures the network under the VPN, and this class only reads its answer.
 */
public final class SiteCheck {
    public static final List<String> CODES = Arrays.asList("ok", "dns_poisoned", "ip_blocked", "sni_blocked", "throttled",
        "tls_intercepted", "block_page", "quic_blocked", "whitelist_only", "site_refused", "site_rate_limited", "offline", "unknown");
    public static final List<String> ACTIONS = Arrays.asList("encrypted_dns", "desync", "use_node", "use_tcp_node", "use_reality",
        "cdn_front", "chain", "dns_tunnel", "turn_relay", "change_exit_ip", "wait_retry_after");
    public static final List<String> CONFIDENCE = Arrays.asList("low", "medium", "high");

    /** What a person can do on this phone, the best step first. */
    public enum Step { TURN_ON_BYPASS, CONNECT, ADD_KEY, OTHER_KEY, WAIT, OWN_SERVER }

    public final String host, code, confidence, udp;
    final String redirect;          // the site leads there, and the rest is about that host. Or null
    final List<String> also;        // other proven findings, the same codes
    public final List<String> actions;     // of the desktop, in its order
    public final int waitSeconds;          // the site asked for this pause, or -1
    public final boolean viaTunnel;        // another VPN answered, so this describes its route
    public final Boolean bypass;           // whether the divided first bytes opened the site here. Null: not tried
    final int form;                 // of them that worked, 1 to 3
    public final Allowed allowed;          // only when nothing foreign answered, or null
    final List<Map<String, Object>> evidence;

    /** Whether the network opens only approved sites. `active` is null when the probes prove neither. */
    public static final class Allowed {
        public final Boolean active, namePasses, addressPasses;
        final String confidence;
        final List<String> opened, silent;
        public final boolean clock;       // the date of the phone is wrong, so no certificate counts
        public final boolean noDatagrams; // this network lets none through, which some kinds of servers need

        public Allowed(Map<String, Object> answer) {
            active = answer.get("active") instanceof Boolean ? (Boolean) answer.get("active") : null;
            namePasses = answer.get("name_passes") instanceof Boolean ? (Boolean) answer.get("name_passes") : null;
            addressPasses = answer.get("address_passes") instanceof Boolean ? (Boolean) answer.get("address_passes") : null;
            confidence = word(answer, "confidence", CONFIDENCE);
            List<String> names = Json.strings(answer, "names");
            opened = Collections.unmodifiableList(names.isEmpty() ? Json.strings(answer, "addresses") : names);
            silent = Collections.unmodifiableList(Json.strings(answer, "blocked"));
            clock = Boolean.TRUE.equals(answer.get("clock"));
            Object udpValue = answer.get("udp");
            noDatagrams = "closed".equals(udpValue) || "filtered".equals(udpValue);
        }

        public String title() { return Lang.t(clock ? "trouble_clock" : active == null ? "allowed_unclear" : active ? "allowed_yes" : "allowed_no"); }

        /** The proof, for those who want it. */
        public String detail() {
            return Lang.join(opened.isEmpty() ? "" : Lang.t("allowed_opened", String.join(", ", opened)),
                silent.isEmpty() ? "" : Lang.t("allowed_silent", String.join(", ", silent)));
        }
    }

    private static String word(Map<String, Object> answer, String name, List<String> known) {
        String value = Json.string(answer, name);
        if (!known.contains(value)) throw new OpenNodes.Failure("invalid_json");
        return value;
    }

    @SuppressWarnings("unchecked")
    public SiteCheck(Map<String, Object> answer) {
        host = Json.string(answer, "host");
        code = word(answer, "code", CODES);
        confidence = word(answer, "confidence", CONFIDENCE);
        udp = Json.string(answer, "udp");
        redirect = answer.get("redirect") == null ? null : Json.string(answer, "redirect");
        also = Collections.unmodifiableList(Json.strings(answer, "also"));
        if (!CODES.containsAll(also)) throw new OpenNodes.Failure("invalid_json");
        viaTunnel = Json.flag(answer, "via_tunnel");
        String opened = Json.string(answer, "bypass");
        bypass = opened.isEmpty() ? null : (Boolean) opened.equals("opens");
        form = (int) Json.number(answer, "form");
        allowed = answer.get("whitelist") == null ? null : new Allowed(Json.object(answer.get("whitelist")));
        waitSeconds = answer.get("retry_after") == null ? -1 : (int) Math.min(Json.number(answer, "retry_after"), Integer.MAX_VALUE);
        List<String> plan = new ArrayList<>();
        for (Object item : Json.list(answer, "advice")) plan.add(word(Json.object(item), "action", ACTIONS));
        actions = Collections.unmodifiableList(plan);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Object item : Json.list(answer, "evidence")) rows.add(Json.object(item));
        evidence = Collections.unmodifiableList(rows);
    }

    /** The site as typed, or null. A full address is reduced to its host. */
    public static String site(String typed) {
        if (typed.length() > 4096) return null; // a whole pasted page is no address, and reading it would take seconds
        String text = typed.trim().replaceFirst("(?i)^[a-z][a-z0-9+.-]*://", "").replaceFirst("[/?#].*$", "").replaceFirst("^.*@", "");
        if (!text.startsWith("[") && text.indexOf(':') == text.lastIndexOf(':')) text = text.replaceFirst(":[0-9]*$", "");
        try {
            String host = OpenNodes.host(text).replaceFirst("\\.$", "");
            return host.indexOf('.') > 0 || host.indexOf(':') >= 0 ? host : null;
        } catch (OpenNodes.Failure invalid) {
            return null;
        }
    }

    /** The network itself does not stop this site: it opens, or refuses on its own. */
    public boolean opens() { return code.equals("ok") || code.equals("quic_blocked"); }

    /** Steps of this phone. hasKeys: the list is not empty. */
    public List<Step> steps(boolean hasKeys) {
        List<Step> steps = new ArrayList<>();
        // The bypass was tried here a moment ago, so its result outweighs the general advice.
        if (Boolean.TRUE.equals(bypass)) steps.add(Step.TURN_ON_BYPASS);
        for (String action : actions) {
            Step step;
            switch (action) {
                case "encrypted_dns": case "desync": step = bypass == null ? Step.TURN_ON_BYPASS : null; break;
                case "use_node": case "use_tcp_node": step = hasKeys ? Step.CONNECT : Step.ADD_KEY; break;
                case "change_exit_ip": step = hasKeys ? Step.OTHER_KEY : Step.ADD_KEY; break;
                case "wait_retry_after": step = Step.WAIT; break;
                default: step = Step.OWN_SERVER;
            }
            if (step != null && !steps.contains(step)) steps.add(step);
        }
        return steps;
    }

    /** One or two sentences with the reason. */
    public String title() { return Lang.t("why_" + code); }

    /** What weakens or completes it. A weak result never sounds like a fact. */
    public String detail() {
        return Lang.join(redirect == null ? "" : Lang.t("why_redirect", redirect), certainty(),
            code.equals("whitelist_only") && allowed != null ? allowed.detail() : "");
    }

    String certainty() {
        if (code.equals("ok") || code.equals("unknown") || confidence.equals("high")) return "";
        return Lang.t(confidence.equals("medium") ? "why_likely" : "why_unsure");
    }

    /** Why a step helps, and for the steps that lead away from this phone what to ask for. */
    public static String advice(String action) { return Lang.t("advice_" + action); }

    public static String button(Step step) {
        switch (step) {
            case TURN_ON_BYPASS: return Lang.t("bypass_on");
            case CONNECT: return Lang.t("connect");
            case ADD_KEY: return Lang.t("add_key");
            case OTHER_KEY: return Lang.t("other_address");
            default: throw new IllegalArgumentException(); // words, not a button
        }
    }

    public static String pause(int seconds) {
        return seconds < 0 ? advice("wait_retry_after") : Lang.t("wait_time", seconds < 90 ? Lang.t("seconds", seconds) : Lang.t("minutes", (seconds + 59) / 60));
    }
}
