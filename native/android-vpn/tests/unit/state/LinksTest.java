// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.File;
import java.net.URI;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.Arrays;
import java.util.HashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** The pages of the project in the app: the addresses are the ones of the owner, and every text of the rows exists in every language. */
public final class LinksTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static String read(String path) throws Exception { return new String(Files.readAllBytes(new File(path).toPath()), StandardCharsets.UTF_8); }

    private static void addresses() {
        expect(Links.SITE.equals("https://proxyworkbench.com/"), "Site");
        expect(Links.IPHONE.equals("https://proxyworkbench.com/iphone.html"), "iPhone page");
        expect(Links.BOT.equals("https://t.me/ProxyWorkbenchBot"), "Bot");
        expect(Links.CHANNEL.equals("https://t.me/ProxyWorkbench"), "Channel");
        expect(Links.GITHUB.equals("https://github.com/DavidVoitenko/proxy-workbench"), "GitHub");
        expect(Links.YOUTUBE.equals("https://www.youtube.com/@ProxyWorkbench"), "YouTube");
        expect(Links.TIKTOK.equals("https://www.tiktok.com/@proxyworkbench"), "TikTok");
        expect(Links.INSTAGRAM.equals("https://www.instagram.com/proxyworkbench/"), "Instagram");
        expect(Links.ALL.size() == 7, "Site, bot, channel, YouTube, TikTok, Instagram, GitHub");
        expect(Links.ALL.get(0).address.equals(Links.SITE) && Links.ALL.get(1).address.equals(Links.BOT) && Links.ALL.get(2).address.equals(Links.CHANNEL)
            && Links.ALL.get(3).address.equals(Links.YOUTUBE) && Links.ALL.get(4).address.equals(Links.TIKTOK)
            && Links.ALL.get(5).address.equals(Links.INSTAGRAM) && Links.ALL.get(6).address.equals(Links.GITHUB), "The order of the group");
        Set<String> seen = new HashSet<>();
        for (Links.Link link : Links.ALL) {
            URI uri = URI.create(link.address);
            expect(uri.getScheme().equals("https") && uri.getHost() != null && !link.address.contains(" "), link.address);
            expect(seen.add(link.address), "Twice: " + link.address);
            expect(!link.address.contains("david1799"), "The contact of the author is not a page of the project: " + link.address);
        }
        expect(!Links.CHANNEL.equals(Project.TELEGRAM) && Project.TELEGRAM.equals("https://t.me/david1799"), "The channel does not take the place of the author");
        expect(!Links.BOT.equals(Links.CHANNEL), "The bot and the channel are two things");
        expect(Links.FOR_IPHONE.size() == 2 && Links.FOR_IPHONE.get(0) == Links.BOT_ROW && Links.FOR_IPHONE.get(1) == Links.IPHONE_ROW, "For an iPhone: the bot, then the page");
        expect(Links.CHANNEL_ROW.address.equals(Links.CHANNEL), "The version message leads to the channel");
    }

    /** Every language of the app has a page for an iPhone on the website, and the address is that file. */
    private static void iphone() throws Exception {
        File pages = new File("../../docs/pages");
        expect(pages.isDirectory(), "The pages of the website: " + pages.getAbsolutePath());
        expect(Links.iphone(null).equals(Links.IPHONE) && Links.iphone("xx").equals(Links.IPHONE) && Links.iphone("en").equals(Links.IPHONE), "English and unknown");
        expect(Links.iphone("ru").equals("https://proxyworkbench.com/iphone.ru.html"), "Russian");
        expect(Links.iphone("zh").equals("https://proxyworkbench.com/iphone.zh-CN.html"), "Chinese is zh-CN on the website");
        expect(Links.iphone("in").equals("https://proxyworkbench.com/iphone.id.html"), "Indonesian is id on the website");
        for (String language : Texts.LANGUAGES) {
            String address = Links.iphone(language);
            expect(address.startsWith(Links.SITE + "iphone") && address.endsWith(".html"), address);
            String file = address.substring(Links.SITE.length());
            expect(new File(pages, file).isFile(), "The website has no " + file + " for " + language);
            expect(Links.address(Links.IPHONE_ROW, language).equals(address) && Links.address(Links.BOT_ROW, language).equals(Links.BOT), "The row of " + language);
        }
    }

    private static void texts() throws Exception {
        Map<String, String> english = Texts.load("en");
        Set<String> names = new HashSet<>(Links.TEXTS);
        expect(names.size() == Links.TEXTS.size(), "A name twice");
        for (Links.Link link : Arrays.asList(Links.SITE_ROW, Links.BOT_ROW, Links.CHANNEL_ROW, Links.YOUTUBE_ROW, Links.TIKTOK_ROW, Links.INSTAGRAM_ROW,
                Links.GITHUB_ROW, Links.IPHONE_ROW))
            expect(names.contains(link.title) && names.contains(link.hint), "A text of a row is not in the list: " + link.title);
        for (String name : new String[]{"links_title", "links_iphone", "links_closed", "links_closed_tv", "links_copy"}) expect(names.contains(name), name);
        for (String language : Texts.LANGUAGES) {
            Map<String, String> texts = Texts.load(language);
            for (String name : Links.TEXTS) {
                String text = texts.get(name);
                expect(text != null && !text.trim().isEmpty(), "No text " + name + " in " + language);
                expect(english.containsKey(name), "No English text " + name);
                expect(text.length() <= 120, "Too long for a row: " + language + " " + name);
            }
            // Brands keep their names in every script.
            expect(texts.get("links_youtube").equals("YouTube") && texts.get("links_tiktok").equals("TikTok") && texts.get("links_instagram").equals("Instagram")
                && texts.get("links_github").equals("GitHub"), "Brand names in " + language);
            // The bot and the channel must not be mixed up: their titles and hints are different, and only the bot sets anything up.
            expect(!texts.get("links_bot").equals(texts.get("links_channel")) && !texts.get("links_bot_hint").equals(texts.get("links_channel_hint")), "Bot and channel in " + language);
            expect(!texts.get("links_closed").equals(texts.get("links_closed_tv")), "A television has a code, a phone has none: " + language);
        }
        expect(Texts.LANGUAGES.size() == 24, "24 languages");
        File[] folders = new File("res").listFiles((dir, name) -> name.matches("values(-[a-z]{2})?"));
        expect(folders != null && folders.length == 24, "24 folders res/values*");
        for (File folder : folders) expect(new File(folder, "links.xml").isFile(), "No links.xml in " + folder);
    }

    /** The addresses stand in one place. A screen that writes one of them itself would not follow a change, or a test. */
    private static void code() throws Exception {
        List<String> own = Arrays.asList("proxyworkbench.com/iphone", "t.me/ProxyWorkbench", "youtube.com/@", "tiktok.com/@", "instagram.com/proxyworkbench");
        File[] sources = new File("src").toPath().toFile().listFiles();
        expect(sources != null, "src");
        java.util.ArrayDeque<File> todo = new java.util.ArrayDeque<>(Arrays.asList(sources));
        while (!todo.isEmpty()) {
            File file = todo.pop();
            File[] inside = file.listFiles();
            if (inside != null) { todo.addAll(Arrays.asList(inside)); continue; }
            if (!file.getName().endsWith(".java") || file.getName().equals("Links.java")) continue;
            String text = read(file.getPath());
            for (String address : own) expect(!text.contains(address), "The address " + address + " stands in " + file + ", not in Links");
        }
        String project = read("src/screens/ProjectScreen.java"), link = read("src/screens/LinkScreen.java"), beside = read("src/screens/ShareVpnScreen.java"),
            update = read("src/screens/settings/UpdateScreen.java");
        expect(project.contains("Pages.rows(p, app, p.group(page), Links.ALL)"), "About the project shows the group of pages");
        expect(link.contains("Links.FOR_IPHONE") && beside.contains("Links.FOR_IPHONE"), "Sharing and connecting another device lead to the bot and the page for an iPhone");
        expect(update.contains("Links.CHANNEL_ROW"), "The new version leads to the channel");
        expect(update.contains("ready != null || known != null"), "Only while a new version is known");
        String pages = read("src/screens/Pages.java");
        expect(pages.contains("Intent.ACTION_VIEW") && pages.contains("new AddressScreen(title, address)"), "An ordinary Intent, and the address as text when nothing opens it");
        expect(read("src/screens/AddressScreen.java").contains("Remote.tv(app)"), "A code only on a television");
        expect(!read("AndroidManifest.xml").contains("android.permission.QUERY_ALL_PACKAGES"), "No new permission");
    }

    public static void main(String[] args) throws Exception {
        addresses();
        iphone();
        texts();
        code();
        System.out.println("Links OK: " + Links.ALL.size() + " pages in " + Texts.LANGUAGES.size() + " languages");
    }
}
