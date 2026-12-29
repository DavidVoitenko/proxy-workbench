// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;

/**
 * The pages of the project outside of GitHub: the website, the bot and the channel in Telegram, the videos. The screens show
 * them as rows, and a tap hands the address to Android. Nothing here opens or fetches anything. The Telegram of the author
 * (Project.TELEGRAM) is a contact and stays apart from these.
 */
public final class Links {
    public static final String SITE = "https://proxyworkbench.com/";
    public static final String BOT = "https://t.me/ProxyWorkbenchBot", CHANNEL = "https://t.me/ProxyWorkbench";
    public static final String YOUTUBE = "https://www.youtube.com/@ProxyWorkbench", TIKTOK = "https://www.tiktok.com/@proxyworkbench",
        INSTAGRAM = "https://www.instagram.com/proxyworkbench/";
    public static final String GITHUB = Project.PAGE;
    /** The page about the VPN on an iPhone has one file for each language of the site. English has none in its name. */
    public static final String IPHONE = SITE + "iphone.html";

    /** One row: the names of its texts, the icon of res/drawable (without line_) and the address. */
    public static final class Link {
        public final String title, hint, icon, address;

        Link(String title, String hint, String icon, String address) {
            this.title = title;
            this.hint = hint;
            this.icon = icon;
            this.address = address;
        }
    }

    public static final Link SITE_ROW = new Link("links_site", "links_site_hint", "globe", SITE);
    public static final Link BOT_ROW = new Link("links_bot", "links_bot_hint", "spark", BOT);
    public static final Link CHANNEL_ROW = new Link("links_channel", "links_channel_hint", "inbox", CHANNEL);
    public static final Link YOUTUBE_ROW = new Link("links_youtube", "links_video_hint", "play", YOUTUBE);
    public static final Link TIKTOK_ROW = new Link("links_tiktok", "links_short_hint", "play", TIKTOK);
    public static final Link INSTAGRAM_ROW = new Link("links_instagram", "links_short_hint", "picture", INSTAGRAM);
    public static final Link GITHUB_ROW = new Link("links_github", "links_github_hint", "link", GITHUB);
    /** The address of this row follows the language, see iphone(). */
    public static final Link IPHONE_ROW = new Link("links_iphone_page", "links_iphone_page_hint", "phone", IPHONE);

    /** The group of the page About the project. */
    public static final List<Link> ALL = Collections.unmodifiableList(Arrays.asList(SITE_ROW, BOT_ROW, CHANNEL_ROW, YOUTUBE_ROW, TIKTOK_ROW,
        INSTAGRAM_ROW, GITHUB_ROW));

    /** Where a person with an iPhone is led: the bot, or the page of the website in his language. */
    public static final List<Link> FOR_IPHONE = Collections.unmodifiableList(Arrays.asList(BOT_ROW, IPHONE_ROW));

    /** Every name of a text that these rows and their screens use. */
    public static final List<String> TEXTS = Collections.unmodifiableList(Arrays.asList("links_title", "links_site", "links_site_hint", "links_bot",
        "links_bot_hint", "links_channel", "links_channel_hint", "links_youtube", "links_tiktok", "links_instagram", "links_video_hint",
        "links_short_hint", "links_github", "links_github_hint", "links_iphone", "links_iphone_page", "links_iphone_page_hint", "links_closed",
        "links_closed_tv", "links_copy"));

    /** The folders of res/values-xx that name a language of the website with another code. */
    private static final List<String> KNOWN = Arrays.asList("ru", "uk", "de", "es", "fr", "it", "ja", "ko", "pl", "pt", "tr", "ar", "fa", "ur", "hi", "bn",
        "vi", "kk", "uz", "az", "my");

    private Links() { }

    /** `code` is the language of the app, as language_code says it. Unknown ones get the English page. */
    public static String iphone(String code) {
        if (code == null) return IPHONE;
        if (code.equals("zh")) return SITE + "iphone.zh-CN.html";
        if (code.equals("in")) return SITE + "iphone.id.html";
        return KNOWN.contains(code) ? SITE + "iphone." + code + ".html" : IPHONE;
    }

    /** The address that a row leads to in this language. */
    public static String address(Link link, String language) { return link == IPHONE_ROW ? iphone(language) : link.address; }
}
