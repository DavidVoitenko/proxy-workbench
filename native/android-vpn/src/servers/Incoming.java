// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.util.Locale;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.check.EntryTask;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.qr.QrSeries;

/** What a scanned code, an opened link or a pasted text is. The screen then calls the class in the comment. */
public enum Incoming {
    TASK,           // EntryTask: a task of the desktop wizard
    SERIES,         // QrSeries: one of several codes
    ADDRESS,        // FamilyAddress: a shared server has moved
    FINDS,          // FamilyFinds: a code of another device of the same family
    SUBSCRIPTION,   // OpenNodes.subscription, then a download
    KEYS,           // OpenNodes.parse, then the review
    ANSWER,         // an answer for the computer that somebody showed to a phone by mistake
    PAGE,           // some other web address: never opened by this app
    UNKNOWN;

    private static final Pattern KEY = Pattern.compile("(?i)(?<![a-z0-9])(?:vless|vmess|trojan|ss|hysteria2|hy2|tuic|anytls|wireguard|tt)://[^\\s<>\"]+"),
        TASK_LINK = Pattern.compile("(?:" + EntryTask.TASK + "|" + EntryTask.RESULT + ")[A-Za-z0-9_-]+"), PAGE_LINK = Pattern.compile("https?://[^\\s<>\"]+");

    /** The links inside a message with other words around them, or an empty text. */
    public static String inside(String message) {
        Matcher task = TASK_LINK.matcher(message);
        if (task.find()) return task.group();
        String finds = FamilyFinds.find(message);
        if (finds != null) return finds;
        StringBuilder links = new StringBuilder();
        for (Matcher key = KEY.matcher(message); key.find();) links.append(end(key.group())).append('\n');
        if (links.length() > 0) return links.toString().trim();
        Matcher page = PAGE_LINK.matcher(message);
        String first = page.find() ? end(page.group()) : "";
        return page.find() ? "" : first; // of two addresses the person has to choose
    }

    private static final Pattern SHARED_LINK = Pattern.compile("(?i)(?<![a-z0-9=/?&])https?://[^\\s<>\"]+");

    /**
     * The site of a text that another app shares, or null. A browser sends the title and the address of a page, some apps only
     * the address without "https". Several links to one site are one site, and between two sites the person has to choose. An
     * address inside the link of another app, such as clash://install-config?url=https://..., is no site.
     */
    public static String site(String message) {
        String line = message.trim(), found = null;
        if (line.length() > 8192) return null;
        Matcher page = SHARED_LINK.matcher(line);
        while (page.find()) {
            String host = SiteCheck.site(end(page.group()));
            if (host == null || found != null && !found.equals(host)) return null;
            found = host;
        }
        if (found != null || !line.matches("(?U)[\\p{L}\\p{N}-]+(?:\\.[\\p{L}\\p{N}-]+)+/?")) return found;
        return SiteCheck.site(line);
    }

    /** Without the punctuation of the sentence. */
    private static String end(String link) {
        String clean = OpenLinks.trimEnd(link, "),.;!?'\"»”›");
        while (clean.endsWith("]") && !clean.contains("[")) clean = clean.substring(0, clean.length() - 1);
        return clean;
    }

    public static Incoming of(String text) {
        String line = text.trim(), low = line.toLowerCase(Locale.ROOT);
        if (EntryTask.recognized(line)) return TASK;
        if (line.startsWith(EntryTask.RESULT)) return ANSWER;
        if (QrSeries.recognized(line)) return SERIES;
        if (FamilyAddress.find(line) != null) return ADDRESS;
        if (FamilyFinds.recognized(line)) return FINDS;
        if (line.isEmpty() || line.length() > OpenNodes.MAX_BYTES) return UNKNOWN;
        try {
            OpenNodes.parse(line);
            return KEYS;
        } catch (OpenNodes.Failure other) {
            // An address of a list looks like any other web address, so the person decides.
            if (OpenNodes.subscription(line) != null) return SUBSCRIPTION;
            return low.startsWith("http://") || low.startsWith("https://") ? PAGE : UNKNOWN;
        }
    }
}
