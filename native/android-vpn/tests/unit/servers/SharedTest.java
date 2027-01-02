// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

/** What "Share" in a browser or in a chat gives to this app: only the name of a site goes on from there. */
public final class SharedTest {
    private static void same(String text, String site) {
        String found = Incoming.site(text);
        if (!java.util.Objects.equals(found, site)) throw new AssertionError("Expected " + site + " for " + text + ", got " + found);
    }

    public static void main(String[] args) {
        same("https://news.example/2026/12/story?id=77&user=ann#part", "news.example");
        same("A story that nobody can open\nhttps://news.example/story?token=secret", "news.example");
        same("Look (https://www.news.example/a), please.", "www.news.example");
        same("http://news.example", "news.example");
        same("HTTPS://News.Example:8443/x", "news.example");
        same("https://ann:secret@news.example/", "news.example");
        same("https://news.example/a and https://news.example/b", "news.example");     // one site
        same("https://news.example/a and https://shop.example/b", null);               // the person has to choose
        same("news.example", "news.example");
        same("пример.example/", "xn--e1afmkfd.example");
        same("https://пример.example/страница", "xn--e1afmkfd.example");
        same("https://203.0.113.7/x", "203.0.113.7");
        same("https://[2001:db8::7]/x", "2001:db8::7");
        same("just some words. And more", null);
        same("version 3.14", null);
        same("", null);
        same("https://", null);
        same("trojan://x@one.example:443", null);
        same("clash://install-config?url=https://list.example/all&name=Mine", null);    // of another app, and no site
        same("clash://install?https://list.example/all", null);
        same("app://open?a=1&https://list.example/all", null);
        same("hiddify://import/https://list.example/all", null);
        same("Check 'https://news.example'", "news.example");
        same("«https://news.example»", "news.example");
        same("Read [https://news.example]", "news.example");
        same("https://[2001:db8::7]", "2001:db8::7");
        same("https://news.example/go?to=https://shop.example/b", "news.example");
        same("xhttps://news.example/", null);   // the end of another word is no address
        if (OpenNodes.EMPTY.details("", "www.news.example", "").cover("www.news.example").past("www.news.example"))
            throw new AssertionError("cover must override exact www direct entry");
        if (OpenNodes.EMPTY.details("", "news.example", "").cover("www.news.example").past("www.news.example"))
            throw new AssertionError("cover must override bare direct entry for www host");
        if (!OpenNodes.EMPTY.details("", "www.news.example\nother.example", "").cover("www.news.example").past("other.example"))
            throw new AssertionError("cover must keep other direct entries");
        if (Incoming.of("https://news.example/story") != Incoming.SUBSCRIPTION) throw new AssertionError("So the page asks what it is");
        System.out.println("Shared addresses OK");
    }
}
