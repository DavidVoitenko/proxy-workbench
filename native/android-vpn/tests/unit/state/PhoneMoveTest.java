// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.qr.QrSeries;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.session.VpnRequest;

/** Pure JVM tests for PhoneMove, Handoff.unlockMove, and QrSeries PWQ2. */
public final class PhoneMoveTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static void same(Object actual, Object expected, String message) {
        if (!java.util.Objects.equals(actual, expected))
            throw new AssertionError(message + ": expected=" + expected + " actual=" + actual);
    }

    private static void refuse(String expectedCode, Throwing action) {
        try {
            action.run();
        } catch (OpenNodes.Failure failure) {
            same(failure.code, expectedCode, "failure code");
            return;
        } catch (Exception other) {
            throw new AssertionError("Expected Failure(" + expectedCode + "), got " + other, other);
        }
        throw new AssertionError("Expected Failure(" + expectedCode + "), succeeded");
    }

    private interface Throwing { void run() throws Exception; }

    private static OpenNodes.Node vless(String name, String server, long port, String uuid) {
        Map<String, Object> raw = new LinkedHashMap<>();
        raw.put("type", "vless");
        raw.put("server", server);
        raw.put("port", port);
        raw.put("uuid", uuid);
        raw.put("tls", true);
        return OpenNodes.Node.build(raw, name);
    }

    private static OpenNodes.Node trojan(String name, String server, long port, String password) {
        Map<String, Object> raw = new LinkedHashMap<>();
        raw.put("type", "trojan");
        raw.put("server", server);
        raw.put("port", port);
        raw.put("password", password);
        return OpenNodes.Node.build(raw, name);
    }

    private static PhoneMove.Snapshot sampleSnapshot() {
        OpenNodes.Node n1 = trojan("Home EU", "eu.example.org", 443, "secret-one");
        OpenNodes.Node n2 = vless("Office NL", "nl.example.org", 8443, "11111111-1111-1111-1111-111111111111");
        OpenNodes.Node s1 = vless("Starred DE", "de.example.org", 443, "22222222-2222-2222-2222-222222222222");
        Set<String> manual = new HashSet<>(Arrays.asList(n1.key, n2.key));
        List<PhoneMove.Star> stars = Collections.singletonList(new PhoneMove.Star(s1, "DE"));
        List<String> bans = Arrays.asList("0123456789abcdef", "fedcba9876543210");
        return new PhoneMove.Snapshot(
            Arrays.asList(n1, n2), manual, "https://sub.example.org/list",
            stars, bans,
            "DE", Countries.Order.NAME.name(), true, true,
            "SEALED", "NL", false, false, true,
            true, true, false, true,
            Arrays.asList("example.com", "news.example.org"),
            Collections.singletonList("bank.example.com"),
            true, "com.example.bank", "com.example.browser,com.example.chat",
            Arrays.asList("chatgpt", "claude"),
            Collections.singletonList("docs.example.org"),
            30, true, true, "obfs4 198.51.100.1:443 0123456789ABCDEF0123456789ABCDEF01234567 cert=abc iat-mode=0",
            "ru", "light");
    }

    private static void roundTrip() throws Exception {
        SecureRandom random = new SecureRandom();
        PhoneMove.Snapshot original = sampleSnapshot();
        String password = Handoff.newPassword(random);
        long now = 1_750_000_000L;
        byte[] packed = PhoneMove.pack(original, password.toCharArray(), "4.1.0", now, random);

        if (System.getenv("PWB_MOVE_BUNDLE") != null) {
            Files.write(Paths.get(System.getenv("PWB_MOVE_BUNDLE")), packed);
            Files.write(Paths.get(System.getenv("PWB_MOVE_BUNDLE") + ".password"), password.getBytes(StandardCharsets.US_ASCII));
        }

        try (Handoff bundle = new Handoff(PhoneMove.channel(packed))) {
            expect(bundle.sealed && bundle.hasKeys && bundle.hasPhoneMove(), "bundle flags");
            char[] typed = password.toCharArray();
            PhoneMove.Snapshot restored = PhoneMove.unpack(bundle, typed, now);
            expect(new String(typed).replace("\0", "").isEmpty(), "password erased");
            same(restored.ownServers.size(), 2, "own servers count");
            same(restored.ownServers.get(0).name, "Home EU", "server 0 name");
            same(restored.ownServers.get(1).name, "Office NL", "server 1 name");
            same(restored.subscription, "https://sub.example.org/list", "subscription");
            same(restored.stars.size(), 1, "stars count");
            same(restored.stars.get(0).country, "DE", "star country");
            same(restored.bans.size(), 2, "bans count");
            same(restored.country, "DE", "country");
            same(restored.countriesOrder, "NAME", "countries order");
            expect(restored.strangers && restored.strangersSet, "strangers");
            same(restored.shieldLevel, "SEALED", "shield level");
            same(restored.shieldFirst, "NL", "shield first");
            expect(!restored.shieldOwnLater && !restored.askOwn && restored.checkedOnly, "shield/safety flags");
            expect(restored.everything && restored.hide && !restored.quic && restored.ads, "routing flags");
            same(restored.sites, Arrays.asList("example.com", "news.example.org"), "sites");
            same(restored.direct, Collections.singletonList("bank.example.com"), "direct");
            expect(restored.appsOnly, "apps only");
            same(restored.appsOutside, "com.example.bank", "apps outside");
            same(restored.appsInside, "com.example.browser,com.example.chat", "apps inside");
            same(restored.services, Arrays.asList("chatgpt", "claude"), "services");
            same(restored.mustOpen, Collections.singletonList("docs.example.org"), "must");
            same(restored.rotateMinutes, 30, "rotate");
            expect(restored.recentHidden && restored.torOn, "recentHidden/tor");
            expect(restored.torBridges.startsWith("obfs4 "), "tor bridges");
            same(restored.language, "ru", "language");
            same(restored.theme, "light", "theme");
        }

        // Spelling forgiveness: lowercase, spaces, I/L/O
        String fuzzy = password.toLowerCase(java.util.Locale.ROOT).replace("-", "  ").replace('1', 'l').replace('0', 'o');
        try (Handoff bundle = new Handoff(PhoneMove.channel(packed))) {
            PhoneMove.Snapshot restored = PhoneMove.unpack(bundle, fuzzy.toCharArray(), now);
            same(restored.ownServers.size(), 2, "fuzzy password roundtrip");
        }

        // Empty (0 own servers) bundle
        PhoneMove.Snapshot empty = PhoneMove.Snapshot.EMPTY;
        String emptyPass = Handoff.newPassword(random);
        byte[] emptyPacked = PhoneMove.pack(empty, emptyPass.toCharArray(), "4.1.0", now, random);
        if (System.getenv("PWB_MOVE_EMPTY_BUNDLE") != null) {
            Files.write(Paths.get(System.getenv("PWB_MOVE_EMPTY_BUNDLE")), emptyPacked);
            Files.write(Paths.get(System.getenv("PWB_MOVE_EMPTY_BUNDLE") + ".password"), emptyPass.getBytes(StandardCharsets.US_ASCII));
        }
        try (Handoff bundle = new Handoff(PhoneMove.channel(emptyPacked))) {
            expect(bundle.sealed && !bundle.hasKeys && bundle.hasPhoneMove(), "empty bundle flags");
            PhoneMove.Snapshot restored = PhoneMove.unpack(bundle, emptyPass.toCharArray(), now);
            same(restored.ownServers.size(), 0, "empty own servers");
            expect(!restored.hasUserData(), "empty has no user data");
        }
    }

    /** What the person has said about Android Auto, calls and banks. */
    private static Map<Passing.Who, Passing.Answer> said(Passing.Answer car, Passing.Answer phone, Passing.Answer sites) {
        Map<Passing.Who, Passing.Answer> answers = new java.util.EnumMap<>(Passing.Who.class);
        if (car != null) answers.put(Passing.Who.CAR, car);
        if (phone != null) answers.put(Passing.Who.PHONE, phone);
        if (sites != null) answers.put(Passing.Who.SITES, sites);
        return answers;
    }

    /** Countries that the person does not want. An app that does not know them refuses the file instead of leaving them out silently. */
    private static void countries() {
        Map<Passing.Who, Passing.Answer> nothing = Collections.emptyMap();
        PhoneMove.Snapshot plain = phone(true, false, "ONE", nothing), from = plain.avoiding(Arrays.asList("DE", "nowhere", "PL", "DE"));
        same(from.away, Arrays.asList("DE", "PL"), "only countries, each once");
        expect(from.hasSettings() && from.hasUserData() && !plain.hasSettings(), "they are something to move");
        String json = PhoneMove.settingsJson(from);
        expect(json.contains("\"move\":3") && json.contains("\"away\":[\"DE\",\"PL\"]"), "in the file");
        expect(PhoneMove.settingsJson(plain).contains("\"move\":1") && !PhoneMove.settingsJson(plain).contains("away"), "without them the file is as before");
        PhoneMove.Snapshot arrived = PhoneMove.parseSettings(json, Collections.emptyList());
        same(arrived.away, from.away, "read again");
        same(PhoneMove.merge(plain.avoiding(Collections.singletonList("FR")), arrived, PhoneMove.Mode.REPLACE, false).away, from.away, "replaced");
        same(PhoneMove.merge(plain.avoiding(Collections.singletonList("FR")), arrived, PhoneMove.Mode.ADD, false).away, Arrays.asList("FR", "DE", "PL"), "added");
        // The country that this phone has chosen counts more than a list from another one.
        PhoneMove.Snapshot chosen = PhoneMove.parseSettings(PhoneMove.settingsJson(plain).replace("\"country\":null", "\"country\":\"DE\""), Collections.emptyList());
        same(chosen.country, "DE", "the chosen one");
        same(PhoneMove.merge(chosen, arrived, PhoneMove.Mode.ADD, false).away, Collections.singletonList("PL"), "the chosen country stays");
        PhoneMove.Snapshot staleFirstOne = PhoneMove.parseSettings(PhoneMove.settingsJson(plain).replace("\"shield_first\":null", "\"shield_first\":\"DE\""), Collections.emptyList());
        same(PhoneMove.merge(staleFirstOne, arrived, PhoneMove.Mode.ADD, false).away, Arrays.asList("DE", "PL"), "stale shieldFirst in ONE mode does not drop avoided country");
        PhoneMove.Snapshot activeFirstTwo = PhoneMove.parseSettings(PhoneMove.settingsJson(phone(true, false, "TWO", nothing)).replace("\"shield_first\":null", "\"shield_first\":\"DE\""), Collections.emptyList());
        same(PhoneMove.merge(activeFirstTwo, arrived, PhoneMove.Mode.ADD, false).away, Collections.singletonList("PL"), "active shieldFirst in TWO mode drops avoided country");
        for (String bad : new String[]{"[\"Germany\"]", "[1]"})
            refuse(bad.equals("[1]") ? "invalid_json" : "invalid_field", () -> PhoneMove.parseSettings(json.replaceFirst("\"away\":\\[[^\\]]*\\]", "\"away\":" + bad), Collections.emptyList()));
    }

    private static PhoneMove.Snapshot phone(boolean everything, boolean hide, String level, Map<Passing.Who, Passing.Answer> passing) {
        PhoneMove.Snapshot e = PhoneMove.Snapshot.EMPTY;
        return new PhoneMove.Snapshot(e.ownServers, e.manualKeys, null, e.stars, e.bans, null, e.countriesOrder, false, false,
            level, null, true, true, false, everything, hide, true, false, e.sites, e.direct, false, "", "", e.services, e.mustOpen,
            Rotate.OFF, false, false, "", null, "dark", passing);
    }

    /** "No, keep it in the VPN" has to arrive: with "Only blocked ones" the new phone would let it past without a question. */
    private static void answers() {
        Passing.Answer yes = Passing.Answer.YES, no = Passing.Answer.NO, always = Passing.Answer.ALWAYS;
        PhoneMove.Snapshot old = phone(false, false, "ONE", said(no, no, yes));
        String json = PhoneMove.settingsJson(old);
        PhoneMove.Snapshot arrived = PhoneMove.parseSettings(json, Collections.emptyList());
        same(arrived.passing, said(no, no, yes), "answers in the file");
        expect(arrived.hasSettings(), "answers are settings");
        expect(json.contains("\"move\":2"), "an app without this field says that the file is newer");
        expect(PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).contains("\"move\":1"), "a file without answers is read by the earlier app");

        PhoneMove.Snapshot here = phone(true, false, "ONE", said(yes, null, no));
        same(PhoneMove.merge(here, arrived, PhoneMove.Mode.REPLACE, false).passing, said(no, no, yes), "replaced");
        same(PhoneMove.merge(here, phone(true, false, "ONE", said(null, null, null)), PhoneMove.Mode.REPLACE, false).passing,
            Collections.emptyMap(), "replaced by a phone without answers");
        // A file from somebody else may keep more inside, and never lets anything out.
        same(PhoneMove.merge(here, arrived, PhoneMove.Mode.ADD, false).passing, said(no, no, no), "added");
        same(PhoneMove.merge(phone(true, false, "ONE", said(null, null, null)), phone(true, false, "ONE", said(yes, yes, yes)), PhoneMove.Mode.ADD, false).passing,
            Collections.emptyMap(), "no consent comes along");

        // An exception from a strong choice moves only together with that choice.
        PhoneMove.Snapshot sealed = phone(true, false, "SEALED", said(always, null, null));
        same(PhoneMove.merge(here, sealed, PhoneMove.Mode.REPLACE, true).passing, said(always, null, null), "with the level");
        same(PhoneMove.merge(here, sealed, PhoneMove.Mode.REPLACE, false).passing, said(yes, null, null), "without the terms of Cloudflare");
        PhoneMove.Snapshot two = phone(true, false, "TWO", said(always, null, null));
        same(PhoneMove.merge(two, phone(true, true, "ONE", said(null, null, null)), PhoneMove.Mode.ADD, false).passing, said(yes, null, null), "another strong choice came along");

        for (String bad : new String[]{"{\"car\":\"NONE\"}", "{\"car\":\"MAYBE\"}", "{\"car\":true}", "{\"plane\":\"NO\"}", "[]"})
            refuse(bad.equals("[]") ? "invalid_json" : "invalid_field", () -> PhoneMove.parseSettings(json.replaceFirst("\"passing\":\\{[^}]*\\}", "\"passing\":" + bad), Collections.emptyList()));
    }

    private static void refusals() throws Exception {
        SecureRandom random = new SecureRandom();
        PhoneMove.Snapshot sample = sampleSnapshot();
        String password = Handoff.newPassword(random);
        String wrong = Handoff.newPassword(random);
        byte[] packed = PhoneMove.pack(sample, password.toCharArray(), "4.1.0", 1_750_000_000L, random);

        // Wrong password
        refuse("wrong_password", () -> {
            try (Handoff bundle = new Handoff(PhoneMove.channel(packed))) {
                PhoneMove.unpack(bundle, wrong.toCharArray(), 1_750_000_000L);
            }
        });

        // Damaged ZIP / altered byte
        byte[] flipped = packed.clone();
        flipped[flipped.length - 120] ^= 0x01;
        refuse("bundle_damaged", () -> {
            try (Handoff bundle = new Handoff(PhoneMove.channel(flipped))) {
                PhoneMove.unpack(bundle, password.toCharArray(), 1_750_000_000L);
            }
        });

        // Foreign non-ZIP data
        refuse("bundle_damaged", () -> new Handoff(PhoneMove.channel("not a zip".getBytes(StandardCharsets.UTF_8))));

        // Future settings version -> unsupported_version
        String future = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("\"move\":1", "\"move\":4");
        refuse("unsupported_version", () -> PhoneMove.parseSettings(future, Collections.emptyList()));

        // Unknown top-level field
        String extra = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("}", ",\"evil\":true}");
        refuse("invalid_field", () -> PhoneMove.parseSettings(extra, Collections.emptyList()));

        // Duplicate JSON key
        String dup = "{\"move\":1,\"move\":1}";
        refuse("invalid_json", () -> PhoneMove.parseSettings(dup, Collections.emptyList()));

        // Invalid country code
        String badCountry = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("\"country\":null", "\"country\":\"ZZZ\"");
        refuse("invalid_field", () -> PhoneMove.parseSettings(badCountry, Collections.emptyList()));

        // Invalid package name
        String badApp = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("\"apps_outside\":\"\"", "\"apps_outside\":\"../evil\"");
        refuse("invalid_field", () -> PhoneMove.parseSettings(badApp, Collections.emptyList()));

        // Too many apps
        StringBuilder manyApps = new StringBuilder();
        for (int i = 0; i <= VpnRequest.APART; i++) {
            if (i > 0) manyApps.append(',');
            manyApps.append("com.example.a").append(i);
        }
        String tooManyApps = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("\"apps_outside\":\"\"", "\"apps_outside\":\"" + manyApps + "\"");
        refuse("too_large", () -> PhoneMove.parseSettings(tooManyApps, Collections.emptyList()));

        // Invalid ban hex
        String badBan = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("\"bans\":[]", "\"bans\":[\"not-hex\"]");
        refuse("invalid_field", () -> PhoneMove.parseSettings(badBan, Collections.emptyList()));

        // Too many bans
        StringBuilder manyBans = new StringBuilder("[");
        for (int i = 0; i <= PhoneMove.MAX_BANS; i++) {
            if (i > 0) manyBans.append(',');
            manyBans.append(String.format(java.util.Locale.ROOT, "\"%016x\"", i));
        }
        manyBans.append(']');
        String tooManyBans = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("\"bans\":[]", "\"bans\":" + manyBans);
        refuse("too_large", () -> PhoneMove.parseSettings(tooManyBans, Collections.emptyList()));

        // Unencrypted / local / proxy star refused
        OpenNodes.Node local = trojan("Local", "127.0.0.1", 443, "x");
        refuse("invalid_field", () -> new PhoneMove.Star(local, "DE"));

        // Invalid must count (> Must.MOST)
        String tooManyMust = PhoneMove.settingsJson(PhoneMove.Snapshot.EMPTY).replace("\"must\":[]",
            "\"must\":[\"a.example\",\"b.example\",\"c.example\",\"d.example\",\"e.example\"]");
        refuse("too_large", () -> PhoneMove.parseSettings(tooManyMust, Collections.emptyList()));

        // Digit normalization
        char[] persian = "\u06F1\u06F2\u06F3-\u06F4\u06F5".toCharArray();
        same(new String(PhoneMove.normalizeDigits(persian)), "123-45", "normalize digits");
        char[] mixed = "AB12\u06F3".toCharArray();
        same(new String(PhoneMove.normalizeDigits(mixed)), "AB12\u06F3", "mixed unchanged");
    }

    private static void qrSeries() throws Exception {
        SecureRandom random = new SecureRandom();
        PhoneMove.Snapshot compact = new PhoneMove.Snapshot(
            Collections.singletonList(trojan("Home", "home.example.org", 443, "pw")),
            Collections.emptySet(), null,
            Collections.emptyList(), Collections.singletonList("0123456789abcdef"),
            "NL", Countries.Order.SPEED.name(), true, true,
            "ONE", null, true, true, false,
            true, false, true, false,
            Collections.emptyList(), Collections.emptyList(),
            false, "", "", Collections.emptyList(), Collections.emptyList(),
            10, false, false, "", "en", "dark");
        String password = Handoff.newPassword(random);
        byte[] packed = PhoneMove.pack(compact, password.toCharArray(), "4.1.0", 1_750_000_000L, random);
        List<String> codes = PhoneMove.toQr(packed);
        expect(!codes.isEmpty() && codes.size() <= PhoneMove.MAX_QR_CODES, "qr code count: " + codes.size());
        for (String code : codes) expect(code.startsWith("PWQM1/"), "PWQM1 prefix");

        // Out of order + duplicate scan
        List<String> shuffled = new ArrayList<>(codes);
        Collections.reverse(shuffled);
        QrSeries reader = new QrSeries();
        refuse("chunks_missing", reader::join);
        for (int i = 0; i < shuffled.size(); i++) {
            same(reader.add(shuffled.get(i)), QrSeries.Seen.NEW, "new chunk");
            same(reader.add(shuffled.get(i)), QrSeries.Seen.AGAIN, "duplicate chunk");
            if (i < shuffled.size() - 1) expect(!reader.complete(), "incomplete");
        }
        expect(reader.complete(), "complete");
        expect(reader.isMove(), "move series");
        expect(Arrays.equals(reader.join(), packed), "joined bytes match");

        // Half a series refuses to join
        if (codes.size() > 1) {
            QrSeries half = new QrSeries();
            half.add(codes.get(0));
            refuse("chunks_missing", half::join);
        }

        // Mixing PWQ1 and PWQM1 returns OTHER_SERIES
        List<String> v1 = QrSeries.split("{\"pwbpool\":2}".getBytes(StandardCharsets.UTF_8));
        QrSeries mix = new QrSeries();
        same(mix.add(v1.get(0)), QrSeries.Seen.NEW, "v1 accepted");
        expect(!mix.isMove(), "v1 not move");
        same(mix.add(codes.get(0)), QrSeries.Seen.OTHER_SERIES, "mix rejected");

        // PWQ2 and PWQM2 return NEWER_VERSION
        QrSeries newer = new QrSeries();
        same(newer.add("PWQ2/x"), QrSeries.Seen.NEWER_VERSION, "v2 rejected");
        same(newer.add("PWQM2/0123456789abcdef/1/1/00000000/AAAA"), QrSeries.Seen.NEWER_VERSION, "m2 rejected");

        // Oversized payload for QR refused
        byte[] huge = new byte[QrSeries.MAX + 10];
        refuse("too_large_for_qr", () -> PhoneMove.toQr(huge));

        // Large bundle (> MAX_QR_CODES chunks) refused
        byte[] big = new byte[QrSeries.SIZE * (PhoneMove.MAX_QR_CODES + 2)];
        random.nextBytes(big);
        refuse("too_large_for_qr", () -> PhoneMove.toQr(big));
    }

    private static void mergeAndApply() throws Exception {
        OpenNodes.Node existing = trojan("Old", "old.example.org", 443, "a");
        OpenNodes.Node incomingNode = trojan("New", "new.example.org", 443, "b");
        OpenNodes.Node starOld = vless("OldStar", "os.example.org", 443, "33333333-3333-3333-3333-333333333333");
        OpenNodes.Node starNew = vless("NewStar", "ns.example.org", 443, "44444444-4444-4444-4444-444444444444");

        PhoneMove.Snapshot current = new PhoneMove.Snapshot(
            Collections.singletonList(existing), Collections.singleton(existing.key), null,
            Collections.singletonList(new PhoneMove.Star(starOld, "FR")),
            Collections.singletonList("aaaaaaaaaaaaaaaa"),
            "FR", Countries.Order.SPEED.name(), false, true,
            "ONE", null, true, true, false,
            true, false, true, false,
            Collections.singletonList("one.example"), Collections.emptyList(),
            false, "com.example.one", "",
            Collections.singletonList("chatgpt"), Collections.emptyList(),
            Rotate.OFF, false, false, "",
            null, "dark");

        PhoneMove.Snapshot incoming = new PhoneMove.Snapshot(
            Collections.singletonList(incomingNode), Collections.singleton(incomingNode.key), null,
            Collections.singletonList(new PhoneMove.Star(starNew, "DE")),
            Collections.singletonList("bbbbbbbbbbbbbbbb"),
            "DE", Countries.Order.NAME.name(), true, true,
            "SEALED", "NL", false, false, true,
            false, true, false, true,
            Collections.singletonList("two.example"), Collections.singletonList("one.example"),
            true, "com.example.two", "",
            Collections.singletonList("claude"), Collections.singletonList("must.example"),
            30, true, false, "",
            "ru", "light");

        // REPLACE downgrades SEALED to ONE when WARP consent not accepted
        PhoneMove.Snapshot replaced = PhoneMove.merge(current, incoming, PhoneMove.Mode.REPLACE, false);
        same(replaced.ownServers.size(), 1, "replace servers");
        same(replaced.ownServers.get(0).name, "New", "replace server name");
        same(replaced.shieldLevel, "ONE", "sealed downgraded without consent");
        expect(replaced.everything, "hide enforces everything");
        same(replaced.bans, Collections.singletonList("bbbbbbbbbbbbbbbb"), "replace bans");

        // ADD unions lists and preserves current non-default scalars
        PhoneMove.Snapshot added = PhoneMove.merge(current, incoming, PhoneMove.Mode.ADD, true);
        same(added.ownServers.size(), 2, "add servers");
        same(added.stars.size(), 2, "add stars");
        same(added.bans.size(), 2, "add bans");
        same(added.country, "FR", "add keeps current country");
        same(added.countriesOrder, "NAME", "add takes incoming non-default order");
        same(added.shieldLevel, "SEALED", "add keeps sealed when consented");
        same(added.sites, Arrays.asList("one.example", "two.example"), "add unions sites");
        expect(added.direct.isEmpty(), "site in both stays in sites");
        same(added.appsOutside, "com.example.one,com.example.two", "add unions apps");
        same(added.rotateMinutes, 30, "add takes non-default rotate");
        same(added.language, "ru", "add takes incoming language");
        same(added.theme, "light", "add takes incoming theme");

        // What is added agrees to nothing for the person and opens nothing, and the server chosen here stays chosen.
        OpenNodes mine = OpenNodes.EMPTY.add(OpenNodes.own(current.ownServers));
        PhoneMove.Snapshot careful = new PhoneMove.Snapshot(
            current.ownServers, current.manualKeys, null, Collections.emptyList(), Collections.emptyList(),
            null, Countries.Order.SPEED.name(), false, false, "ONE", null, true, true, false,
            true, false, true, false, Collections.emptyList(), Collections.emptyList(), false, "", "",
            Collections.emptyList(), Collections.emptyList(), Rotate.OFF, false, false, "", null, "dark");
        PhoneMove.Snapshot loose = new PhoneMove.Snapshot(
            Collections.singletonList(incomingNode), Collections.singleton(incomingNode.key), null, Collections.emptyList(), Collections.emptyList(),
            null, Countries.Order.SPEED.name(), true, true, "ONE", null, true, false, false,
            false, false, true, false, Collections.emptyList(), Collections.emptyList(), true, "", "com.example.two",
            Collections.emptyList(), Collections.emptyList(), Rotate.OFF, false, true, "", null, "dark");
        PhoneMove.Snapshot safe = PhoneMove.merge(careful, loose, PhoneMove.Mode.ADD, true);
        expect(safe.everything && safe.askOwn && !safe.appsOnly && !safe.torOn, "add opens nothing");
        expect(!safe.strangers && !safe.strangersSet, "the app asks before it uses servers of strangers");
        same(safe.ownServers.size(), 2, "the servers come");
        String key = current.ownServers.get(0).key;
        OpenNodes picked = OpenNodes.restore(mine.save().replaceFirst("\"mode\":\"[A-Z]+\"", "\"mode\":\"PICKED\"").replaceFirst("\"picked\":(null|\"[^\"]*\")", "\"picked\":\"" + key + "\""));
        same(picked.picked, key, "chosen by hand");
        same(PhoneMove.applyToNodes(picked, safe, PhoneMove.Mode.ADD).picked, key, "and still chosen");
        expect(PhoneMove.applyToNodes(picked, safe, PhoneMove.Mode.REPLACE).picked == null, "another phone replaces it");

        // applyToNodes never picks PICKED or SERVICE
        OpenNodes nodes = PhoneMove.applyToNodes(OpenNodes.EMPTY, replaced, PhoneMove.Mode.REPLACE);
        same(nodes.mode, OpenNodes.Mode.AUTO, "mode AUTO with servers");
        expect(nodes.picked == null && nodes.service == null && nodes.strangers.isEmpty(), "no picked/service/strangers");

        OpenNodes emptyNodes = PhoneMove.applyToNodes(nodes, PhoneMove.Snapshot.EMPTY, PhoneMove.Mode.REPLACE);
        same(emptyNodes.mode, OpenNodes.Mode.ALONE, "mode ALONE without servers");

        // applyToFinds replaces / merges and strips banned stars
        Finds replacedFinds = PhoneMove.applyToFinds(Finds.EMPTY.save(), replaced, PhoneMove.Mode.REPLACE);
        expect(replacedFinds.of(starNew.key) != null && replacedFinds.of(starNew.key).star, "star kept on replace");
        expect(replacedFinds.of(starOld.key) == null, "old star removed on replace");

        Finds addedFinds = PhoneMove.applyToFinds(replacedFinds.save(), added, PhoneMove.Mode.ADD);
        expect(addedFinds.of(starNew.key) != null && addedFinds.of(starOld.key) != null, "both stars kept on add");

        List<PhoneMove.Star> extracted = PhoneMove.starsFromFindsJson(addedFinds.save());
        same(extracted.size(), 2, "starsFromFindsJson");

        // Ban removes star in applyToFinds
        PhoneMove.Snapshot bannedStar = new PhoneMove.Snapshot(
            Collections.emptyList(), Collections.emptySet(), null,
            Collections.singletonList(new PhoneMove.Star(starNew, "DE")),
            Collections.singletonList(starNew.key.substring(0, 16)),
            null, Countries.Order.SPEED.name(), false, false,
            "ONE", null, true, true, false,
            true, false, true, false,
            Collections.emptyList(), Collections.emptyList(),
            false, "", "", Collections.emptyList(), Collections.emptyList(),
            Rotate.OFF, false, false, "", null, "dark");
        Finds filtered = PhoneMove.applyToFinds(Finds.EMPTY.save(), bannedStar, PhoneMove.Mode.REPLACE);
        expect(filtered.of(starNew.key) == null, "banned star dropped");
    }

    private static void summaries() throws Exception {
        PhoneMove.Snapshot sample = sampleSnapshot();
        Texts.use("en");
        PhoneMove.Summary en = PhoneMove.Summary.of(sample, false);
        expect(en.needsWarpConsent, "needsWarpConsent");
        expect(en.line().contains("own servers: 2") && en.line().contains("starred: 1") && en.line().contains("settings"),
            "en summary: " + en.line());
        expect(!en.details(sample).isEmpty(), "en details");

        Texts.use("ru");
        PhoneMove.Summary ru = PhoneMove.Summary.of(sample, true);
        expect(!ru.needsWarpConsent, "no warp consent needed when accepted");
        expect(ru.line().contains("своих серверов: 2") && ru.line().contains("звёздочек: 1") && ru.line().contains("настройки"),
            "ru summary: " + ru.line());
        Lang.use(name -> null);
    }

    public static void main(String[] args) throws Exception {
        roundTrip();
        answers();
        countries();
        refusals();
        qrSeries();
        mergeAndApply();
        summaries();
        System.out.println("PhoneMove OK");
    }
}
