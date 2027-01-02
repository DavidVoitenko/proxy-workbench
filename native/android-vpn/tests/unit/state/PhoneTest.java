// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.ByteArrayInputStream;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetAddress;
import java.net.Socket;
import java.nio.channels.FileChannel;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.check.EntryTask;
import org.proxyworkbench.vpn.check.FieldReport;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.qr.QrSeries;
import org.proxyworkbench.vpn.search.PublicLists;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.Incoming;
import org.proxyworkbench.vpn.servers.LocalPage;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.update.Updates;

/**
 * Files, codes, tasks and reports that the phone shares with the desktop. tests/desktop/phone.json holds
 * what the Python modules made and answered. Only 127.0.0.1 is used.
 */
public final class PhoneTest {
    private static Map<String, Object> desktop;
    private static Path work;

    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private interface Attempt { void run() throws Exception; }

    private static void refuse(String code, Attempt attempt) throws Exception {
        try { attempt.run(); }
        catch (OpenNodes.Failure refused) {
            same(refused.code, code);
            return;
        }
        throw new AssertionError("Accepted instead of " + code);
    }

    private static List<Map<String, Object>> rows(String name) {
        List<Map<String, Object>> result = new ArrayList<>();
        for (Object row : Json.list(desktop, name)) result.add(Json.object(row));
        return result;
    }

    private static byte[] data(Map<String, Object> row) { return Base64.getDecoder().decode(Json.string(row, "data")); }

    // ---- A .pwopen file ----

    private static Map<String, Object> open(byte[] data, String password, long now) throws Exception {
        Path file = work.resolve("bundle.pwopen");
        Files.write(file, data);
        Map<String, Object> result = new java.util.LinkedHashMap<>();
        try (FileChannel channel = FileChannel.open(file)) {
            Handoff bundle = new Handoff(channel);
            String keys = null;
            char[] typed = password.toCharArray();
            if (bundle.sealed || !password.isEmpty()) {
                keys = bundle.unlock(typed, now);
                expect(new String(typed).replace("\0", "").isEmpty()); // nothing of the password stays in memory
            }
            List<Object> files = new ArrayList<>(), found = new ArrayList<>();
            for (Handoff.Item item : bundle.files) {
                ByteArrayOutputStream copy = new ByteArrayOutputStream();
                bundle.copy(item, copy);
                expect(copy.size() == item.size && item.apk() == item.name.endsWith(".apk"));
                files.add(Arrays.asList(item.name, item.size, item.sha256));
            }
            if (keys != null) for (OpenNodes.Node node : OpenNodes.parse(keys).nodes) found.add(node.key);
            result.put("code", "");
            result.put("files", files);
            result.put("expired", bundle.expired(now));
            result.put("keys", found);
            result.put("sealed", bundle.sealed);
            result.put("expires", bundle.expires);
        } catch (OpenNodes.Failure failure) {
            result.clear();
            result.put("code", failure.code);
        }
        return result;
    }

    private static void bundles() throws Exception {
        for (Map<String, Object> row : rows("bundles")) {
            Map<String, Object> found = open(data(row), Json.string(row, "password"), Json.number(row, "now"));
            for (Map.Entry<String, Object> field : found.entrySet())
                if (!String.valueOf(field.getValue()).equals(String.valueOf(row.get(field.getKey()))))
                    throw new AssertionError(row.get("name") + ": " + field.getKey() + "\n" + field.getValue() + "\n" + row.get(field.getKey()));
        }
        // One changed byte anywhere never gives a file or a key: it is refused or the password does not fit.
        Map<String, Object> plain = rows("bundles").get(4);
        byte[] whole = data(plain);
        for (int at = 0; at < whole.length; at++) {
            byte[] broken = whole.clone();
            broken[at] ^= 4;
            Map<String, Object> found = open(broken, "", 0);
            // The date of an entry and the version of the tool that made it have no meaning.
            if (found.get("code").equals("")) expect(found.get("files").equals(open(whole, "", 0).get("files")));
        }
        refuse("bundle_altered", () -> {
            // The manifest has another sum than the file, and the archive is otherwise right.
            String text = new String(whole, StandardCharsets.ISO_8859_1);
            int digest = text.indexOf("\"sha256\":\"") + 10;
            byte[] changed = whole.clone();
            changed[digest] = (byte) (changed[digest] == '0' ? '1' : '0');
            int start = text.indexOf('{'), size = text.indexOf("PK\u0003\u0004", start) - start;
            java.util.zip.CRC32 sum = new java.util.zip.CRC32();
            sum.update(changed, start, size);
            for (int place : new int[]{14, text.indexOf("PK\u0001\u0002") + 16})
                for (int i = 0; i < 4; i++) changed[place + i] = (byte) (sum.getValue() >> 8 * i);
            Files.write(work.resolve("bundle.pwopen"), changed);
            try (FileChannel channel = FileChannel.open(work.resolve("bundle.pwopen"))) {
                Handoff bundle = new Handoff(channel);
                bundle.copy(bundle.files.get(0), new ByteArrayOutputStream());
            }
        });
        // What this phone protects, the same classes and the desktop open.
        String text = "{\"pwbpool\":2,\"nodes\":[{\"name\":\"a\",\"type\":\"trojan\",\"server\":\"a.example\",\"port\":1,\"password\":\"x\"}]}";
        String password = Handoff.newPassword(new SecureRandom());
        expect(password.matches("(?:[0-9A-HJKMNP-TV-Z]{5}-){3}[0-9A-HJKMNP-TV-Z]{5}"));
        byte[] sealed = PoolFile.seal(text, password.toCharArray(), new SecureRandom());
        same(new PoolFile(new ByteArrayInputStream(sealed), true).unlockOpen(password.toCharArray()), text);
        expect(!new String(sealed, StandardCharsets.ISO_8859_1).contains("a.example"));
        if (System.getenv("PWB_SEALED") != null) { // tests/android/test_android_desktop_parity.py opens this one
            Files.write(Paths.get(System.getenv("PWB_SEALED")), sealed);
            Files.write(Paths.get(System.getenv("PWB_SEALED") + ".password"), password.getBytes(StandardCharsets.US_ASCII));
        }
        same(Handoff.spellings("short".toCharArray()).size(), 1);
        System.out.println("Bundles OK");
    }

    // ---- A series of codes ----

