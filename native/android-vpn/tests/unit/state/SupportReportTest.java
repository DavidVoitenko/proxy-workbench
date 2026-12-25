// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.EnumMap;
import java.util.Map;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.NetState;

/** Tests for SupportReport sanitization, plain sentences, and contacts parity with contacts.json. */
public final class SupportReportTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static void contacts() throws Exception {
        String raw = new String(Files.readAllBytes(Paths.get("../../frontend/contacts.json")), StandardCharsets.UTF_8);
        Project.Contacts parsed = Project.parseContacts(raw);
        expect(parsed.telegram.equals(Project.TELEGRAM), "telegram mismatch: " + parsed.telegram);
        expect(parsed.telegramHandle.equals(Project.TELEGRAM_HANDLE), "handle mismatch: " + parsed.telegramHandle);
        expect(parsed.githubDiscussions.equals(Project.DISCUSSIONS), "discussions mismatch: " + parsed.githubDiscussions);
        String expectedMail = String.valueOf(Json.read(raw).get("mail"));
        expect(parsed.mail.equals(expectedMail), "mail mismatch: " + parsed.mail + " vs " + expectedMail);

        Project.Contacts withMail = Project.parseContacts("{\"mail\":\"help@proxyworkbench.com\",\"telegram\":\"" + Project.TELEGRAM + "\"}");
        expect("help@proxyworkbench.com".equals(withMail.mail), "valid mail rejected: " + withMail.mail);
        Project.Contacts broken = Project.parseContacts("{\"mail\":\"bad?subject=x\",\"telegram\":\"http://evil.test\",\"github_discussions\":\"bad\"}");
        expect(broken.mail.isEmpty() && broken.telegram.equals(Project.TELEGRAM) && broken.githubDiscussions.equals(Project.DISCUSSIONS), "fallback failed");
    }

    private static void mailto() throws Exception {
        expect("Workbench VPN 4.1.1, Android".equals(SupportReport.mailSubject("4.1.1")), "subject");
        expect("Workbench VPN, Android".equals(SupportReport.mailSubject("")), "empty subject");

        String shortLink = SupportReport.mailto("help@proxyworkbench.com", "Workbench VPN 4.1.1, Android", "Привет\nмир \uD83D\uDE00", "Line 1\r\nLine 2\nLine 3");
        expect(shortLink.startsWith("mailto:help@proxyworkbench.com?subject=Workbench%20VPN%204.1.1%2C%20Android&body="), shortLink);
        expect(!shortLink.contains("+"), "plus sign in mailto");
        expect(shortLink.contains("%0D%0A"), "missing CRLF");
        String bodyEnc = shortLink.split("&body=", 2)[1];
        expect(!bodyEnc.matches(".*(?:(?<!%0D)%0A|%0D(?!%0A)).*"), "bare CR/LF in " + bodyEnc);
        expect("Привет\r\nмир \uD83D\uDE00\r\n\r\nLine 1\r\nLine 2\r\nLine 3".equals(URLDecoder.decode(bodyEnc, "UTF-8")), "roundtrip");

        StringBuilder longTech = new StringBuilder();
        for (int i = 0; i < 120; i++) longTech.append("Line ").append(i).append(": timeout in module\n");
        String trunc = SupportReport.mailto("help@proxyworkbench.com", "Workbench VPN 4.1.1, Android", "Сайт не открылся", longTech.toString());
        expect(trunc.length() <= SupportReport.MAX_MAILTO, "too long: " + trunc.length());
        String truncBody = URLDecoder.decode(trunc.split("&body=", 2)[1], "UTF-8");
        expect(truncBody.startsWith("Сайт не открылся\r\n\r\nLine 0:"), truncBody);
        expect(truncBody.contains(SupportReport.SHORTENED), "missing shortened marker");

        StringBuilder hugeNote = new StringBuilder();
        for (int i = 0; i < 200; i++) hugeNote.append("Привет日本語\uD83D\uDE00 ");
        String huge = SupportReport.mailto("help@proxyworkbench.com", "Workbench VPN 4.1.1, Android", hugeNote.toString(), "Report");
        expect(huge.length() <= SupportReport.MAX_MAILTO, "huge too long: " + huge.length());
        String hugeBody = URLDecoder.decode(huge.split("&body=", 2)[1], "UTF-8");
        expect(hugeBody.contains(SupportReport.SHORTENED), "huge missing marker");
        for (int i = 0; i < hugeBody.length(); i++) {
            char c = hugeBody.charAt(i);
            if (Character.isHighSurrogate(c)) {
                expect(i + 1 < hugeBody.length() && Character.isLowSurrogate(hugeBody.charAt(i + 1)), "broken high surrogate");
                i++;
            } else {
                expect(!Character.isLowSurrogate(c), "orphan low surrogate");
            }
        }
    }

    private static void mailTexts() throws Exception {
        for (String language : Texts.LANGUAGES) {
            Map<String, String> texts = Texts.load(language);
            String btn = texts.get("write_mail");
            String msg = texts.get("write_no_mail_app");
            expect(btn != null && !btn.trim().isEmpty(), "missing write_mail in " + language);
            expect(msg != null && msg.contains("%1$s"), "missing write_no_mail_app placeholder in " + language);
        }
    }

    private static void sanitizing() {
        SupportReport.Input in = new SupportReport.Input();
        in.appVersion = "https://secret.example.org/4.1.1";
        in.androidRelease = "14;203.0.113.7";
        in.sdkInt = 34;
        in.pressed = "connect";
        in.reason = Trouble.Reason.BLOCKED;
        in.netKind = NetState.Kind.APPROVED_ONLY;
        in.link = "secret-wifi-name";
        Map<AutoWay.Way, AutoWay.Mark> ways = new EnumMap<>(AutoWay.Way.class);
        ways.put(AutoWay.Way.OWN, AutoWay.Mark.FAILED);
        ways.put(AutoWay.Way.PUBLIC, AutoWay.Mark.TRYING);
        ways.put(AutoWay.Way.TOR, AutoWay.Mark.WAITING);
        in.ways = ways;
        in.crashText = "Workbench VPN 4.1.1\njava.lang.IllegalStateException: failed https://secret.example.org 203.0.113.9 2001:db8::1 vless://abc@node.example.org:443 sk-secretkey1234567890 alice@example.org";
        String report = SupportReport.build(in);
        expect(report.contains("Workbench VPN unknown"), report);
        expect(report.contains("Android unknown (API 34)"), report);
        expect(report.contains("Pressed: Connect"), report);
        expect(report.contains("Network: approved_only (other)"), report);
        expect(report.contains("Tried: own (failed), public (trying)"), report);
        expect(!report.contains("tor (waiting)"), report);
        for (String forbidden : new String[]{"203.0.113.7", "203.0.113.9", "2001:db8::1", "secret.example.org", "node.example.org", "vless://", "sk-secretkey", "alice@example.org", "secret-wifi-name"})
            expect(!report.contains(forbidden), "Leaked " + forbidden + " in " + report);
        expect(SupportReport.combine("  Cannot open site  ", report).startsWith("Cannot open site\n\nWorkbench VPN"), "combine");
        expect(SupportReport.combine("   ", report).equals(report), "empty note combine");
    }

    private static void sentences() throws Exception {
        for (String language : new String[]{"en", "ru"}) {
            Texts.use(language);
            for (Trouble.Reason reason : Trouble.Reason.values()) {
                String text = SupportReport.explainReason(reason);
                expect(text != null && !text.trim().isEmpty(), "Empty sentence for " + reason + " in " + language);
                expect(!text.contains("\u2014"), "Em dash in sentence for " + reason + " in " + language);
            }
            for (String code : new String[]{"nothing_recognized", "unsupported_field", "unsupported_format", "socks4_unsupported",
                    "telegram_proxy", "ipv6_brackets", "too_large", "subscription_unreachable", "wrong_password", "bundle_damaged",
                    "unsupported_version", "invalid_task", "no_network", "vpn_is_on", "too_large_for_qr", "nothing_to_share",
                    "nothing_to_report", "unverified", "update_gone", "mirrors_failed", "invalid_site", "not_saved", "no_code",
                    "no_bridges", "warp_unreachable", "no_internet", "unknown_code"}) {
                String text = SupportReport.explainCode(code);
                expect(text != null && !text.trim().isEmpty(), "Empty sentence for " + code + " in " + language);
                expect(!text.contains("\u2014"), "Em dash in sentence for " + code + " in " + language);
            }
            SupportReport.Input in = new SupportReport.Input();
            in.appVersion = "4.1.1";
            in.androidRelease = "14";
            in.reason = Trouble.Reason.BLOCKED;
            String report = SupportReport.build(in);
            String expected = SupportReport.cleanSentence(Trouble.Reason.BLOCKED.text());
            expect(report.contains("Code: blocked (" + expected + ")"), "Sentence mangled in " + language + ": " + report);
            if ("ru".equals(language)) {
                expect(!expected.contains("\u2026") && expected.matches(".*[А-Яа-яЁё].*"), "Russian text destroyed: " + expected);
            }
        }
        Lang.use(name -> null);
    }

    private static Throwable stack(Throwable error, String... frames) {
        StackTraceElement[] trace = new StackTraceElement[frames.length];
        for (int i = 0; i < frames.length; i++) {
            String f = frames[i];
            int dot = f.lastIndexOf('.');
            trace[i] = new StackTraceElement(f.substring(0, dot), f.substring(dot + 1), "X.java", i == 0 ? 120 : 20 + i);
        }
        error.setStackTrace(trace);
        return error;
    }

    private static void crashFrames() {
        // Real Trace.of output with java.io, java.net and android.app classes and >10 frames.
        Throwable root = stack(new java.net.SocketTimeoutException("timed out 203.0.113.9"),
            "java.io.FileInputStream.open", "android.view.View.layout",
            "org.proxyworkbench.vpn.screens.HomeScreen.build",
            "org.proxyworkbench.vpn.screens.HomeScreen.step1",
            "org.proxyworkbench.vpn.screens.HomeScreen.step2",
            "org.proxyworkbench.vpn.screens.HomeScreen.step3",
            "org.proxyworkbench.vpn.screens.HomeScreen.step4",
            "org.proxyworkbench.vpn.screens.HomeScreen.step5",
            "org.proxyworkbench.vpn.screens.HomeScreen.step6",
            "org.proxyworkbench.vpn.screens.HomeScreen.step7",
            "org.proxyworkbench.vpn.screens.HomeScreen.step8",
            "org.proxyworkbench.vpn.screens.HomeScreen.step9");
        Throwable top = stack(new java.io.IOException("read failed https://secret.example.org 203.0.113.9", root),
            "org.proxyworkbench.vpn.screens.HomeScreen.build", "android.view.View.layout");
        String javaTrace = "Workbench VPN 4.2.0\nAndroid 14 (34), Google Pixel\n" + Trace.of(top, "main");
        SupportReport.Input in = new SupportReport.Input();
        in.appVersion = "4.2.0";
        in.androidRelease = "14";
        in.crashText = javaTrace;
        String report = SupportReport.build(in);
        expect(report.contains("thread main"), report);
        expect(report.contains("java.io.IOException:"), report);
        expect(report.contains("caused by java.net.SocketTimeoutException:"), report);
        expect(report.contains("  screens.HomeScreen.build:120"), report);
        expect(report.contains("  android.view.View.layout:21"), report);
        expect(report.contains("  java.io.FileInputStream.open:120"), report);
        expect(report.contains("  screens.HomeScreen.step9:31"), "line past old limit 10 lost: " + report);
        expect(!report.contains("secret.example.org") && !report.contains("203.0.113.9"), "secret leaked: " + report);

        // android.app.* exception class name preserved too.
        in.crashText = "caused by android.app.BackgroundServiceStartNotAllowedException: denied";
        report = SupportReport.build(in);
        expect(report.contains("caused by android.app.BackgroundServiceStartNotAllowedException: denied"), report);

        // Fake domain line is still scrubbed.
        in.crashText = "  secret.example.org";
        report = SupportReport.build(in);
        expect(!report.contains("secret.example.org") && report.contains("Crash:\n[site]"), report);

        // Real Trace.core output.
        String goRaw = "panic: runtime error: boom\n\ngoroutine 1 [running]:\n"
            + "workbench.local/personal-vpn.(*session).run(0xc000012, \"secret.example.org\")\n"
            + "\t/build/engine/session.go:149 +0x1c4\n"
            + "main.run()\n"
            + "\t/build/engine/main.go:33 +0x20\n";
        in.crashText = "Workbench VPN 4.2.0\nAndroid 14 (34), Google Pixel\n" + Trace.core(2, goRaw);
        report = SupportReport.build(in);
        expect(report.contains("  workbench.local/personal-vpn.(*session).run"), report);
        expect(report.contains("    session.go:149"), report);
        expect(report.contains("  main.run"), report);
        expect(report.contains("    main.go:33"), report);
        expect(!report.contains("secret.example.org"), "go secret leaked: " + report);

        // Real Trace.ended native crash output.
        in.crashText = Trace.ended(false, 11, "\u0001libhwui.so\u0002android::uirenderer::RenderNode::draw\u0003");
        report = SupportReport.build(in);
        expect(report.contains("  libhwui.so"), report);
        expect(report.contains("  android::uirenderer::RenderNode::draw"), report);
    }

    public static void main(String[] args) throws Exception {
        contacts();
        mailto();
        mailTexts();
        sanitizing();
        crashFrames();
        sentences();
        System.out.println("SupportReport OK");
    }
}
