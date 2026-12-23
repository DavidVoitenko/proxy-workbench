// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.TreeSet;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.servers.Flag;

/**
 * What the picture of a result says, and the text beside it. It takes measured numbers and nothing else: no address, no
 * provider, no name of a server or of a site. The computer has the same picture, ui/result-card.js. No Android here.
 */
public final class ResultCard {
    /** A pane with a sign, or with the flags of `countries` where the sign is empty. */
    public static final class Fact {
        public final String sign, text;

        private Fact(String sign, String text) {
            this.sign = sign;
            this.text = text;
        }
    }

    public static final String PROJECT = "https://github.com/DavidVoitenko/proxy-workbench";
    private static final int MOST = 4;
    /** Nobody shows two proxies. */
    public static final int FEW = 3;

    public final boolean vpn;
    public final float part;                   // of the round scale, negative for a closed ring
    public final List<String> countries;       // two letters each, in order
    private final double amount;        // megabits per second, or proxies
    private final long time;            // delay or length of the search, ms, or 0
    private final boolean clean, hidden, free;

    private ResultCard(boolean vpn, double amount, float part, long time, Collection<String> codes, boolean clean, boolean hidden, boolean free) {
        this.vpn = vpn;
        this.amount = amount;
        this.part = part;
        this.time = time;
        this.clean = clean;
        this.hidden = hidden;
        this.free = free;
        TreeSet<String> known = new TreeSet<>();
        for (String code : codes) if (code != null && Flag.country(code)) known.add(code);
        countries = new ArrayList<>(known);
    }

    /**
     * Of a connection: megabits per second, their part of the round scale, milliseconds or 0. `country` is that of the server
     * and null unless it was seen that the server hides the person: the other one would be the place of the person.
     */
    public static ResultCard line(double down, float part, int delay, String country, boolean clean, boolean hidden, boolean free) {
        return new ResultCard(true, down, Math.max(0, part), delay, Collections.singletonList(country), clean, hidden, free);
    }

    /** Of a search. `codes` has one entry for each proxy, null where nobody knows. With many of these no country is named. */
    public static ResultCard proxies(int count, long millis, Collection<String> codes) {
        int known = 0;
        for (String code : codes) if (code != null && Flag.country(code)) known++;
        return new ResultCard(false, count, -1, millis, known * 10 < count * 9 ? Collections.emptyList() : codes, false, false, true);
    }

    /** The words beside the picture say "right now", so a result is good for one for ten minutes. The app keeps it much longer. */
    public static boolean fresh(long at, long now) { return now - at < 600_000; }

    // ---- The words, in the language of this moment ----

    /** Above the number, or empty. */
    public String top() { return vpn ? "" : Lang.t("card_working"); }

    public String value() { return vpn ? digits(amount) : Lang.number((long) amount); }

    /** Below the number, or empty. The time is never shorter than it was. */
    public String unit() {
        if (vpn) return Lang.t("rate_mbit", "").trim();
        return time <= 0 ? "" : time < 120_000 ? Lang.t("card_seconds", (int) Math.ceil(time / 1000.0)) : Lang.t("card_minutes", (int) Math.ceil(time / 60_000.0));
    }

    private String headline() {
        if (vpn) return Lang.t("rate_mbit", value());
        return Lang.t("card_found", (long) amount) + (time <= 0 ? "" : " " + unit());
    }

    private static String digits(double megabits) {
        String code = Lang.t("language_code");
        Locale words = code.equals("ar") ? Locale.ROOT : Locale.forLanguageTag(code); // as in Rate
        return Lang.number(String.format(words, megabits >= 9.95 ? "%.0f" : "%.1f", megabits));
    }

    /** At most four, the country first. `shown`: the person has nothing against the country. */
    public List<Fact> facts(boolean shown) {
        List<Fact> all = new ArrayList<>();
        if (shown && !countries.isEmpty()) all.add(new Fact("", countries.size() == 1 ? Countries.name(countries.get(0)) : Lang.t("card_countries", countries.size())));
        if (clean) all.add(new Fact("shield", Lang.t("card_clean")));
        if (hidden) all.add(new Fact("lock", Lang.t("card_hidden")));
        if (free) all.add(new Fact("check", Lang.t("card_free")));
        if (vpn && time > 0) all.add(new Fact("bolt", Lang.t("ms", time)));
        return all.subList(0, Math.min(MOST, all.size()));
    }

    /** The text beside the picture, with the link. */
    public String text(boolean shown) {
        StringBuilder line = new StringBuilder(headline());
        String code = Lang.t("language_code");
        for (Fact fact : facts(shown)) // the name of a country keeps its capital letter
            line.append(" · ").append(fact.sign.isEmpty() && countries.size() == 1 ? fact.text : fact.text.toLowerCase(Locale.forLanguageTag(code)));
        return (vpn ? Lang.t("card_mine", line) : line.toString()) + "\n" + Lang.t("card_about") + "\n" + PROJECT;
    }
}
