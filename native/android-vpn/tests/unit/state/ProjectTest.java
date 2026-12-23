// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.net.URI;
import java.net.URLDecoder;
import java.util.Map;
import java.util.LinkedHashMap;
import org.proxyworkbench.vpn.update.Updates;

/** One invitation in a lifetime, and links that open in a browser with nothing in them that the person has not seen. */
public final class ProjectTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static Map<String, String> query(String link) throws Exception {
        Map<String, String> result = new LinkedHashMap<>();
        for (String part : URI.create(link).getRawQuery().split("&")) result.put(part.split("=", 2)[0], URLDecoder.decode(part.split("=", 2)[1], "UTF-8"));
        return result;
    }

    private static void invitation() {
        expect(Project.due(3, "Europe/Berlin", false) && Project.due(9, "GMT", false), "The third connection");
        expect(!Project.due(2, "Europe/Berlin", false), "Too few connections");
        expect(!Project.due(3, "Europe/Berlin", true) && !Project.due(1000, "GMT", true), "An answer is for good");
        for (String clock : new String[]{"Asia/Tehran", "Asia/Shanghai", "Europe/Minsk", "Asia/Dubai", "Africa/Dar_es_Salaam"})
            expect(!Project.due(3, clock, false), "A public star could harm somebody in " + clock);
        expect(Project.asked(66, 66) && Project.asked(40, 66), "The request was on the screen, so it never comes again");
        expect(!Project.asked(20, 66) && !Project.asked(0, 66) && !Project.asked(0, 0), "Cut off, below the edge, not laid out yet");
    }

    private static void origin() {
        expect(Project.handed("com.google.android.packageinstaller", Project.LOCAL_FILE) && Project.handed("com.example.files", Project.LOCAL_FILE), "A file");
        expect(Project.handed("com.google.android.packageinstaller", 0) && Project.handed(null, 0), "Android 12 and older do not say");
        expect(!Project.handed("com.google.android.packageinstaller", 4), "A download");
        expect(!Project.handed("com.android.vending", 2) && !Project.handed("org.fdroid.fdroid", 0), "A store");
        expect(!Project.handed(Updates.PACKAGE, 0) && !Project.handed(Updates.PACKAGE, 1), "Its own update, which comes from GitHub");
    }

    private static void links() throws Exception {
        for (String link : new String[]{Project.PAGE, Project.VERSIONS, Project.IDEAS, Project.WORKS, Project.WORDS, Project.LIST, Project.bugOf("4.0.0")}) {
            expect(link.equals(Project.PAGE) || link.startsWith(Project.PAGE + "/"), link);
            expect(URI.create(link).getHost().equals("github.com"), link);
        }
        expect(Project.PAGE.equals("https://" + Project.ADDRESS) && Project.ADDRESS.startsWith("github.com/"), Project.ADDRESS);
        for (String language : new String[]{"en", "ru"}) {
            Texts.use(language);
            expect(Project.message().endsWith(Project.PAGE), "The address stands last, so that no app swallows a full stop with it");
        }
        Lang.use(name -> null);
    }

    private static void bug() throws Exception {
        String trace = "Workbench VPN 4.0.0\nAndroid 14 (34), Maker Phone & Co\nthread main\njava.lang.NullPointerException: null reference\n"
            + "  android.view.View.measure:10\n  MoreScreen.build:20\ncaused by java.lang.IllegalStateException\n  HomeScreen.press:3\n";
        Map<String, String> form = query(Project.bug(trace));
        expect(form.get("logs").equals(trace.trim()), "The same letters as on the screen");
        expect(form.get("title").equals("Workbench VPN 4.0.0: NullPointerException, android.view.View.measure:10"), form.get("title"));
        expect(query(Project.bugOf("4.0.0")).get("version").equals("4.0.0"), "The empty form");
        expect(form.get("version").equals("4.0.0") && form.get("template").equals("bug_report.yml"), "The form");
        expect(query(Project.bug("Workbench VPN 4.0.0\nAndroid 14\nthe app did not answer\n  a.b:1\n")).get("title").equals("Workbench VPN 4.0.0: the app did not answer, a.b:1"), "No answer");
        expect(query(Project.bug("Workbench VPN 4.0.0\nAndroid 14\ncore, exit 2\npanic: x\n")).get("title").equals("Workbench VPN 4.0.0: core, exit 2"), "The core");
        expect(query(Project.bug("x")).get("logs").equals("x") && query(Project.bug("x")).get("title").equals("Workbench VPN: x"), "Almost nothing");
        StringBuilder all = new StringBuilder(trace);
        for (int i = 0; i < 400; i++) all.append("  org.example.Some.method").append(i).append(':').append(i).append('\n');
        String link = Project.bug(all.toString());
        String logs = query(link).get("logs");
        expect(link.length() <= Project.MAX_LINK && link.length() > Project.MAX_LINK - 100, "Length " + link.length());
        expect(logs.endsWith("\n\u2026") && all.toString().startsWith(logs.substring(0, logs.length() - 1)), "Whole lines, and a sign of the rest");
        expect(!link.contains(" ") && !link.contains("+"), "Every browser reads it");
    }

    public static void main(String[] args) throws Exception {
        invitation();
        origin();
        links();
        bug();
        System.out.println("Project OK");
    }
}
