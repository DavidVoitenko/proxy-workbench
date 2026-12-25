// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;
import java.util.Map;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.check.SelfCheck;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.NetState;

/**
 * Pure plain-text support report built from closed values and sanitized crash lines.
 * Nothing here opens a connection or writes to disk. No Android imports.
 */
public final class SupportReport {
    private static final int MAX_CRASH_LINES = 10;
    private static final Pattern VERSION = Pattern.compile("[0-9A-Za-z._-]{1,24}");
    private static final Pattern RELEASE = Pattern.compile("[0-9.]{1,12}");
    private static final Pattern URL = Pattern.compile("(?i)(?:https?|wss?|socks[45][ah]?|vless|vmess|trojan|ss|ssr|hysteria2?|hy2|tuic|anytls|tg)://\\S+");
    private static final Pattern IPV4 = Pattern.compile("\\b(?:\\d{1,3}\\.){3}\\d{1,3}(?::\\d+)?\\b");
    private static final Pattern IPV6 = Pattern.compile("(?i)\\b(?:[0-9a-f]{0,4}:){2,}[0-9a-f]{0,4}\\b");
    private static final Pattern EMAIL = Pattern.compile("(?i)\\b[\\w.+-]+@[\\w.-]+\\.[a-z]{2,}\\b");
    private static final Pattern DOMAIN = Pattern.compile("(?i)\\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+(?:com|org|net|io|ru|me|dev|app|info|biz|test|example|invalid|local|onion|xyz|co|de|fr|uk|us|ir|cn|ua|kz|by|uz)\\b");
    private static final Pattern SECRET = Pattern.compile("\\b(?:sk-|ghp_|gho_|github_pat_|AIza)[A-Za-z0-9_-]{8,}\\b|\\b[A-Za-z0-9+/_-]{32,}={0,2}\\b");

    private SupportReport() { }

    public static final class Input {
        public String appVersion;
        public String androidRelease;
        public int sdkInt;
        public String pressed;
        public Trouble.Reason reason;
        public String problemCode;
        public NetState.Kind netKind = NetState.Kind.UNKNOWN;
        public String link;
        public Map<AutoWay.Way, AutoWay.Mark> ways;
        public SelfCheck.Report selfCheck;
        public String crashText;
    }

    /** Plain sentence for a closed Trouble.Reason. Never returns empty text. */
    public static String explainReason(Trouble.Reason reason) {
        if (reason == null) return Trouble.Reason.UNKNOWN.text();
        String text = reason.text();
        return text == null || text.trim().isEmpty() ? Trouble.Reason.UNKNOWN.text() : text;
    }

    /** Plain sentence for a closed error code from AutoWay or Problem. */
    public static String explainCode(String code) {
        if (code != null && !code.trim().isEmpty()) {
            Trouble.Reason reason = Trouble.of(code);
            if (reason != Trouble.Reason.UNKNOWN) return explainReason(reason);
            String text = Problem.text(code);
            if (text != null && !text.trim().isEmpty()) return text;
        }
        return Problem.text("error_generic");
    }

    private static String pressedLabel(String pressed) {
        if ("connect".equals(pressed)) return "Connect";
        if ("more".equals(pressed)) return "More";
        if ("health".equals(pressed)) return "Is everything all right";
        if ("help".equals(pressed)) return "Help";
        return "App";
    }

    private static String safeLink(String link) {
        if ("wifi".equals(link) || "mobile".equals(link) || "vpn".equals(link)) return link;
        return link == null || link.isEmpty() ? "none" : "other";
    }

    private static String safeNetKind(NetState.Kind kind) {
        if (kind == NetState.Kind.APPROVED_ONLY) return "approved_only";
        if (kind == NetState.Kind.ORDINARY) return "ordinary";
        if (kind == NetState.Kind.NO_INTERNET) return "no_internet";
        return "unknown";
    }

    private static String sanitize(String raw, Pattern pattern, String fallback) {
        if (raw == null) return fallback;
        String clean = raw.trim();
        return pattern.matcher(clean).matches() ? clean : fallback;
    }

