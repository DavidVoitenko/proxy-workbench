// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.servers.OpenNodes;

/** Unit tests for SessionSummary, Polish, and ServiceFace. No Android dependencies. */
public final class PolishTest {
    private static void expect(boolean ok, Object message) {
        if (!ok) throw new AssertionError(String.valueOf(message));
    }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) {
            throw new AssertionError("Expected [" + expected + "] got [" + actual + "]");
        }
    }

    private static void sessionSummary() throws Exception {
        SessionSummary.Tracker tracker = new SessionSummary.Tracker();
        expect(tracker.current() == null, "initially empty");
        expect(tracker.disconnected(5_000L, 1_000L) == null, "disconnect when inactive");

        // Sub-second connection yields no summary.
        tracker.connected("DE", 1_000L, 100L);
        expect(tracker.disconnected(1_500L, 500L) == null, "too short");
        expect(tracker.current() == null, "cleared after short session");

        // Full session with country and volume.
        tracker.connected(null, 10_000L, 5_000L);
        tracker.connected("DE", 11_000L, 9_000L); // country arrives later, start stays 10s/5KB
        SessionSummary.Summary ended = tracker.disconnected(10_000L + 42L * 60_000L, 5_000L + 310L * 1024L * 1024L);
        expect(ended != null && "DE".equals(ended.country), "country kept");
        same(ended.durationMs, 42L * 60_000L);
        same(ended.bytes, 310L * 1024L * 1024L);

        Texts.use("ru");
        same(SessionSummary.text(ended), "Вы были: Германия, 42 минуты, 310\u00A0МБ");
        same(SessionSummary.actionText(ended), "Подключиться туда снова");
        same(SessionSummary.duration(10_000L), "меньше минуты");
        same(SessionSummary.duration(60_000L), "1 минута");
        same(SessionSummary.duration(2 * 60_000L), "2 минуты");
        same(SessionSummary.duration(4 * 60_000L), "4 минуты");
        same(SessionSummary.duration(5 * 60_000L), "5 минут");
        same(SessionSummary.duration(11 * 60_000L), "11 минут");
        same(SessionSummary.duration(21 * 60_000L), "21 минута");
        same(SessionSummary.duration(60 * 60_000L), "1 час");
        same(SessionSummary.duration(75 * 60_000L), "1 час 15 минут");
        same(SessionSummary.duration(3 * 60 * 60_000L), "3 часа");
        same(SessionSummary.duration(5 * 60 * 60_000L), "5 часов");
        same(SessionSummary.volume(0L), "");
        same(SessionSummary.volume(-1L), "");
        same(SessionSummary.volume(2L * 1024L * 1024L * 1024L), "2,0\u00A0ГБ");
        same(SessionSummary.volume(12L * 1024L * 1024L * 1024L), "12\u00A0ГБ");

        Texts.use("en");
        same(SessionSummary.text(ended), "You were in Germany for 42 minutes, 310\u00A0MB");
        same(SessionSummary.actionText(ended), "Connect there again");
        same(SessionSummary.duration(10_000L), "under a minute");
        same(SessionSummary.duration(60_000L), "1 minute");
        same(SessionSummary.duration(2 * 60_000L), "2 minutes");
        same(SessionSummary.duration(60 * 60_000L), "1 hour");
        same(SessionSummary.duration(125 * 60_000L), "2 hours 5 minutes");
        same(SessionSummary.text(new SessionSummary.Summary(null, 5 * 60_000L, -1L)), "Connected for 5 minutes");
        same(SessionSummary.actionText(new SessionSummary.Summary(null, 5 * 60_000L, -1L)), "Connect again");
        same(SessionSummary.text(new SessionSummary.Summary("DE", 5 * 60_000L, -1L)), "You were in Germany for 5 minutes");
        same(SessionSummary.text(new SessionSummary.Summary(null, 5 * 60_000L, 12L * 1024L * 1024L)), "Connected for 5 minutes, 12\u00A0MB");

        // Abort and clear leave no summary.
        tracker.clear();
        expect(tracker.current() == null, "cleared");
        tracker.connected("NL", 0L, 0L);
        tracker.abort();
        expect(tracker.current() == null, "aborted");
        expect(tracker.disconnected(90_000L, 5_000L) == null, "disconnect after abort");

        // Persian digits check.
        Texts.use("fa");
        String faMin = SessionSummary.plural(42, "polish_min_one", "polish_min_few", "polish_min_many");
        expect(faMin.contains("۴۲") || faMin.startsWith("polish_"), "persian digits or untranslated key");
    }

    private static void polishHelpers() {
        Countries.Country us = new Countries.Country("US", 2, 10, false, 120, false);
        Countries.Country de = new Countries.Country("DE", 1, 5, false, 240, true);
        Countries.Country jp = new Countries.Country("JP", 1, 8, false, 450, false);
        List<Countries.Country> original = Arrays.asList(us, de, jp);

        List<Countries.Country> ordered = Polish.orderCountries(original, "JP");
        same(ordered.get(0).code, "JP");
        same(ordered.get(1).code, "US");
        same(ordered.get(2).code, "DE");
        same(original.get(0).code, "US"); // input untouched

        List<Countries.Country> untouched = Polish.orderCountries(original, null);
        same(untouched.get(0).code, "US");
        List<Countries.Country> missing = Polish.orderCountries(original, "ZZ");
        same(missing.get(0).code, "US");
        expect(Polish.orderCountries(Collections.emptyList(), "DE").isEmpty(), "empty countries");

        boolean immutable = false;
        try { ordered.add(us); } catch (UnsupportedOperationException expected) { immutable = true; }
        expect(immutable, "orderCountries returns unmodifiable list");

        Finds finds = Finds.restore("{\"found\":["
            + "{\"node\":{\"type\":\"trojan\",\"name\":\"one\",\"server\":\"h1.example.org\",\"port\":443,\"password\":\"a\"},\"country\":\"DE\",\"ms\":100,\"at\":10,\"star\":false},"
            + "{\"node\":{\"type\":\"trojan\",\"name\":\"two\",\"server\":\"h2.example.org\",\"port\":443,\"password\":\"b\"},\"country\":\"DE\",\"ms\":150,\"at\":10,\"star\":false},"
            + "{\"node\":{\"type\":\"trojan\",\"name\":\"three\",\"server\":\"h3.example.org\",\"port\":443,\"password\":\"c\"},\"country\":\"DE\",\"ms\":200,\"at\":10,\"star\":false}"
            + "]}");
        List<Finds.Found> servers = finds.in("DE", 10);
        same(servers.size(), 3);
        String targetKey = servers.get(2).node.key;
        List<Finds.Found> reordered = Polish.orderServers(servers, targetKey);
        same(reordered.get(0).node.key, targetKey);
        same(reordered.get(1).node.key, servers.get(0).node.key);
        same(reordered.get(2).node.key, servers.get(1).node.key);

        same(Polish.signalBars(Countries.Speed.FAST), 4);
        same(Polish.signalBars(Countries.Speed.NORMAL), 3);
        same(Polish.signalBars(Countries.Speed.SLOW), 1);
        same(Polish.signalBars(Countries.Speed.UNKNOWN), 0);
        same(Polish.signalBars(null), 0);

        expect(Polish.showQuietScene(220, 800, 1.0f, false, false), "tall phone shows quiet scene");
        expect(!Polish.showQuietScene(169, 800, 1.0f, false, false), "insufficient space hides scene");
        expect(!Polish.showQuietScene(240, 660, 1.0f, false, false), "low screen hides scene");
        expect(!Polish.showQuietScene(240, 800, 1.5f, false, false), "big font hides scene");
        expect(!Polish.showQuietScene(240, 800, 1.0f, true, false), "TV hides scene");
        expect(!Polish.showQuietScene(240, 800, 1.0f, false, true), "keyboard hides scene");

        same(Polish.quietArt("SupportScreen"), "welcome");
        same(Polish.quietArt("WhyScreen"), "open");
        same(Polish.quietArt("ProxiesScreen"), "server");
        same(Polish.quietArt("ShieldScreen"), "server");
        same(Polish.quietArt("CountryScreen"), "empty");
        same(Polish.quietArt("NoKeyScreen"), "gift");
        expect(Polish.quietArt("HomeScreen") == null, "Home excluded");
        expect(Polish.quietArt("CountriesScreen") == null, "Countries excluded");
        expect(Polish.quietArt("MoreScreen") == null, "More excluded");
        expect(Polish.quietArt("OpensScreen") == null, "Opens excluded");
        expect(Polish.quietArt("ServicesScreen") == null, "Services excluded");
    }

    private static void serviceFace() throws Exception {
        String[] usualAndAi = {
            "youtube.com", "instagram.com", "tiktok.com", "facebook.com", "x.com",
            "web.telegram.org", "web.whatsapp.com", "discord.com",
            "chatgpt", "claude", "gemini", "copilot", "grok",
            "perplexity", "deepseek", "midjourney", "mistral", "games"
        };
        for (String id : usualAndAi) {
            ServiceFace.Sign sign = ServiceFace.Sign.of(id);
            expect(sign.id != null, "known sign for " + id);
            // Everybody knows these services by their signs. A letter stands only for a site that the app does not know.
            expect(id.equals("games") || sign.drawable != null && new java.io.File("res/drawable/" + sign.drawable + ".xml").isFile(), "a sign of its own: " + id);
        }
        ServiceFace.Sign unknown = ServiceFace.Sign.of("https://www.example.org/test");
        expect(unknown.id == null && "E".equals(unknown.glyph), "unknown fallback monogram");

        same(ServiceFace.badge(Services.Answer.WORKS, false), ServiceFace.Badge.OPENED);
        same(ServiceFace.badge(Services.Answer.HUMAN, false), ServiceFace.Badge.SLOW);
        same(ServiceFace.badge(Services.Answer.COUNTRY, false), ServiceFace.Badge.CLOSED);
        same(ServiceFace.badge(Services.Answer.REFUSED, false), ServiceFace.Badge.CLOSED);
        same(ServiceFace.badge(Services.Answer.SILENT, false), ServiceFace.Badge.CLOSED);
        same(ServiceFace.badge(null, true), ServiceFace.Badge.CHECKING);
        same(ServiceFace.badge(null, false), ServiceFace.Badge.NOT_CHECKED);

        same(ServiceFace.badgeForCalls(Calls.Level.GOOD, false), ServiceFace.Badge.OPENED);
        same(ServiceFace.badgeForCalls(Calls.Level.CALLS, false), ServiceFace.Badge.OPENED);
        same(ServiceFace.badgeForCalls(Calls.Level.SLOW, false), ServiceFace.Badge.SLOW);
        same(ServiceFace.badgeForCalls(Calls.Level.NONE, false), ServiceFace.Badge.CLOSED);
        same(ServiceFace.badgeForCalls(null, true), ServiceFace.Badge.CHECKING);
        same(ServiceFace.badgeForCalls(null, false), ServiceFace.Badge.NOT_CHECKED);

        same(ServiceFace.badgeForSite(true, ""), ServiceFace.Badge.OPENED);
        same(ServiceFace.badgeForSite(false, "site_rate_limited"), ServiceFace.Badge.SLOW);
        same(ServiceFace.badgeForSite(false, "unknown"), ServiceFace.Badge.SLOW);
        same(ServiceFace.badgeForSite(false, "blocked"), ServiceFace.Badge.CLOSED);

        Texts.use("ru");
        same(ServiceFace.statusText(null, true), "Проверяем");
        expect(!ServiceFace.statusText(null, true).contains("\u2026"), "no ellipsis checking text");
        same(new ServiceFace.Summary(6, 8, 8, false).text(), "Открываются 6 из 8");
        same(new ServiceFace.Summary(0, 0, 8, true).text(), "Проверяем");
        same(new ServiceFace.Summary(0, 0, 8, false).text(), "");

        Texts.use("en");
        same(ServiceFace.statusText(null, true), "Checking");
        same(new ServiceFace.Summary(6, 8, 8, false).text(), "6 of 8 open");
        same(new ServiceFace.Summary(0, 0, 8, true).text(), "Checking");
    }

    public static void main(String[] args) throws Exception {
        sessionSummary();
        polishHelpers();
        serviceFace();
        System.out.println("Polish OK");
    }
}