    /** Many apps hand a document over as a pipe, which has no size and no position. */
    private static void streams() throws Exception {
        InputStream stalled = new ByteArrayInputStream(new byte[0]) {
            private boolean first = true;
            @Override public int read(byte[] b, int off, int len) {
                if (!first) return -1;
                first = false;
                return 0;
            }
        };
        refuse("bundle_damaged", () -> Handoff.receive(stalled, new ByteArrayOutputStream(), 100));
        byte[] sent = new byte[200_000];
        new java.util.Random(3).nextBytes(sent);
        for (int limit : new int[]{sent.length, sent.length - 1}) {
            java.io.PipedOutputStream far = new java.io.PipedOutputStream();
            java.io.PipedInputStream near = new java.io.PipedInputStream(far);
            Thread writer = new Thread(() -> {
                try { for (int at = 0; at < sent.length; at += 5_000) far.write(sent, at, 5_000); far.close(); }
                catch (IOException refused) { /* The reader has seen enough. */ }
            });
            writer.start();
            ByteArrayOutputStream got = new ByteArrayOutputStream();
            if (limit == sent.length) {
                Handoff.receive(near, got, limit);
                expect(Arrays.equals(got.toByteArray(), sent));
            } else {
                refuse("bundle_too_large", () -> Handoff.receive(near, got, limit));
            }
            near.close();
            writer.join();
        }
    }

    private static void series() throws Exception {
        for (Map<String, Object> row : rows("series")) {
            byte[] wanted = data(row);
            List<String> codes = new ArrayList<>(Json.strings(row, "codes"));
            Collections.reverse(codes);
            QrSeries series = new QrSeries();
            refuse("chunks_missing", series::join);
            same(series.add("https://example.org/"), "NOT_A_PART");
            for (String code : codes) {
                same(series.add(code.substring(0, code.length() - 1) + (code.endsWith("A") ? "B" : "A")), "DAMAGED");
                expect(!series.complete());
                same(series.add(" " + code + "\n"), "NEW");
                same(series.add(code), "AGAIN");
                expect(series.have() + series.missing().size() == series.total());
            }
            expect(series.complete() && Arrays.equals(series.join(), wanted));
            // The desktop packs a little differently, so the phone reads its own codes as well.
            QrSeries own = new QrSeries();
            for (String code : QrSeries.split(wanted)) {
                expect(code.length() < 400);
                own.add(code);
            }
            expect(Arrays.equals(own.join(), wanted));
        }
        // Every checksum is right, but the parts are not what the first code has announced.
        QrSeries forged = new QrSeries();
        for (String code : QrSeries.split("a series of somebody else".getBytes(StandardCharsets.US_ASCII))) {
            String[] parts = code.split("/");
            String head = "PWQ1/0123456789abcdef/" + parts[2] + "/" + parts[3] + "/";
            java.util.zip.CRC32 sum = new java.util.zip.CRC32();
            sum.update((head + parts[5]).getBytes(StandardCharsets.US_ASCII));
            same(forged.add(head + String.format("%08x", sum.getValue()) + "/" + parts[5]), "NEW");
        }
        refuse("chunk_damaged", forged::join);
        QrSeries mixed = new QrSeries();
        mixed.add(Json.strings(rows("series").get(0), "codes").get(0));
        same(mixed.add(Json.strings(rows("series").get(2), "codes").get(1)), "OTHER_SERIES");
        same(mixed.add("PWQ2/x"), "NEWER_VERSION");
        refuse("too_large_for_qr", () -> QrSeries.split(new byte[QrSeries.MAX + 1]));
        System.out.println("Series OK");
    }

    // ---- The task of the wizard ----

    private static String link(String json) {
        return EntryTask.TASK + Base64.getUrlEncoder().withoutPadding().encodeToString(json.getBytes(StandardCharsets.UTF_8));
    }

    private static void tasks() throws Exception {
        for (Map<String, Object> row : rows("tasks")) {
            EntryTask task = new EntryTask(Json.string(row, "task"));
            Map<String, Object> wanted = Json.object(row.get("request")), request = task.request();
            same(request.get("Timeout"), wanted.get("timeout"));
            same(request.get("Sites"), wanted.get("sites"));
            same(request.get("Control"), wanted.get("control"));
            same(task.target() == null, wanted.get("target") == null);
            if (task.target() != null) same(task.names, Json.object(wanted.get("target")).get("names"));
            // The desktop reads the link of the phone. Its own one has the same text.
            same(task.answer(Json.object(row.get("answer")), "mobile"), row.get("result"));
            expect(!task.expired(1_999_999_999) && task.expired(2_000_000_001));
        }
        String good = new String(Base64.getUrlDecoder().decode(Json.string(rows("tasks").get(1), "task").substring(EntryTask.TASK.length())),
            StandardCharsets.UTF_8);
        expect(new EntryTask(good).target() != null); // the plain text works too
        String[][] bad = {{"ya.ru", "evil.example"}, {"github.com\",\"github.com", "192.168.1.1\",\"github.com"}, {"93.184.216.34", "192.168.1.1"},
            {"93.184.216.34", "evil.example"}, {"\"port\":443", "\"port\":0"}, {"\"timeout\":6", "\"timeout\":600"}, {"\"id\":\"", "\"id\":\"a b"},
            {"entry-task", "entry-result"}, {"\"names\":[", "\"names\":[7,"}};
        for (String[] change : bad) {
            expect(good.contains(change[0]));
            refuse("invalid_task", () -> new EntryTask(link(good.replace(change[0], change[1]))));
        }
        refuse("newer_task", () -> new EntryTask(link(good.replace("\"v\":1", "\"v\":2"))));
        for (String text : new String[]{"", "pwb-entry://task/", "pwb-entry://task/%%%", "[]", "{\"pwb\":\"entry-task\"}"})
            refuse("invalid_task", () -> new EntryTask(text));
        EntryTask task = new EntryTask(good);
        Map<String, Object> seen = Json.object(rows("tasks").get(1).get("answer"));
        Map<String, Object> odd = new java.util.LinkedHashMap<>(seen);
        odd.put("sites", Arrays.asList("passed", "passed", "passed", "hacked"));
        refuse("invalid_result", () -> task.answer(odd, "mobile"));
        odd.put("sites", Arrays.asList("passed"));
        refuse("invalid_result", () -> task.answer(odd, "mobile"));
        odd.put("sites", Arrays.asList(null, null, null, null)); // nothing tried is not a silence
        refuse("invalid_result", () -> task.answer(odd, "mobile"));
        for (Map.Entry<String, Object> row : Json.object(desktop.get("public")).entrySet())
            if (EntryTask.isPublic(row.getKey()) != (Boolean) row.getValue()) throw new AssertionError(row.getKey());
        System.out.println("Entry tasks OK");
    }

