// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.UnsupportedEncodingException;
import java.net.URLEncoder;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.check.SelfCheck;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.NetState;

/**
 * Pure plain-text support report built from closed values and sanitized crash lines.
 * Nothing here opens a connection or writes to disk. No Android imports.
 */
public final class SupportReport {
    public static final int MAX_MAILTO = 1800;
    static final String SHORTENED = "[shortened; full report is copied]";
    private static final int MAX_CRASH_LINES = 32;
    private static final Pattern VERSION = Pattern.compile("[0-9A-Za-z._-]{1,24}");
    private static final Pattern RELEASE = Pattern.compile("[0-9.]{1,12}");
    private static final Pattern URL = Pattern.compile("(?i)(?:https?|wss?|socks[45][ah]?|vless|vmess|trojan|ss|ssr|hysteria2?|hy2|tuic|anytls|tg)://\\S+");
    private static final Pattern IPV4 = Pattern.compile("\\b(?:\\d{1,3}\\.){3}\\d{1,3}(?::\\d+)?\\b");
    private static final Pattern IPV6 = Pattern.compile("(?i)\\b(?:[0-9a-f]{0,4}:){2,}[0-9a-f]{0,4}\\b");
    private static final Pattern EMAIL = Pattern.compile("(?i)\\b[\\w.+-]+@[\\w.-]+\\.[a-z]{2,}\\b");
    private static final Pattern DOMAIN = Pattern.compile("(?i)\\b(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+(?:com|org|net|io|ru|me|dev|app|info|biz|test|example|invalid|local|onion|xyz|co|de|fr|uk|us|ir|cn|ua|kz|by|uz)\\b");
    private static final Pattern SECRET = Pattern.compile("\\b(?:sk-|ghp_|gho_|github_pat_|AIza)[A-Za-z0-9_-]{8,}\\b|\\b[A-Za-z0-9+/_-]{32,}={0,2}\\b");
    private static final Pattern THREAD_LINE = Pattern.compile("^thread [\\w -]{1,40}$");
    private static final Pattern JAVA_FRAME = Pattern.compile("^  (?:[a-z][a-z0-9_]*\\.)*[A-Z][A-Za-z0-9_$]*\\.[A-Za-z_$<][A-Za-z0-9_$<>]*(?::-?[0-9]{1,6})?$");
    private static final Pattern NATIVE_FRAME = Pattern.compile("^  (?:(?:android|art|skia|std)::[\\w:~<>]{3,}|_ZN?[\\w]{6,}|lib[\\w.+-]{2,40}\\.so|(?:Gr|Sk|egl|gl|vk)[A-Z]\\w+(?:::~?\\w+)?)$");
    private static final Pattern GO_PLACE = Pattern.compile("^    [A-Za-z0-9_.-]+\\.(?:go|s):[0-9]{1,6}$");
    private static final Pattern GO_CALL_MOD = Pattern.compile("^  (?:workbench\\.local|github\\.com|golang\\.org|google\\.golang\\.org|gvisor\\.dev|gopkg\\.in|gitlab\\.com|gitlab\\.torproject\\.org|filippo\\.io|go\\.[a-z0-9-]+)(?:/[\\w.-]+)+\\.(?:\\(\\*?[A-Za-z_][\\w]*\\)\\.)?[A-Za-z0-9_.\\u00b7\\[\\]*-]+$");
    private static final Pattern GO_CALL_STD = Pattern.compile("^  [a-z][a-z0-9_-]*(?:/[a-z0-9_.-]+)*\\.(?:\\(\\*?[A-Za-z_][\\w]*\\)\\.)?[A-Za-z_][\\w.\\u00b7\\[\\]*]*$");
    private static final Pattern EXCEPTION_LINE = Pattern.compile("^(caused by )?((?:android|androidx|java|javax|dalvik|libcore|com\\.android|org\\.proxyworkbench|org\\.json|org\\.xml|kotlin|kotlinx)(?:\\.[a-z][a-z0-9_]*)*\\.[A-Z][A-Za-z0-9_$]*)(?:: (.*))?$");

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
        String clean = line == null ? "" : line.replace('\r', ' ').replace('\n', ' ');
        if (clean.trim().isEmpty()) return "";
        if (clean.length() <= 160 && (
                THREAD_LINE.matcher(clean).matches()
                || JAVA_FRAME.matcher(clean).matches()
                || NATIVE_FRAME.matcher(clean).matches()
                || GO_PLACE.matcher(clean).matches()
                || GO_CALL_MOD.matcher(clean).matches()
                || (GO_CALL_STD.matcher(clean).matches() && !DOMAIN.matcher(clean).find()))) {
            return clean;
        }
        String trimmed = clean.trim();
        Matcher exc = EXCEPTION_LINE.matcher(trimmed);
        if (exc.matches()) {
            String head = (exc.group(1) == null ? "" : exc.group(1)) + exc.group(2);
            String msg = exc.group(3);
            if (msg == null || msg.trim().isEmpty()) return head;
            String safe = Trace.message(stripSensitive(msg));
            return safe.isEmpty() ? head : head + ": " + safe;
        }
        String text = stripSensitive(clean);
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

