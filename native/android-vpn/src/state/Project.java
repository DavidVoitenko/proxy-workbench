// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.UnsupportedEncodingException;
import java.net.URLEncoder;
import java.util.Arrays;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.update.Updates;

/**
 * The project on GitHub: its pages, and the text about an error that a person may take there. Nothing here opens or sends
 * anything. Whoever wants to take part reads the page in the browser, signs in and presses the button there.
 */
public final class Project {
    public static final String CONTACTS_FILE = "contacts.json";
    public static final String PAGE = Updates.PROJECT, VERSIONS = PAGE + "/releases/latest",
        DISCUSSIONS = PAGE + "/discussions",
        IDEAS = PAGE + "/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop";
    public static final String TELEGRAM = "https://t.me/david1799", TELEGRAM_HANDLE = "@david1799";
    /** The forms of .github/ISSUE_TEMPLATE. An unknown name leads to the page on which a person chooses one. */
    private static final String FORM = PAGE + "/issues/new?template=";
    public static final String WORKS = FORM + "where-it-works.yml", WORDS = FORM + "translation.yml", LIST = FORM + "list.yml";
    /** Without a protocol, for somebody who types it from the screen. */
    public static final String ADDRESS = PAGE.substring("https://".length());
    /** GitHub refuses a longer address, and asks for the account with the whole of it inside of another one. */
    static final int MAX_LINK = 5000;
    /** PackageInstaller.PACKAGE_SOURCE_LOCAL_FILE of Android 13. Zero: Android does not say. */
    static final int LOCAL_FILE = 3;
    private static final Pattern KIND = Pattern.compile("(?m)^(?:[\\w.$]*\\.)?([\\w$]+)(?=:|$)"), PLACE = Pattern.compile("(?m)^  (\\S{1,80})$"),
        VERSION = Pattern.compile("Workbench VPN ([0-9.]{1,12})\n"),
        MAIL_PATTERN = Pattern.compile("[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\\.[A-Za-z]{2,}");

    private Project() { }

    /** Ready to send in any app. It says what this is, and leads to the project itself. */
    public static String message() { return Lang.t("project_message", PAGE); }

    /** Public contacts shared with Desktop and the website via assets/contacts.json. */
    public static final class Contacts {
        public final String mail;
        public final String telegram;
        public final String telegramHandle;
        public final String githubDiscussions;

        Contacts(String mail, String telegram, String telegramHandle, String githubDiscussions) {
            this.mail = mail;
            this.telegram = telegram;
            this.telegramHandle = telegramHandle;
            this.githubDiscussions = githubDiscussions;
        }
    }

    /** Parse contacts.json safely, falling back to the built-in constants if anything is missing or invalid. */
    public static Contacts parseContacts(String json) {
        if (json == null || json.trim().isEmpty()) return new Contacts("", TELEGRAM, TELEGRAM_HANDLE, DISCUSSIONS);
        try {
            Map<String, Object> map = Json.read(json);
            String mail = validMail(map.get("mail"));
            String tg = validContact(map.get("telegram"), "https://t.me/", TELEGRAM);
            String handle = validContact(map.get("telegram_handle"), "@", TELEGRAM_HANDLE);
            String gh = validContact(map.get("github_discussions"), "https://github.com/", DISCUSSIONS);
            return new Contacts(mail, tg, handle, gh);
        } catch (RuntimeException bad) {
            return new Contacts("", TELEGRAM, TELEGRAM_HANDLE, DISCUSSIONS);
        }
    }

    private static String validMail(Object value) {
        if (!(value instanceof String)) return "";
        String text = ((String) value).trim();
        return text.length() <= 254 && MAIL_PATTERN.matcher(text).matches() ? text : "";
    }

    private static String validContact(Object value, String prefix, String fallback) {
        if (!(value instanceof String)) return fallback;
        String text = ((String) value).trim();
        return text.startsWith(prefix) && text.length() > prefix.length() && !text.contains(" ") ? text : fallback;
    }

    /** How long a connection holds before it has helped, as on the computer. */
    static final long HELD_MS = 60_000;

    /**
     * The one invitation: after the third connection that has worked, as on the computer. `over`: the person has seen or answered
     * it, and then it never comes again. A star is public, so nobody is asked where the clock names a place in which that could
     * harm: the internet is heavily filtered there, or the law restricts VPN programs.
     */
    static boolean due(int worked, String clock, boolean over) { return !over && worked >= 3 && !EXPOSED.contains(clock); }