    static String scrubCrash(String raw) {
        if (raw == null || raw.trim().isEmpty()) return "";
        StringBuilder out = new StringBuilder();
        int count = 0;
        for (String line : raw.replace("\r\n", "\n").split("\n")) {
            if (count >= MAX_CRASH_LINES) break;
            String scrubbed = scrubCrashLine(line);
            if (scrubbed.isEmpty()) continue;
            if (out.length() > 0) out.append('\n');
            out.append(scrubbed);
            count++;
        }
        return out.toString();
    }

    private static String stripSensitive(String line) {
        String text = line == null ? "" : line.replace('\r', ' ').replace('\n', ' ').replace('\t', ' ').trim();
        if (text.isEmpty()) return "";
        text = URL.matcher(text).replaceAll("[link]");
        text = EMAIL.matcher(text).replaceAll("[email]");
        text = IPV4.matcher(text).replaceAll("[ip]");
        text = IPV6.matcher(text).replaceAll("[ip]");
        text = SECRET.matcher(text).replaceAll("[secret]");
        text = DOMAIN.matcher(text).replaceAll("[site]");
        return text;
    }

    static String scrubCrashLine(String line) {
        String text = stripSensitive(line);
        return text.isEmpty() ? "" : Trace.message(text);
    }

    /** Preserves localized Unicode text (e.g. Russian) for closed-resource sentences. */
    static String cleanSentence(String line) {
        return stripSensitive(line).replace('\u2014', '-').replace('\u2013', '-').replaceAll("\\s+", " ").trim();
    }

    /** Build the full preview text shown to the person before anything is copied. */
    public static String build(Input in) {
        Input data = in == null ? new Input() : in;
        StringBuilder out = new StringBuilder();
        out.append("Workbench VPN ").append(sanitize(data.appVersion, VERSION, "unknown"));
        out.append("\nAndroid ").append(sanitize(data.androidRelease, RELEASE, "unknown"));
        if (data.sdkInt > 0 && data.sdkInt < 100) out.append(" (API ").append(data.sdkInt).append(')');
        out.append("\nPressed: ").append(pressedLabel(data.pressed));

        if (data.reason != null) {
            String code = data.reason.name().toLowerCase(Locale.ROOT);
            out.append("\nCode: ").append(code).append(" (").append(cleanSentence(explainReason(data.reason))).append(')');
        } else if (data.problemCode != null && data.problemCode.matches("[a-z][a-z0-9_]{0,63}")) {
            out.append("\nCode: ").append(data.problemCode).append(" (").append(cleanSentence(explainCode(data.problemCode))).append(')');
        }

        out.append("\nNetwork: ").append(safeNetKind(data.netKind));
        if (data.link != null) out.append(" (").append(safeLink(data.link)).append(')');

        if (data.ways != null && !data.ways.isEmpty()) {
            StringBuilder tried = new StringBuilder();
            for (AutoWay.Way way : AutoWay.Way.values()) {
                AutoWay.Mark mark = data.ways.get(way);
                if (mark == null || mark == AutoWay.Mark.WAITING) continue;
                if (tried.length() > 0) tried.append(", ");
                tried.append(way.name().toLowerCase(Locale.ROOT)).append(" (").append(mark.name().toLowerCase(Locale.ROOT)).append(')');
            }
            if (tried.length() > 0) out.append("\nTried: ").append(tried);
        }

        if (data.selfCheck != null) {
            out.append("\nSelf-check: ").append(data.selfCheck.overall.name().toLowerCase(Locale.ROOT));
            if (data.selfCheck.firstIssue != null) {
                out.append(" (").append(data.selfCheck.firstIssue.item.name().toLowerCase(Locale.ROOT))
                    .append('/').append(data.selfCheck.firstIssue.code).append(')');
            }
        }

        String crash = scrubCrash(data.crashText);
        if (!crash.isEmpty()) out.append("\nCrash:\n").append(crash);
        return out.toString();
    }

    /** Combine the person's optional note above the technical report. */
    public static String combine(String userNote, String report) {
        String note = userNote == null ? "" : userNote.trim();
        String body = report == null ? "" : report.trim();
        if (note.isEmpty()) return body;
        if (body.isEmpty()) return note;
        return note + "\n\n" + body;
    }
}