    // ---- Words that both sides use ----

    private static void words() throws Exception {
        Map<String, Object> words = Json.object(desktop.get("words"));
        same(SiteCheck.CODES, words.get("codes"));
        same(SiteCheck.ACTIONS, words.get("actions"));
        same(SiteCheck.CONFIDENCE, words.get("confidence"));
        same(EntryTask.OUTCOMES, words.get("outcomes"));
        same(FieldReport.COUNTRIES, words.get("countries"));
        same(new java.util.TreeMap<>(FieldReport.OPERATORS), new java.util.TreeMap<>(Json.object(words.get("operators"))));
        same(new java.util.TreeMap<>(FieldReport.REGIONS), new java.util.TreeMap<>(Json.object(words.get("regions"))));
        same(FieldReport.METHODS, words.get("methods"));
        same(FieldReport.NETWORKS, words.get("networks"));
        same(FieldReport.CDN, words.get("cdn"));
        System.out.println("Shared words OK");
    }

    private static SiteCheck check(String change) {
        String text = "{\"host\":\"example.org\",\"port\":443,\"code\":\"sni_blocked\",\"confidence\":\"medium\",\"also\":[],\"udp\":\"open\","
            + "\"retry_after\":null,\"addresses\":[],\"via_tunnel\":false,\"evidence\":[{\"probe\":\"site\"}],\"whitelist\":null,"
            + "\"redirect\":null,\"advice\":[{\"action\":\"desync\"},{\"action\":\"use_node\"},{\"action\":\"use_reality\"},"
            + "{\"action\":\"cdn_front\"}],\"bypass\":\"\",\"form\":0}";
        for (String pair : change.isEmpty() ? new String[0] : change.split(";")) {
            expect(text.contains(pair.split("=>")[0]));
            text = text.replace(pair.split("=>")[0], pair.split("=>")[1]);
        }
        return new SiteCheck(Json.read(text));
    }