    /** The same names as in proxy_workbench/base/project_sign.py, and a test compares them. */
    private static final Set<String> EXPOSED = new HashSet<>(Arrays.asList((
        "Asia/Shanghai Asia/Urumqi Asia/Chongqing Asia/Harbin Asia/Kashgar PRC Asia/Tehran Iran Asia/Yangon Asia/Rangoon " +
        "Europe/Minsk Asia/Ashgabat Asia/Ashkhabad Asia/Pyongyang Asia/Baghdad Asia/Muscat Asia/Dubai Asia/Karachi " +
        "Europe/Moscow W-SU Europe/Kaliningrad Europe/Simferopol Europe/Kirov Europe/Volgograd Europe/Astrakhan Europe/Saratov " +
        "Europe/Ulyanovsk Europe/Samara Asia/Yekaterinburg Asia/Omsk Asia/Novosibirsk Asia/Barnaul Asia/Tomsk Asia/Novokuznetsk " +
        "Asia/Krasnoyarsk Asia/Irkutsk Asia/Chita Asia/Yakutsk Asia/Khandyga Asia/Vladivostok Asia/Ust-Nera Asia/Magadan " +
        "Asia/Sakhalin Asia/Srednekolymsk Asia/Kamchatka Asia/Anadyr Europe/Istanbul Asia/Istanbul Turkey Africa/Cairo Egypt " +
        "America/Havana Cuba America/Caracas Asia/Damascus Asia/Riyadh Asia/Bahrain Asia/Aden Asia/Baku Asia/Dushanbe " +
        "Asia/Tashkent Asia/Samarkand Asia/Ho_Chi_Minh Asia/Saigon Asia/Almaty Asia/Qyzylorda Asia/Qostanay Asia/Aqtobe " +
        "Asia/Aqtau Asia/Atyrau Asia/Oral Africa/Addis_Ababa Africa/Asmara Africa/Asmera Africa/Kampala Africa/Dar_es_Salaam ").split(" ")));

    /**
     * Whoever could read the first half of the sentence has been asked for a star, even if the rest and the buttons were below
     * the edge. With the warning about a stranger's server above it, an ordinary phone shows just that much.
     */
    static boolean asked(int visible, int height) { return height > 0 && visible * 2 >= height; }

    /**
     * Whether this copy came as a file from hand to hand and not from the project or a store. Only Android 13 and newer can tell
     * a file from a download. Before it, the installer of Android stands behind both, and a line too many harms nobody.
     */
    static boolean handed(String installer, int source) {
        return source == LOCAL_FILE || source == 0 && (installer == null || installer.contains("packageinstaller"));
    }

    /**
     * The form for an error with the text of Crash in it. What the person did before, only that person can write. The first
     * lines say most, so a text that is too long loses its end. The version is the one that has failed, and not a later one.
     */
    static String bug(String trace) {
        Matcher failed = VERSION.matcher(trace);
        String version = failed.lookingAt() ? failed.group(1) : "";
        String start = bugOf(version) + "&title=" + quote(title(version, trace)) + "&logs=";
        StringBuilder logs = new StringBuilder();
        int room = MAX_LINK - start.length() - quote("\n\u2026").length();
        for (String line : trace.trim().split("\n")) {
            String next = quote((logs.length() == 0 ? "" : "\n") + line);
            if (next.length() > room) return start + logs + quote("\n\u2026");
            room -= next.length();
            logs.append(next);
        }
        return start + logs;
    }

    /** The kind of the error and its place, so that two reports about the same one are seen at once. */
    private static String title(String version, String trace) {
        String body = trace.replaceFirst("\\A(?:Workbench VPN [^\n]*\n)?(?:Android [^\n]*\n)?(?:thread [^\n]*\n)?", "");
        Matcher kind = KIND.matcher(body), place = PLACE.matcher(body);
        return ("Workbench VPN " + version).trim() + ": " + (kind.lookingAt() ? kind.group(1) : body.split("\n")[0]) + (place.find() ? ", " + place.group(1) : "");
    }

    /** The empty form for a problem with this version. */
    public static String bugOf(String version) { return FORM + "bug_report.yml&system=Android&version=" + quote(version); }

    private static String quote(String text) {
        try { return URLEncoder.encode(text, "UTF-8").replace("+", "%20"); }
        catch (UnsupportedEncodingException impossible) { throw new AssertionError(impossible); }
    }
}
