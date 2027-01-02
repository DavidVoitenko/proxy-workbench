// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import org.proxyworkbench.vpn.search.AutoWay;

/** Why it did not work and what helps, in words that need no knowledge. */
public final class Trouble {
    public enum Reason {
        NO_NETWORK,         // the phone has no network
        NO_INTERNET,        // there is a network, and nothing answers in it
        SIGN_IN,            // a hotel or a train wants a sign-in on its own page first
        ONLY_APPROVED,      // the network opens only sites from a list
        COUNTRY_SILENT,     // no server of the chosen country works now. Another country is never taken silently
        SERVICES_SILENT,    // no server was found with which all chosen AI services work
        CLOCK,              // the date of the phone is wrong, so no certificate counts and no server passes a test
        SITE_SILENT,        // no server was found through which one wanted site opens
        SERVERS_SILENT,     // the internet works, no server answers
        OWN_SILENT,         // the person's own server does not answer, and nobody has allowed one of a stranger instead
        NO_PAIR,            // two servers in a row are wanted and none were found. The person decides about one
        NO_PAIR_CLOSED,     // the same for somebody who always hides the address, so nobody asks
        AVOIDED,            // servers answer only in countries that the person has left out, or none that is known
        PREVIOUS_SILENT,    // the server from before a change by hand does not answer any more, and the new one goes on
        PAIR_KEPT,          // another pair was looked for in vain, and the one in use goes on
        UNPROVEN,           // the address always has to be hidden, and of no server that answers is that certain
        UNPROVEN_OWN,       // the same about a server of the person, who is asked once
        VISIBLE,            // and with this one sites would see the phone itself
        BLOCKED,            // the internet works, this network closes every way that was tried
        OTHER_VPN,          // another VPN is on
        NOT_ALLOWED,        // Android did not get the permission, or gave no window for it
        CONSENT,            // the way that was asked for needs a yes of the person, and there is none
        ENDED,              // Android or another VPN has ended the connection
        NO_SPACE,           // the choice could not be saved
        DAMAGED,            // what was saved cannot be read
        UNKNOWN;

        /** One sentence about what has happened. */
        public String text() { return Lang.t("trouble_" + name().toLowerCase(Locale.ROOT)); }

        /** The same when only servers of the person were tried. */
        Reason own() { return this == SERVERS_SILENT || this == NO_PAIR || this == COUNTRY_SILENT || this == BLOCKED || this == UNKNOWN ? OWN_SILENT : this; }
    }

    /** A button. Model.take() does what it says. */
    public enum Help {
        RETRY,              // try again
        TRUST,              // use the own server in this network although nobody can compare the addresses
        WAIT,               // or leave everything closed
        DATE,               // the settings of the date, where Android can take it from the network
        SIGN_IN,            // opens that page, past the VPN. The search goes on by itself afterwards
        OTHER_NETWORK,      // Wi-Fi and mobile data, in the small window of Android
        ONE_SERVER,         // for this connection one server is enough
        FASTEST,            // give up the chosen country and take the fastest server of any
        ANY_SERVER,         // give up the chosen AI services and take the fastest server
        OWN_SERVER,         // opens the page "own server"
        ALLOW_OTHERS,       // asks for the consent to servers of other people
        COUNTRIES,          // the page with the countries that are left out
        SETTINGS,           // the VPN page of Android
        RESET,              // asks, and then deletes what cannot be read
        TOR,                // asks whether the Tor network may be used
        WARP;               // asks for the acceptance of the terms of WARP, with a link to them

        public String text() { return Lang.t("help_" + name().toLowerCase(Locale.ROOT)); }
    }

    private static final int MOST = 4; // buttons of one page

    private Trouble() { }

    /** A word of the core as a reason of a search. */
    public static String code(String why) {
        switch (why) {
            case "offline": return "no_internet";
            case "allowed_only": case "clock": case "no_network": case "vpn_is_on": case "consent_required": return why;
            default: return "unclear";
        }
    }

    /**
     * Two more ways that nobody has asked this person about yet, before the last button. `tor` and `warp` are possible here and
     * not allowed so far.
     */
    static List<Help> offered(List<Help> help, Reason reason, boolean tor, boolean warp) {
        boolean usual = reason == Reason.SERVERS_SILENT || reason == Reason.BLOCKED || reason == Reason.UNKNOWN;
        if (reason == Reason.CONSENT && warp) { // the missing yes can be the one to its terms
            List<Help> both = new java.util.ArrayList<>(help);
            both.add(0, Help.WARP);
            return both;
        }
        if (!tor && !warp || !usual && reason != Reason.ONLY_APPROVED) return help;
        List<Help> all = new java.util.ArrayList<>(help);
        int at = 0;
        while (at < all.size() && (all.get(at) == Help.RETRY || all.get(at) == Help.ALLOW_OTHERS)) at++;
        if (warp && usual) all.add(at, Help.WARP);
        if (tor) all.add(usual ? at : all.size(), Help.TOR);
        return all.subList(0, Math.min(MOST, all.size()));
    }