    private static void sites() throws Exception {
        same(check("").steps(false), "[TURN_ON_BYPASS, ADD_KEY, OWN_SERVER]");
        same(check("").steps(true), "[TURN_ON_BYPASS, CONNECT, OWN_SERVER]");
        // The bypass was tried a moment ago. Its result decides, not the general advice.
        same(check("\"bypass\":\"\"=>\"bypass\":\"fails\"").steps(false), "[ADD_KEY, OWN_SERVER]");
        same(check("\"bypass\":\"\"=>\"bypass\":\"opens\";desync=>use_node").steps(false), "[TURN_ON_BYPASS, ADD_KEY, OWN_SERVER]");
        SiteCheck late = check("sni_blocked=>site_rate_limited;\"retry_after\":null=>\"retry_after\":300;desync=>wait_retry_after;use_node=>change_exit_ip");
        same(late.steps(true), "[WAIT, OTHER_KEY, OWN_SERVER]");
        same(SiteCheck.pause(late.waitSeconds), "Сайт попросил подождать: 5 мин.");
        same(SiteCheck.pause(-1), "Сайт попросил подождать. Повторите позже.");
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            for (String code : SiteCheck.CODES) for (String confidence : SiteCheck.CONFIDENCE) {
                SiteCheck result = check("sni_blocked=>" + code + ";medium=>" + confidence);
                expect(result.title().length() > 8);
                // A guess is called a guess, a proven result needs no reservation.
                boolean open = code.equals("ok") || code.equals("unknown");
                same(result.detail().contains(Lang.t("why_unsure")), confidence.equals("low") && !open);
                same(result.detail().contains(Lang.t("why_likely")), confidence.equals("medium") && !open);
            }
            for (SiteCheck.Step step : SiteCheck.Step.values()) if (step != SiteCheck.Step.WAIT && step != SiteCheck.Step.OWN_SERVER)
                expect(!SiteCheck.button(step).isEmpty());
        }
        Texts.use("ru");
        expect(check("\"redirect\":null=>\"redirect\":\"b.example\"").detail().startsWith("Сайт ведёт на b.example,"));
        refuse("invalid_json", () -> check("sni_blocked=>hacked"));
        refuse("invalid_json", () -> check("\"also\":[]=>\"also\":[\"hacked\"]"));
        String limited = "{\"active\":true,\"confidence\":\"high\",\"names\":[\"ya.ru\",\"vk.com\"],\"addresses\":[\"77.88.55.242\"],"
            + "\"name_passes\":false,\"address_passes\":null,\"blocked\":[\"github.com\"],\"evidence\":[]}";
        SiteCheck.Allowed list = new SiteCheck.Allowed(Json.read(limited));
        expect(list.active && list.namePasses == false && list.addressPasses == null && list.detail().contains("ya.ru, vk.com"));
        expect(check("sni_blocked=>whitelist_only;\"whitelist\":null=>\"whitelist\":" + limited).detail().contains("github.com"));
        expect(new SiteCheck.Allowed(Json.read(limited.replace("true", "null"))).title().contains("Не удалось"));
        String[][] typed = {{"https://www.Example.org/a?b#c", "www.example.org"}, {" example.org:443 ", "example.org"}, {"пример.рф", "xn--e1afmkfd.xn--p1ai"},
            {"user@example.org", "example.org"}, {"1.1.1.1", "1.1.1.1"}, {"[2001:db8::1]:443", "null"}, {"2606:4700::1", "2606:4700::1"}, {"word", "null"},
            {"", "null"}, {"a b.org", "null"}};
        if (SiteCheck.site("#".repeat(300_000) + "\n#") != null) throw new AssertionError("a pasted page is no site");
        for (String[] row : typed) if (!String.valueOf(SiteCheck.site(row[0])).equals(row[1]) && !row[0].startsWith("["))
            throw new AssertionError(row[0] + " " + SiteCheck.site(row[0]));
        System.out.println("Site checks OK");
    }

    private static void incoming() {
        String[][] cases = {{Json.string(rows("tasks").get(0), "task"), "TASK"}, {Json.string(rows("tasks").get(0), "result"), "ANSWER"},
            {Json.strings(rows("series").get(0), "codes").get(0), "SERIES"}, {"https://sub.example/list?token=1", "SUBSCRIPTION"},
            {"trojan://x@a.example:1#a", "KEYS"}, {"http://example.org", "PAGE"}, {"https://example.org", "PAGE"}, {"hello", "UNKNOWN"}, {"", "UNKNOWN"}};
        for (String[] row : cases) same(Incoming.of(row[0]), row[1]);
        // A friend writes a few words around the link.
        String task = cases[0][0];
        String[][] messages = {{"Привет! Вот ключ: trojan://x@a.example:1#Home, попробуй", "KEYS"}, {"check this please " + task + "\nthanks", "TASK"},
            {"list (https://sub.example/list?token=1)", "SUBSCRIPTION"}, {"see https://a.example/x or https://b.example/y", "UNKNOWN"},
            {"glass://x@a.example:1", "UNKNOWN"}, {"see <trojan://x@a.example:1> and <trojan://y@b.example:2>", "KEYS"}};
        for (String[] row : messages) {
            same(Incoming.of(row[0]), "UNKNOWN");
            same(Incoming.of(Incoming.inside(row[0])), row[1]);
        }
        same(OpenNodes.parse(Incoming.inside(messages[5][0])).nodes.size(), 2);
        same(Incoming.inside("see glass://x@a.example:1"), ""); // the end of another word is not a key
        same(Incoming.inside(messages[0][0]), "trojan://x@a.example:1#Home");
        same(Incoming.inside(messages[2][0]), "https://sub.example/list?token=1");
        System.out.println("Incoming OK");
    }

    // ---- The report ----

    private static void reports() throws Exception {
        for (Map<String, Object> row : rows("reports")) {
            List<FieldReport.Attempt> tries = new ArrayList<>();
            for (Object item : Json.list(row, "tries"))
                tries.add(new FieldReport.Attempt((String) ((List<?>) item).get(0), ((Long) ((List<?>) item).get(1)).intValue(), (String) ((List<?>) item).get(2)));
            String text = FieldReport.build(tries, Json.string(row, "operator"), (String) row.get("region"), Json.string(row, "network"),
                (Boolean) row.get("whitelist"), Json.number(row, "now") * 1000);
            same(text, row.get("text"));
            same(FieldReport.fileName(text), row.get("file"));
            same(FieldReport.github(text), row.get("link"));
        }
        for (Object week : Json.list(desktop, "weeks")) same(FieldReport.week((Long) ((List<?>) week).get(0) * 1000), ((List<?>) week).get(1));
        for (Map<String, Object> row : rows("ways")) {
            Map<String, Object> raw = Json.object(row.get("node"));
            same(FieldReport.method(OpenNodes.Node.build(raw, "x")), row.get("method"));
        }
        List<FieldReport.Attempt> one = Collections.singletonList(new FieldReport.Attempt("hysteria2", 0, "a"));
        expect(FieldReport.nothingWorked(FieldReport.build(one, "ru-mts", null, "mobile", null, 0)));
        refuse("invalid_operator", () -> FieldReport.build(one, "ru-myserver", null, "mobile", null, 0));
        refuse("invalid_region", () -> FieldReport.build(one, "ru-mts", "ir-1", "mobile", null, 0));
        refuse("invalid_network", () -> FieldReport.build(one, "ru-mts", null, "wifi at home", null, 0));
        refuse("nothing_to_report", () -> FieldReport.build(Collections.emptyList(), "ru-mts", null, "mobile", null, 0));

        // What the phone has measured. A silent own server counts, a refusal and a stranger do not.
        String home = "hysteria2://k@%s:443?sni=a.example#%s\n";
        OpenNodes nodes = OpenNodes.EMPTY.add(OpenNodes.parse(String.format(home + home + home, "1.2.3.4", "a", "1.2.3.5", "b", "192.168.1.9", "local")))
            .add(OpenNodes.parse(String.format(home, "1.2.3.6", "free")).ofStrangers());
        OpenNodes.Report report = new OpenNodes.Report("{\"now\":0,\"rows\":[[0,0],[1,0],[2,20],[3,0],[9,5]],\"denied\":[1]}");
        List<FieldReport.Attempt> found = FieldReport.collect(nodes, report);
        expect(found.size() == 1 && found.get(0).ms == 0 && found.get(0).target.equals(nodes.nodes.get(0).key));
        String text = FieldReport.build(found, "ru-mts", null, "mobile", null, 0);
        for (OpenNodes.Node node : nodes.nodes) expect(!text.contains(node.name + " ") && !text.contains(String.valueOf(node.options.get("server"))) && !text.contains(node.key));
        // A site that opens without the bypass proves nothing about it.
        found = FieldReport.collectSites(new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,90],[1,400],[2,0]],\"forms\":[[0,0],[1,3]]}"));
        expect(found.size() == 1 && found.get(0).method.equals("desync:records-disorder") && found.get(0).ms == 400);
        System.out.println("Field reports OK");
    }

    // ---- Updates ----

    private static Updates.Apk apk(String name, String version, String signer) {
        return new Updates.Apk(name, Updates.code(version), version, new HashSet<>(Collections.singletonList(signer)), false);
    }

    /** Pages of an invented network. An APK is the text "name version signer", or with a processor after it. */
    private static final class Web implements Updates.Source, Updates.Inspector {
        final Map<String, String> pages = new java.util.HashMap<>();
        final List<String> asked = new ArrayList<>();
        String reason; // of the phone itself, for every address

        private String page(String address) throws IOException {
            asked.add(address);
            if (reason != null) throw new OpenNodes.Failure(reason);
            if (!pages.containsKey(address)) throw new IOException();
            return pages.get(address);
        }
        @Override public String redirect(String address) throws IOException { return page(address); }
        @Override public void download(String address, long limit, OutputStream target) throws IOException {
            target.write(page(address).getBytes(StandardCharsets.UTF_8));
        }
        @Override public Updates.Apk inspect(File file) {
            try {
                String[] words = new String(Files.readAllBytes(file.toPath()), StandardCharsets.UTF_8).split(" ");
                if (words.length == 4) return new Updates.Apk(words[0], Updates.code(words[1]), words[1], Collections.singleton(words[2]), false, Collections.singleton(words[3]));
                return words.length == 3 ? apk(words[0], words[1], words[2]) : null;
            } catch (IOException impossible) { throw new AssertionError(impossible); }
        }
    }

    /** GitHub alone: without its list a release is not complete, and a file with another checksum is refused. */
    private static void sums(File target, Updates.Apk installed) throws Exception {
        Web web = new Web();
        web.pages.put(Updates.GITHUB.latest, Updates.PROJECT + "/releases/tag/v3.4.0");
        Updates.Found found = Updates.check(installed.code, Arrays.asList(Updates.GITHUB), web);
        String file = Updates.PACKAGE + " 3.4.0 ours", list = Updates.PROJECT + "/releases/download/v3.4.0/SHA256SUMS";
        StringBuilder sum = new StringBuilder();
        for (byte b : java.security.MessageDigest.getInstance("SHA-256").digest(file.getBytes(StandardCharsets.UTF_8))) sum.append(String.format("%02x", b));
        String name = Updates.fileName("3.4.0"), other = "0".repeat(64) + "  proxy-workbench-3.4.0.zip\n";
        web.pages.put(Updates.GITHUB.file("3.4.0"), file);
        for (String text : new String[]{null, other, "<html>", sum + "  " + name + ".sha256\n", sum + " " + name, "1".repeat(64) + "  " + name,
                sum + " ?" + name, sum + "  " + name + "\n" + "0".repeat(64) + " *" + name}) {
            if (text != null) web.pages.put(list, text);
            refuse("mirrors_failed", () -> Updates.download(found, installed, target, web, web));
            expect(!target.exists());
        }
        for (String text : new String[]{other + sum + "  " + name + "\n", sum.toString().toUpperCase(java.util.Locale.ROOT) + " *" + name + "\r\n" + other}) {
            web.pages.put(list, text);
            same(Updates.download(found, installed, target, web, web).version, "3.4.0");
        }
        target.delete();
        web.pages.put(Updates.GITHUB.file("3.4.0"), file + "x"); // changed on its way
        refuse("mirrors_failed", () -> Updates.download(found, installed, target, web, web));
        expect(!target.exists());
    }

    private static void steps() {
        long day = 24 * 60 * 60_000L;
        for (boolean free : new boolean[]{false, true}) for (boolean silent : new boolean[]{false, true}) for (boolean here : new boolean[]{false, true}) {
            same(Updates.next(false, here, 0, free, silent, false), Updates.Step.NOTHING);
            same(Updates.next(true, here, 9 * day, free, silent, true), Updates.Step.NOTHING);  // never while a connection is being made
        }
        same(Updates.next(true, false, 0, true, true, false), Updates.Step.TAKE);
        same(Updates.next(true, false, 0, false, true, false), Updates.Step.TELL);              // mobile data belongs to the person
        for (boolean free : new boolean[]{false, true}) {
            same(Updates.next(true, true, 0, free, true, false), Updates.Step.NIGHT);
            same(Updates.next(true, true, 3 * day, free, true, false), Updates.Step.ASK);       // some phones never rest
            same(Updates.next(true, true, 0, free, false, false), Updates.Step.ASK);            // Android 11 and older
        }
        expect(!Updates.unseen(false, false, false, false) && Updates.unseen(true, false, false, true) && Updates.unseen(true, true, true, false));
        expect(!Updates.unseen(true, true, true, true));    // "always hide my address": a few seconds without the VPN would show it
        expect(!Updates.unseen(true, true, false, false));  // the private pool would not come back
    }

    private static void updates() throws Exception {
        Map<String, Object> places = Json.object(desktop.get("mirrors")), urls = Json.object(places.get("urls"));
        Updates.Mirror gitlab = Updates.gitlab(Json.string(places, "gitlab")), own = Updates.own(Json.string(places, "own"));
        same(Updates.GITHUB.file("3.4.0"), urls.get("github"));
        same(gitlab.file("3.4.0"), urls.get("gitlab"));
        same(own.file("3.4.0"), urls.get("own-1"));
        same(Updates.code("3.3.3"), 3003003);
        same(Updates.code("2100.0.0"), 2_100_000_000);
        same(Updates.code("2100.0.1"), -1);
        for (String bad : new String[]{"3.3", "03.3.3", "3.3.3-rc1", "3.1000.0", "", "../x"}) same(Updates.code(bad), -1);
        for (String bad : new String[]{"http://a.example", "https://u@a.example/", "https://a.example/?x", "https://a.example/../b", "https://a.example/a b"})
            refuse("invalid_link", () -> Updates.own(bad));

        String name = Updates.PACKAGE;
        Updates.Apk installed = apk(name, "3.3.3", "ours");
        List<Updates.Mirror> all = Arrays.asList(Updates.GITHUB, gitlab, own);
        Web web = new Web();
        expect(Updates.check(installed.code, all, web).answered == 0); // blocked everywhere is not "up to date"
        web.pages.put(Updates.GITHUB.latest, "https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3");
        web.pages.put(gitlab.latest, "https://gitlab.example.org/team/app/-/releases/v3.4.0");
        web.pages.put(own.catalog(), "{\"version\":\"3.4.0\",\"entries\":{}}");
        Updates.Found found = Updates.check(installed.code, all, web);
        same(found.version, "3.4.0"); // one mirror may hide a new version
        // Without a network, or under a foreign VPN, every mirror looks blocked. The person has to know the reason.
        for (String reason : new String[]{"no_network", "vpn_is_on"}) {
            web.reason = reason;
            web.asked.clear();
            refuse(reason, () -> Updates.check(installed.code, all, web));
            refuse(reason, () -> Updates.download(found, installed, work.resolve("none.apk").toFile(), web, web));
            expect(web.asked.size() == 2 && !work.resolve("none.apk").toFile().exists());
        }
        web.reason = "too_large"; // of one page
        expect(Updates.check(installed.code, all, web).answered == 0);
        web.reason = null;
        expect(found.answered == 3 && found.mirrors.equals(Arrays.asList(gitlab, own)));
        expect(Updates.check(Updates.code("3.4.0"), all, web).version == null);
        // A mirror that names a version that does not exist hides nothing of what GitHub offers.
        web.pages.put(Updates.GITHUB.latest, "https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.4.0");
        web.pages.put(own.catalog(), "{\"version\":\"9999.0.0\"}");
        Updates.Found honest = Updates.check(installed.code, all, web);
        same(honest.version, "3.4.0");
        expect(honest.mirrors.equals(Arrays.asList(Updates.GITHUB, gitlab)));
        web.pages.put(Updates.GITHUB.latest, "https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3");
        web.pages.put(own.catalog(), "{\"version\":\"3.4.0\",\"entries\":{}}");

        File target = work.resolve("new.apk").toFile();
        refuse("mirrors_failed", () -> Updates.download(found, installed, target, web, web));
        sums(work.resolve("sums.apk").toFile(), installed);
        steps();
        // The first mirror gives a file of a stranger with the right name and version.
        web.pages.put(gitlab.file("3.4.0"), name + " 3.4.0 theirs");
        refuse("unverified", () -> Updates.download(found, installed, target, web, web));
        expect(!target.exists());
        web.pages.put(own.file("3.4.0"), name + " 3.4.0 ours");
        same(Updates.download(found, installed, target, web, web).version, "3.4.0");
        expect(target.exists());
        target.delete();
        // An old genuine file under a new name would bring back its mistakes.
        web.pages.put(own.file("3.4.0"), name + " 3.3.2 ours");
        refuse("unverified", () -> Updates.download(found, installed, target, web, web));
        expect(!target.exists());
        // Genuine and newer than the installed one, but not the version that the mirror has named.
        web.pages.put(own.file("3.4.0"), name + " 3.3.9 ours");
        web.pages.remove(gitlab.file("3.4.0"));
        refuse("mirrors_failed", () -> Updates.download(found, installed, target, web, web));
        expect(!target.exists());

        Object[][] cases = {{apk(name, "3.4.0", "ours"), "NEWER"}, {installed, "SAME"}, {apk(name, "3.3.2", "ours"), "OLDER"}, {apk(name, "9.0.0", "theirs"), "OTHER_PUBLISHER"},
            {apk(name + ".test", "9.0.0", "ours"), "OTHER_PUBLISHER"}, {apk("org.telegram.messenger", "9.0.0", "x"), "OTHER_APP"}, {null, "DAMAGED"},
            {new Updates.Apk(name, 9, "9", Collections.emptySet(), false), "DAMAGED"},
            {new Updates.Apk(name, 9_000_000, "9.0.0", installed.signers, true), "OTHER_PUBLISHER"}};
        for (Object[] row : cases) same(Updates.judge(installed, (Updates.Apk) row[0]), row[1]);

        // A phone may understand the package of another processor too. An update is always of the kind that is installed.
        java.util.Set<String> wide = Collections.singleton("arm64-v8a"), narrow = Collections.singleton("armeabi-v7a");
        Updates.Apk here = new Updates.Apk(name, 1, "1", installed.signers, false, narrow);
        same(Updates.judge(here, new Updates.Apk(name, 2, "2", installed.signers, false, narrow)), Updates.Verdict.NEWER);
        same(Updates.judge(here, new Updates.Apk(name, 2, "2", installed.signers, false, wide)), Updates.Verdict.OTHER_DEVICE);
        same(Updates.judge(here, new Updates.Apk(name, 2, "2", Collections.singleton("theirs"), false, wide)), Updates.Verdict.OTHER_PUBLISHER);
        // A mirror with another kind under the right name is of no use, however genuine and new the file is. The next one is asked.
        Updates.installed("/data/app/x/lib/arm");
        Updates.Apk box = new Updates.Apk(name, installed.code, installed.version, installed.signers, false, narrow);
        web.pages.put(gitlab.file("3.4.0"), name + " 3.4.0 ours arm64-v8a");
        refuse("mirrors_failed", () -> Updates.download(found, box, target, web, web));
        expect(!target.exists());
        web.pages.put(own.file("3.4.0"), name + " 3.4.0 ours armeabi-v7a");
        same(Updates.download(found, box, target, web, web).processors, narrow);
        expect(target.delete());
        for (String[] row : new String[][]{{"arm", "armv7"}, {"x86_64", "x86_64"}, {"arm64", "arm64"}}) {
            Updates.installed("/data/app/~~a==/" + name + "-b==/lib/" + row[0]);
            same(Updates.fileName("4.0.0"), "workbench-vpn-4.0.0-android-" + row[1] + ".apk");
            expect(Updates.GITHUB.file("4.0.0").endsWith("/v4.0.0/workbench-vpn-4.0.0-android-" + row[1] + ".apk"));
        }
        // TOCTOU: copyVerified rejects a file modified after inspection and leaves verified copy intact.
        File checked = work.resolve("checked.apk").toFile();
        Files.write(checked.toPath(), "genuine-apk".getBytes(StandardCharsets.UTF_8));
        String expectedSum = Updates.sha256(checked);
        java.io.ByteArrayOutputStream goodOut = new java.io.ByteArrayOutputStream();
        Updates.copyVerified(checked, goodOut, expectedSum);
        same(goodOut.toString(StandardCharsets.UTF_8.name()), "genuine-apk");
        Files.write(checked.toPath(), "tampered-apk".getBytes(StandardCharsets.UTF_8));
        java.io.ByteArrayOutputStream badOut = new java.io.ByteArrayOutputStream();
        refuse("unverified", () -> Updates.copyVerified(checked, badOut, expectedSum));
        refuse("unverified", () -> Updates.copyVerified(checked, badOut, null));
        // Atomic download uses .part and never overwrites target on failed verification.
        File existing = work.resolve("atomic.apk").toFile();
        Files.write(existing.toPath(), "previous".getBytes(StandardCharsets.UTF_8));
        web.pages.put(gitlab.file("3.4.0"), name + " 3.4.0 theirs");
        refuse("unverified", () -> Updates.download(found, installed, existing, web, web));
        same(new String(Files.readAllBytes(existing.toPath()), StandardCharsets.UTF_8), "previous");
        expect(!new File(existing.getParentFile(), existing.getName() + ".part").exists());
        // Built-in fallback mirrors require SHA256SUMS and return the winning mirror.
        Web fbWeb = new Web();
        fbWeb.pages.put(Updates.JSDELIVR.catalog(), "{\"version\":\"3.4.0\"}");
        fbWeb.pages.put(Updates.JSDELIVR.file("3.4.0"), name + " 3.4.0 ours");
        Updates.Found fbFound = Updates.check(installed.code, Arrays.asList(Updates.GITHUB, Updates.JSDELIVR, Updates.PROXYWORKBENCH), fbWeb);
        same(fbFound.version, "3.4.0");
        same(fbFound.source, "jsdelivr");
        // When already up to date, Found.source still records who answered.
        Web sameVerWeb = new Web();
        sameVerWeb.pages.put(Updates.PROXYWORKBENCH.catalog(), "{\"version\":\"3.0.0\"}");
        Updates.Found upToDate = Updates.check(installed.code, Arrays.asList(Updates.GITHUB, Updates.PROXYWORKBENCH), sameVerWeb);
        same(upToDate.version, null);
        same(upToDate.source, "proxyworkbench");
        File fbTarget = work.resolve("fb.apk").toFile();
        refuse("mirrors_failed", () -> Updates.downloadFrom(fbFound, installed, fbTarget, fbWeb, fbWeb));
        byte[] fbBytes = (name + " 3.4.0 ours").getBytes(StandardCharsets.UTF_8);
        StringBuilder fbSum = new StringBuilder();
        for (byte b : java.security.MessageDigest.getInstance("SHA-256").digest(fbBytes)) fbSum.append(String.format("%02x", b));
        fbWeb.pages.put(Updates.JSDELIVR.sums("3.4.0"), fbSum + "  " + Updates.fileName("3.4.0") + "\n");
        Updates.Taken taken = Updates.downloadFrom(fbFound, installed, fbTarget, fbWeb, fbWeb);
        same(taken.mirror.kind, "jsdelivr");
        same(taken.apk.version, "3.4.0");
        fbTarget.delete();
        // While GitHub answers, nobody else sees this phone. A file that GitHub then does not give comes from the spare place.
        List<Updates.Mirror> spare = Arrays.asList(Updates.GITHUB, Updates.GITHUB_RAW, Updates.JSDELIVR, Updates.PROXYWORKBENCH);
        fbWeb.pages.put(Updates.GITHUB.latest, Updates.PROJECT + "/releases/tag/v3.4.0");
        fbWeb.asked.clear();
        Updates.Found answered = Updates.check(installed.code, spare, fbWeb);
        same(fbWeb.asked, Collections.singletonList(Updates.GITHUB.latest));
        same(answered.version + " " + answered.source, "3.4.0 github");
        same(Updates.downloadFrom(answered, installed, fbTarget, fbWeb, fbWeb).mirror.kind, "jsdelivr");
        fbTarget.delete();
        fbWeb.pages.put(Updates.GITHUB.latest, Updates.PROJECT + "/releases/tag/v3.0.0");
        fbWeb.asked.clear();
        Updates.Found newest = Updates.check(installed.code, spare, fbWeb);
        same(fbWeb.asked.size() + " " + newest.version + " " + newest.mirrors.size() + " " + newest.answered, "1 null 0 1");
        System.out.println("Updates OK");
    }

    private static void lists() throws Exception {
        String catalog = new String(Files.readAllBytes(Paths.get("../../proxy_workbench/unblock/public_sources.json")), StandardCharsets.UTF_8);
        List<PublicLists.Source> all = PublicLists.read(catalog);
        expect(all.size() > 10 && !PublicLists.suited(all, "ru", true).isEmpty() && PublicLists.suited(all, "ru", false).get(0).region.equals("ru"));
        // Under limits the lists made for them come first. Then the others follow, because some of their servers may pass too.
        boolean made = true;
        for (PublicLists.Source source : PublicLists.suited(all, "ru", true)) {
            expect(made || !source.purpose.equals("whitelist"));
            made = source.purpose.equals("whitelist");
        }
        expect(PublicLists.suited(all, "ru", true).get(0).purpose.equals("whitelist") && !PublicLists.suited(all, "tr", true).isEmpty());
        for (boolean limited : new boolean[]{true, false}) for (PublicLists.Source source : PublicLists.suited(all, "tr", limited)) same(source.region, "any");

        List<PublicLists.Source> suited = PublicLists.suited(all, "ru", false);
        List<List<String>> asked = new ArrayList<>();
        byte[][] pages = {"<html>blocked</html>".getBytes(), "trojan://x@a.example:1#a\ntrojan://x@b.example:1#b\ntrojan://x@c.exam".getBytes(), "socks5://1.2.3.4:5".getBytes(),
            java.util.Base64.getEncoder().encode("trojan://x@d.example:1#d\n".getBytes())};
        PublicLists.Network web = (lists, limit, taken) -> {
            asked.addAll(lists);
            for (int i = 0; i < pages.length; i++) if (!taken.test(i, pages[i])) return;
        };
        refuse("consent_required", () -> {
            try { PublicLists.load(suited, false, web, (source, nodes) -> true); }
            catch (IOException impossible) { throw new AssertionError(impossible); }
        });
        expect(asked.isEmpty());
        List<String> read = new ArrayList<>();
        PublicLists.load(suited, true, web, (source, nodes) -> {
            expect(nodes.strangers.size() == nodes.nodes.size());
            read.add(source.id + " " + nodes.nodes.size());
            return true;
        });
        same(read, "[" + suited.get(1).id + " 2, " + suited.get(3).id + " 1]"); // a page about a block and an open proxy are no lists
        expect(asked.size() == suited.size());
        for (List<String> addresses : asked) expect(addresses.stream().allMatch(address -> address.startsWith("https://"))
            && addresses.stream().map(address -> address.split("/")[2]).distinct().count() >= 2);
        expect(asked.stream().filter(addresses -> addresses.stream().anyMatch(address -> address.startsWith("https://fastly.jsdelivr.net/gh/"))).count() > 5);
        expect(asked.stream().filter(addresses -> addresses.stream().anyMatch(address -> address.startsWith("https://testingcf.jsdelivr.net/gh/"))).count() > 5);
        expect(asked.stream().filter(addresses -> addresses.stream().anyMatch(address -> address.startsWith("https://cdn.statically.io/gh/"))).count() > 5);
        for (List<String> addresses : asked) expect(addresses.size() <= 16 && addresses.stream().distinct().count() == addresses.size());
        read.clear();
        PublicLists.load(suited, true, web, (source, nodes) -> { read.add(source.id); return false; });
        expect(read.size() == 1);

        // A phone needs seconds for thousands of links, so a long list is read here and there. A short one stays as it is.
        StringBuilder many = new StringBuilder();
        for (int i = 0; i < 4_000; i++) many.append("trojan://x@m").append(i).append(".example:443#m\n");
        List<OpenNodes.Node> thin = OpenNodes.parse(PublicLists.some(many.toString())).nodes;
        expect(thin.size() == PublicLists.LINES && thin.get(0).options.get("server").equals("m0.example") && thin.get(399).options.get("server").equals("m3990.example"));
        String few = many.substring(0, many.indexOf("trojan://x@m400."));
        expect(PublicLists.some(few).equals(few));

        // A list may end anywhere, also inside a letter or a group of base64.
        StringBuilder lines = new StringBuilder();
        for (int i = 0; i < 40; i++) lines.append("trojan://x@s").append(i).append(".example:443?sni=a.example#\uD83C\uDDE9\uD83C\uDDEA \u0421\u0435\u0440\u0432\u0435\u0440 ").append(i).append('\n');
        byte[] plain = lines.toString().getBytes(StandardCharsets.UTF_8), packed = java.util.Base64.getEncoder().encode(plain);
        for (byte[] list : new byte[][]{plain, packed}) for (int size = list.length - 200; size <= list.length; size++) {
            OpenNodes.Import part = OpenNodes.parse(PublicLists.whole(Arrays.copyOf(list, size)));
            expect(part.nodes.size() >= 36 && part.skipped == 0);
            for (OpenNodes.Node node : part.nodes) expect(((String) node.options.get("server")).matches("s[0-9]+\\.example") && Long.valueOf(443).equals(node.options.get("port")));
        }
        System.out.println("Public lists OK");
    }

    // ---- The page for a neighbour ----

    private static String[] ask(String url, String path, String... more) throws IOException {
        int port = Integer.parseInt(url.replaceFirst("http://127.0.0.1:([0-9]+)/.*", "$1"));
        try (Socket socket = new Socket("127.0.0.1", port)) {
            socket.setSoTimeout(5000);
            StringBuilder text = new StringBuilder("GET " + path + " HTTP/1.1\r\n");
            for (String line : more) text.append(line).append("\r\n");
            if (more.length == 0) text.append("Host: 127.0.0.1:").append(port).append("\r\n");
            socket.getOutputStream().write(text.append("\r\n").toString().getBytes(StandardCharsets.US_ASCII));
            ByteArrayOutputStream body = new ByteArrayOutputStream();
            InputStream input = socket.getInputStream();
            byte[] block = new byte[4096];
            for (int size; (size = input.read(block)) > 0;) body.write(block, 0, size);
            return new String(body.toByteArray(), StandardCharsets.ISO_8859_1).split("\r\n\r\n", 2);
        }
    }

    private static void page() throws Exception {
        byte[] app = new byte[200_000];
        new java.util.Random(7).nextBytes(app);
        int[] events = {0};
        List<LocalPage.Item> items = Arrays.asList(new LocalPage.Item(Updates.fileName("3.4.0"), LocalPage.APK, app.length, () -> new ByteArrayInputStream(app)),
            new LocalPage.Item("keys.pwb", LocalPage.FILE, 5, () -> new ByteArrayInputStream("abcde".getBytes(StandardCharsets.US_ASCII))));
        LocalPage page = new LocalPage(InetAddress.getByName("127.0.0.1"), items, 60_000, new SecureRandom(), () -> { synchronized (events) { events[0]++; } });
        String url = page.url(), path = url.replaceFirst("http://[^/]+", ""), host = "Host: " + url.replaceFirst("http://([^/]+)/.*", "$1");
        expect(path.matches("/[a-z2-9]{12}/"));
        String[] answer = ask(url, path);
        expect(answer[0].startsWith("HTTP/1.1 200 OK") && answer[0].contains("Content-Security-Policy") && answer[1].contains("workbench-vpn-3.4.0-android-arm64.apk"));
        expect(!answer[1].contains("<script") && answer[1].contains("keys.pwb"));
        String file = path + Updates.fileName("3.4.0");
        expect(Arrays.equals(ask(url, file)[1].getBytes(StandardCharsets.ISO_8859_1), app) && page.taken() == 1);
        String[] rest = ask(url, file, host, "Range: bytes=199990-");
        expect(rest[0].startsWith("HTTP/1.1 206") && rest[0].contains("bytes 199990-199999/200000") && rest[1].length() == 10);
        // Nobody finds the page without its address, and a site in a browser cannot ask for it.
        for (String wrong : new String[]{"/", "/abc/", path + "../x", path + "other", file.replace(path, "/")}) expect(ask(url, wrong)[0].startsWith("HTTP/1.1 404"));
        expect(ask(url, path, "Host: evil.example")[0].startsWith("HTTP/1.1 400"));
        // On a phone an exception on any thread stops the whole app and the VPN with it.
        List<Throwable> crashes = Collections.synchronizedList(new ArrayList<>());
        Thread.UncaughtExceptionHandler usual = Thread.getDefaultUncaughtExceptionHandler();
        Thread.setDefaultUncaughtExceptionHandler((thread, crash) -> crashes.add(crash));
        try {
            for (String garbage : new String[]{"\r\n\r\n", " \r\n\r\n", "GET\r\n\r\n", "\0\r\n\r\n", "\r\n\r\n\r\n"}) try (Socket peer = new Socket("127.0.0.1", java.net.URI.create(url).getPort())) {
                peer.getOutputStream().write(garbage.getBytes(StandardCharsets.ISO_8859_1));
                peer.setSoTimeout(5_000);
                expect(new String(peer.getInputStream().readAllBytes(), StandardCharsets.ISO_8859_1).startsWith("HTTP/1.1 400"));
            }
        } finally { Thread.setDefaultUncaughtExceptionHandler(usual); }
        expect(crashes.isEmpty());
        expect(page.running() && page.leftMs() > 0);
        page.close();
        expect(!page.running() && events[0] >= 3);
        try { ask(url, path); throw new AssertionError("the page still answers"); }
        catch (IOException closed) { /* As it should. */ }
        LocalPage brief = new LocalPage(InetAddress.getByName("127.0.0.1"), items, 300, new SecureRandom(), () -> { });
        for (int i = 0; i < 100 && brief.running(); i++) Thread.sleep(50);
        expect(!brief.running());
        try { new LocalPage.Item("../x", LocalPage.FILE, 1, null); throw new AssertionError(); }
        catch (IllegalArgumentException refused) { /* As it should. */ }
        System.out.println("Local page OK");
    }

    public static void main(String[] args) throws Exception {
        Texts.use("ru");
        desktop = Json.read(new String(Files.readAllBytes(Paths.get("tests/desktop/phone.json")), StandardCharsets.UTF_8));
        work = Files.createTempDirectory("pwb-phone");
        try {
            words();
            sites();
            incoming();
            tasks();
            bundles();
            streams();
            series();
            reports();
            updates();
            lists();
            page();
        } finally {
            for (File file : work.toFile().listFiles()) file.delete();
            Files.delete(work);
        }
    }
}