    /** Short subject line matching the Desktop format. */
    public static String mailSubject(String appVersion) {
        String version = sanitize(appVersion, VERSION, "");
        return version.isEmpty() ? "Workbench VPN, Android" : "Workbench VPN " + version + ", Android";
    }

    static String encodeMailto(String text) {
        String normalized = (text == null ? "" : text).replace("\r\n", "\n").replace('\r', '\n').replace("\n", "\r\n");
        try {
            return URLEncoder.encode(normalized, "UTF-8").replace("+", "%20");
        } catch (UnsupportedEncodingException impossible) {
            throw new AssertionError(impossible);
        }
    }

    private static String fitMailtoChars(String text, int budget) {
        if (budget <= 0 || text == null || text.isEmpty()) return "";
        StringBuilder out = new StringBuilder();
        int used = 0;
        for (int i = 0; i < text.length(); ) {
            int cp = text.codePointAt(i);
            String piece = new String(Character.toChars(cp));
            int encodedLen = encodeMailto(piece).length();
            if (used + encodedLen > budget) break;
            out.append(piece);
            used += encodedLen;
            i += Character.charCount(cp);
        }
        return out.toString();
    }

    /** Build a bounded mailto: link (UTF-8, %0D%0A line breaks, at most MAX_MAILTO characters). */
    public static String mailto(String address, String subject, String userNote, String report) {
        String prefix = "mailto:" + address + "?subject=" + encodeMailto(subject) + "&body=";
        int budget = MAX_MAILTO - prefix.length();
        String note = userNote == null ? "" : userNote.trim();
        String tech = report == null ? "" : report.trim();
        String full = combine(note, tech);
        String encodedFull = encodeMailto(full);
        if (encodedFull.length() <= budget) return prefix + encodedFull;

        String notePrefix = note.isEmpty() ? "" : note + "\n\n";
        String lineMarker = "\n... " + SHORTENED;
        String body;
        if (encodeMailto(notePrefix + SHORTENED).length() <= budget) {
            int markerBudget = budget - encodeMailto(notePrefix + lineMarker).length();
            if (!tech.isEmpty() && markerBudget > 0) {
                StringBuilder kept = new StringBuilder();
                for (String line : tech.replace("\r\n", "\n").replace('\r', '\n').split("\n")) {
                    String next = kept.length() == 0 ? line : kept + "\n" + line;
                    if (encodeMailto(next).length() > markerBudget) break;
                    kept.setLength(0);
                    kept.append(next);
                }
                String chosen = kept.length() > 0 ? kept.toString() : fitMailtoChars(tech, markerBudget);
                body = chosen.isEmpty() ? notePrefix + SHORTENED : notePrefix + chosen + lineMarker;
            } else {
                body = notePrefix + SHORTENED;
            }
        } else {
            String tail = "\n\n" + SHORTENED;
            String keptNote = fitMailtoChars(note, Math.max(0, budget - encodeMailto(tail).length()));
            body = keptNote.isEmpty() ? SHORTENED : keptNote + tail;
        }
        return prefix + encodeMailto(body);
    }
}