    /** From a reason of AutoWay or a state of Health. */
    public static Reason of(String code) {
        switch (code) {
            case "no_network": case "network_changed": return Reason.NO_NETWORK;
            case "no_internet": return Reason.NO_INTERNET;
            case "sign_in": return Reason.SIGN_IN;
            case "allowed_only": return Reason.ONLY_APPROVED;
            case "clock": return Reason.CLOCK;
            case "country_silent": return Reason.COUNTRY_SILENT;
            case AutoWay.SERVICES: return Reason.SERVICES_SILENT;
            case AutoWay.SITE: return Reason.SITE_SILENT;
            case AutoWay.AWAY: return Reason.AVOIDED;
            case "no_key": case "subscription_unreachable": return Reason.SERVERS_SILENT;
            case AutoWay.UNPROVEN: return Reason.UNPROVEN;
            case "visible": return Reason.VISIBLE;
            case "bypass_fails": return Reason.BLOCKED;
            case "no_pair": return Reason.NO_PAIR;
            case "vpn_is_on": return Reason.OTHER_VPN;
            case "refused": return Reason.NOT_ALLOWED;
            case "stopped": return Reason.ENDED;
            case "consent_required": return Reason.CONSENT;
            case "not_saved": return Reason.NO_SPACE;
            case "unreadable": return Reason.DAMAGED;
            default: return Reason.UNKNOWN;
        }
    }

    /** The big button of a failure. Trying again is of no use before the thing itself is put right. */
    public static Help bright(Reason reason, List<Help> help) {
        switch (reason) {
            case SIGN_IN: return Help.SIGN_IN;
            case CLOCK: return Help.DATE;
            case AVOIDED: return Help.COUNTRIES;
            case NO_NETWORK: case NO_INTERNET: return Help.OTHER_NETWORK;
            case OTHER_VPN: return Help.SETTINGS;
            case DAMAGED: return Help.RESET;                    // it asks before it deletes
            case CONSENT: return help.contains(Help.WARP) ? Help.WARP : help.contains(Help.ALLOW_OTHERS) ? Help.ALLOW_OTHERS : Help.RETRY;
            case ONLY_APPROVED:
            case NOT_ALLOWED: return help.isEmpty() ? Help.RETRY : help.get(0);    // without a window of Android only its settings help
            default: return Help.RETRY;
        }
    }

    /** What stands in sight below it. The sentence asks a question here, so its answers are not behind "Other ways". */
    public static List<Help> answers(Reason reason, List<Help> help) {
        List<Help> shown = new java.util.ArrayList<>();
        for (Help one : help)
            if (reason == Reason.UNPROVEN_OWN || reason == Reason.NO_PAIR && one == Help.ONE_SERVER
                || one == Help.RETRY && bright(reason, help) != Help.RETRY) shown.add(one);
        return shown;
    }

    /** Whether a sign-in page of the network explains this end of a search. */
    static boolean portal(String code) {
        Reason reason = of(code);
        return servers(code) && reason != Reason.OTHER_VPN && reason != Reason.NOT_ALLOWED && reason != Reason.ENDED && reason != Reason.CONSENT && reason != Reason.NO_SPACE
            && reason != Reason.DAMAGED || reason == Reason.NO_INTERNET || reason == Reason.SIGN_IN;
    }

    /** Whether the servers are at fault, and not the network, which no other way would open. */
    public static boolean servers(String code) {
        Reason reason = of(code);
        return reason != Reason.NO_NETWORK && reason != Reason.NO_INTERNET && reason != Reason.SIGN_IN && reason != Reason.CLOCK;
    }

    /** After a wish in vain, while the previous connection goes on. */
    static List<Help> kept(Reason reason) {
        return reason == Reason.PAIR_KEPT ? Collections.singletonList(Help.RETRY) : reason == Reason.SERVICES_SILENT ? Arrays.asList(Help.ANY_SERVER, Help.RETRY)
            : reason == Reason.AVOIDED ? Arrays.asList(Help.COUNTRIES, Help.RETRY) : reason == Reason.PREVIOUS_SILENT ? Collections.emptyList()
            : reason == Reason.SITE_SILENT ? Arrays.asList(Help.OWN_SERVER, Help.RETRY) : Arrays.asList(Help.FASTEST, Help.RETRY);
    }

