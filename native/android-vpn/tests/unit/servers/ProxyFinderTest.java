// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Texts;

/** What the page of free proxies keeps, asks the core for and hands over. No network. */
public final class ProxyFinderTest {
    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual))) throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private static String row(String kind, String address, String country, String exit, int ms) {
        return "{\"kind\":\"" + kind + "\",\"address\":\"" + address + "\",\"country\":\"" + country + "\",\"exit\":\"" + exit + "\",\"ms\":" + ms + "}";
    }

    private static Map<String, Object> news(int checked, String dead, String... rows) {
        return Json.read("{\"lists\":3,\"addresses\":900,\"checked\":" + checked + ",\"found\":[" + String.join(",", rows) + "],\"dead\":[" + dead + "]}");
    }

    private static List<String> addresses(ProxyFinder finder) {
        List<String> result = new ArrayList<>();
        for (ProxyFinder.Proxy proxy : finder.shown()) result.add(proxy.address);
        return result;
    }

    private static void lists(String catalog) {
        Map<String, Object> task = new ProxyFinder().search(catalog, false, 0);
        List<?> lists = Json.list(task, "Lists");
        same(lists.size(), 14);
        Map<String, Object> first = Json.object(lists.get(0));
        same(Json.string(first, "Kind"), "");
        same(Json.strings(first, "Addresses"), Arrays.asList(
            "https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt",
            "https://raw.githack.com/DavidVoitenko/proxy-workbench/servers/proxies.txt",
            "https://cdn.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt",
            "https://fastly.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt",
            "https://gcore.jsdelivr.net/gh/DavidVoitenko/proxy-workbench@servers/proxies.txt"));
        for (Object item : lists) {
            Map<String, Object> list = Json.object(item);
            if (!Arrays.asList("", "http", "socks5").contains(Json.string(list, "Kind"))) throw new AssertionError(list);
            for (String address : Json.strings(list, "Addresses")) if (!address.startsWith("https://")) throw new AssertionError(address);
        }
        same(task.get("Country") + "|" + task.get("Kind") + "|" + task.get("Skip") + "|" + task.get("Want") + "|" + task.get("Only"), "||[]|30|false");
        List<String> pages = ProxyFinder.homepages(catalog);
        same(pages.get(0), "github.com/DavidVoitenko/proxy-workbench");
        for (String page : pages) if (page.contains("://") || page.isEmpty()) throw new AssertionError(page);
        // A catalog that already includes proxy-workbench-fresh does not produce a duplicate entry.
        String withFresh = "{\"schema\":1,\"lists\":[{\"id\":\"proxy-workbench-fresh\",\"homepage\":\"https://github.com/DavidVoitenko/proxy-workbench\",\"kind\":\"\",\"addresses\":[\"https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/proxies.txt\"]},{\"id\":\"one\",\"homepage\":\"https://example.com\",\"kind\":\"http\",\"addresses\":[\"https://example.com/list.txt\"]}]}";
        same(Json.list(new ProxyFinder().search(withFresh, false, 0), "Lists").size(), 2);
        same(ProxyFinder.homepages(withFresh).size(), 2);
    }

    private static void search(String catalog) {
        ProxyFinder finder = new ProxyFinder();
        finder.search(catalog, false, 1000);
        same(finder.hear(news(40, "\"203.0.113.9:80\"", row("http", "203.0.113.1:80", "NL", "203.0.113.1", 900), row("socks5", "203.0.113.2:1080", "", "", 300)), 2000).size(), 2);
        // Another door to an address that is already in the list is no other proxy. One without a known address may be.
        same(finder.hear(news(80, "", row("http", "203.0.113.3:80", "NL", "203.0.113.1", 100), row("http", "203.0.113.4:80", "JP", "2001:db8::1", 2100),
            row("http", "203.0.113.5:80", "", "", 700)), 3000).size(), 2);
        same(finder.lists + " " + finder.addresses + " " + finder.checked, "3 900 80");
        same(addresses(finder), "[203.0.113.1:80, 203.0.113.2:1080, 203.0.113.4:80, 203.0.113.5:80]"); // nothing moves while it grows
        finder.sort();
        same(addresses(finder), "[203.0.113.2:1080, 203.0.113.5:80, 203.0.113.1:80, 203.0.113.4:80]");
        same(finder.places(), "{JP=1, NL=1}");
        same(finder.text(), "socks5://203.0.113.2:1080\nhttp://203.0.113.5:80\nhttp://203.0.113.1:80\nhttp://203.0.113.4:80\n");
        finder.country = "NL";
        same(addresses(finder), "[203.0.113.1:80]");
        finder.kind = "socks5";
        same(addresses(finder) + "" + finder.places(), "[]{}");
        if (finder.others(finder.places().keySet()).size() < 200 || finder.others(Arrays.asList("NL")).contains("NL")) throw new AssertionError("Countries");
        // "Find more" goes on behind everything that was asked, and keeps what works.
        Map<String, Object> task = finder.search(catalog, true, 4000);
        same(task.get("Skip"), "[203.0.113.9:80, 203.0.113.3:80, 203.0.113.2:1080, 203.0.113.5:80, 203.0.113.1:80, 203.0.113.4:80]");
        same(task.get("Country") + "|" + task.get("Kind") + "|" + task.get("Only"), "NL|socks5|true");
        // In a network without internet nothing answers. That says nothing about the proxies, so they are asked again.
        ProxyFinder lost = new ProxyFinder();
        lost.search(catalog, false, 1000);
        lost.hear(news(2, "\"203.0.113.9:80\"", row("http", "203.0.113.1:80", "NL", "203.0.113.1", 900)), 2000);
        lost.search(catalog, false, 3000);
        lost.hear(news(40, "\"203.0.113.7:80\",\"203.0.113.8:80\""), 4000);
        same(lost.search(catalog, false, 5000).get("Skip"), "[203.0.113.9:80, 203.0.113.1:80]");
        // One that has fallen silent is told and not copied.
        finder.country = null;
        finder.kind = "";
        finder.found.get(0).read(null);
        finder.sort();
        same(addresses(finder).get(3), "203.0.113.2:1080");
        same(finder.text().contains("203.0.113.2"), false);
        same(ProxyFinder.working(finder.shown()) + " of " + finder.shown().size(), "3 of 4");
        // Later everything begins anew.
        same(finder.fresh(4000 + ProxyFinder.FRESH_MS - 1) + " " + finder.fresh(4000 + ProxyFinder.FRESH_MS), "true false");
        same(finder.search(catalog, false, 4000 + ProxyFinder.FRESH_MS).get("Skip"), "[]");
        same(finder.found, "[]");
        // Bounds on found, silent and dead sets.
        ProxyFinder capped = new ProxyFinder();
        capped.search(catalog, false, 10_000);
        StringBuilder deadJson = new StringBuilder();
        for (int i = 0; i < ProxyFinder.MAX_DEAD + 50; i++) {
            if (i > 0) deadJson.append(',');
            deadJson.append("\"198.51.100.").append(i % 250).append(':').append(1000 + i).append('"');
        }
        StringBuilder foundJson = new StringBuilder();
        for (int i = 0; i < ProxyFinder.MAX_FOUND + 20; i++) {
            if (i > 0) foundJson.append(',');
            foundJson.append(row("http", "203.0.113." + (i % 250) + ":" + (2000 + i), "NL", "", 100 + i));
        }
        capped.hear(Json.read("{\"lists\":1,\"addresses\":3000,\"checked\":3000,\"found\":[" + foundJson + "],\"dead\":[" + deadJson + "]}"), 11_000);
        same(capped.found.size(), ProxyFinder.MAX_FOUND);
        int skipSize = Json.list(capped.search(catalog, false, 12_000), "Skip").size();
        if (skipSize > ProxyFinder.MAX_SILENT + ProxyFinder.MAX_FOUND) throw new AssertionError("Skip unbounded: " + skipSize);
    }

    /** The page hands a proxy over as a line that the reader of sellers' proxies takes for exactly one server. */
    private static void handover() throws Exception {
        for (String[] text : new String[][]{{"http", "203.0.113.7:3128", "NL"}, {"http", "203.0.113.7:80", ""}, {"socks5", "203.0.113.7:1080", "JP"}}) {
            ProxyFinder.Proxy proxy = new ProxyFinder.Proxy(Json.read(row(text[0], text[1], text[2], "", 840)));
            same(Incoming.of(proxy.named()), Incoming.KEYS);
            OpenNodes.Import list = OpenNodes.parse(proxy.named());
            same(list.nodes.size() + " " + list.skipped + " " + list.strangers.size() + " " + list.second.size(), "1 0 0 0");
            OpenNodes.Node node = list.nodes.get(0);
            Map<String, Object> raw = node.outbound();
            same(raw.get("type") + "://" + raw.get("server") + ":" + raw.get("port"), proxy.url());
            same(Flag.code(node.name), text[2].isEmpty() ? null : text[2]);
        }
        // Beside the person's own servers its name says in every language that it is a stranger's, and names no country itself.
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            for (String country : new String[]{"NL", ""}) {
                ProxyFinder.Proxy proxy = new ProxyFinder.Proxy(Json.read(row("socks5", "203.0.113.7:1080", country, "", 840)));
                OpenNodes list = OpenNodes.EMPTY.add(OpenNodes.parse(proxy.named()));
                same(list.nodes.size() + " " + Flag.code(list.nodes.get(0).name), "1 " + (country.isEmpty() ? null : country));
                same(Flag.plain(list.nodes.get(0).name), Lang.t("key_public") + " · 203.0.113.7:1080");
            }
        }
        Texts.use("en");
        ProxyFinder.Proxy proxy = new ProxyFinder.Proxy(Json.read(row("http", "203.0.113.7:3128", "XX", "", 840)));
        same(proxy.country, null); // no country has this code
        for (String[] pair : new String[][]{{"en", "0.8\u00A0s"}, {"ru", "0,8\u00A0с"}}) {
            Texts.use(pair[0]);
            same(proxy.pace(), pair[1]);
        }
        same(ProxyFinder.again(proxy, true), "{Check=http://203.0.113.7:3128, Only=true}");
        same(ProxyFinder.End.of(Json.read("{\"why\":\"no_lists\"}")) + " " + ProxyFinder.End.of(Json.read("{\"why\":\"something new\"}")), "NO_LISTS ALL");
    }

    public static void main(String[] args) throws Exception {
        Texts.use("en");
        String catalog = new String(Files.readAllBytes(Paths.get(System.getenv("PWB_PROXY_LISTS"))), StandardCharsets.UTF_8);
        lists(catalog);
        search(catalog);
        handover();
        System.out.println("Free proxies OK");
    }
}