    /** The person wants to be asked before a server of a stranger. Where such a one can help, this is the first button. */
    static List<Help> asking(Reason reason, List<Help> help) {
        if (reason != Reason.OWN_SILENT && reason != Reason.COUNTRY_SILENT && reason != Reason.SERVICES_SILENT && reason != Reason.SITE_SILENT
            && reason != Reason.ONLY_APPROVED) return help;
        List<Help> all = new java.util.ArrayList<>(help);
        all.remove(Help.ALLOW_OTHERS);
        all.add(0, Help.ALLOW_OTHERS);
        return Collections.unmodifiableList(all.subList(0, Math.min(3, all.size())));
    }

    /**
     * `country`: the person wants one country. `others`: servers of other people are allowed. `locked`: Android has refused
     * before anybody could answer, or for the second time. Where a server can help, one's own is the last way.
     */
    public static List<Help> help(Reason reason, boolean country, boolean others, boolean locked) {
        switch (reason) {
            case NO_NETWORK: case NO_INTERNET: return Arrays.asList(Help.OTHER_NETWORK, Help.RETRY);
            case CLOCK: return Arrays.asList(Help.DATE, Help.RETRY);
            case SIGN_IN: return Arrays.asList(Help.SIGN_IN, Help.RETRY, Help.OTHER_NETWORK);
            case ONLY_APPROVED: return country || !others ? Arrays.asList(country ? Help.FASTEST : Help.ALLOW_OTHERS, Help.OTHER_NETWORK, Help.OWN_SERVER)
                : Arrays.asList(Help.OTHER_NETWORK, Help.OWN_SERVER);
            case COUNTRY_SILENT: return Arrays.asList(Help.FASTEST, Help.RETRY, Help.OWN_SERVER);
            case AVOIDED: return Arrays.asList(Help.COUNTRIES, others ? Help.RETRY : Help.ALLOW_OTHERS, Help.OWN_SERVER);
            case SITE_SILENT: return Arrays.asList(others ? Help.RETRY : Help.ALLOW_OTHERS, Help.OWN_SERVER);
            case SERVICES_SILENT: return others ? Arrays.asList(Help.ANY_SERVER, Help.RETRY, Help.OWN_SERVER) : Arrays.asList(Help.ALLOW_OTHERS, Help.ANY_SERVER, Help.OWN_SERVER);
            // Two servers with another country protect better than one of the wanted country.
            case NO_PAIR: return !others || country ? Arrays.asList(others ? Help.FASTEST : Help.ALLOW_OTHERS, Help.ONE_SERVER, Help.RETRY) : Arrays.asList(Help.ONE_SERVER, Help.RETRY, Help.OTHER_NETWORK);
            case NO_PAIR_CLOSED: return !others || country ? Arrays.asList(others ? Help.FASTEST : Help.ALLOW_OTHERS, Help.RETRY) : Arrays.asList(Help.RETRY, Help.OTHER_NETWORK);
            case UNPROVEN_OWN: return Arrays.asList(Help.TRUST, Help.WAIT);
            case UNPROVEN: case VISIBLE: return others ? Arrays.asList(Help.RETRY, Help.OTHER_NETWORK) : Arrays.asList(Help.ALLOW_OTHERS, Help.RETRY, Help.OTHER_NETWORK);
            case OTHER_VPN: return Arrays.asList(Help.SETTINGS, Help.RETRY);
            case CONSENT: return others ? Collections.singletonList(Help.RETRY) : Arrays.asList(Help.ALLOW_OTHERS, Help.RETRY);
            case NOT_ALLOWED: return locked ? Arrays.asList(Help.SETTINGS, Help.RETRY) : Arrays.asList(Help.RETRY, Help.SETTINGS);
            case PAIR_KEPT: case PREVIOUS_SILENT: case ENDED: case NO_SPACE: return Collections.singletonList(Help.RETRY);
            case DAMAGED: return Collections.singletonList(Help.RESET);
            default: return others ? Arrays.asList(Help.RETRY, Help.OTHER_NETWORK, Help.OWN_SERVER) : Arrays.asList(Help.ALLOW_OTHERS, Help.RETRY, Help.OWN_SERVER);
        }
    }
}
