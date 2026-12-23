// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.util.Arrays;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.state.Lang;

/**
 * What engine/clean.go has found out about the address of a connection. Facts and the number of services behind
 * them, never a score. No Android here.
 */
public final class AddressCheck {
    private AddressCheck() { }

    private static String one(Map<String, Object> answer, String name, List<String> known) {
        Object value = answer.get(name);
        return value instanceof String && known.contains(value) ? (String) value : "";
    }

    private static String country(Map<String, Object> answer, String name) {
        Object value = answer.get(name);
        return value instanceof String && Flag.country((String) value) ? (String) value : null;
    }

    private static int number(Map<String, Object> answer, String name) {
        Object value = answer.get(name);
        return value instanceof Long ? (int) Math.max(0, Math.min(99, (Long) value)) : 0;
    }

    /** How sites see the address. */
    public static final class Clean {
        /** From the best to the worst, and then the two without a judgement. */
        public enum Verdict { CLEAN, QUIET, SEEN, LISTED, UNKNOWN, OWN }

        final String country, other;    // two letters. `other`: one service names another country. Or null
        final String provider;          // or empty
        final String place;             // home, mobile, office, center or empty when two services do not agree
        final String known;             // as a VPN or proxy: yes, some (one of two), no or empty
        final Boolean tor;              // null: not known
        final int lists, asked;         // black lists that name the address, and those that have answered
        public final Verdict verdict;

        Clean(Map<String, Object> answer) {
            country = country(answer, "country");
            other = country(answer, "other");
            Object name = answer.get("provider");
            provider = name instanceof String ? (String) name : "";
            place = one(answer, "place", Arrays.asList("home", "mobile", "office", "center"));
            known = one(answer, "known", Arrays.asList("yes", "some", "no"));
            tor = answer.get("tor") instanceof Boolean ? (Boolean) answer.get("tor") : null;
            lists = number(answer, "lists");
            asked = number(answer, "asked");
            verdict = Boolean.TRUE.equals(answer.get("own")) ? Verdict.OWN : judge();
        }

        private Verdict judge() {
            if (lists > 0 || Boolean.TRUE.equals(tor)) return Verdict.LISTED;
            if (known.equals("yes") || known.equals("some") || place.equals("center")) return Verdict.SEEN;
            if (!known.equals("no") || asked < 2) return Verdict.UNKNOWN; // a silent service is no praise
            // Hosting companies are often called just companies, so "sites will ask nothing" is said only of homes and phones.
            return place.equals("home") || place.equals("mobile") ? Verdict.CLEAN : Verdict.QUIET;
        }

        private String name() { return "check_clean_" + verdict.name().toLowerCase(Locale.ROOT); }
        public String word() { return Lang.t(verdict == Verdict.UNKNOWN ? "check_unknown" : name()); }
        public String advice() { return Lang.t(name() + "_more"); }

        /** One line for every fact. What two services do not confirm is said to be unknown. */
        public String facts() {
            StringBuilder text = new StringBuilder();
            line(text, "check_country", country == null ? Lang.t("check_unknown") : other == null ? Countries.name(country)
                : Lang.t("check_country_two", Countries.name(country), Countries.name(other)));
            if (!provider.isEmpty()) line(text, "check_provider", Lang.quoted(provider));
            line(text, "check_place", Lang.t(place.isEmpty() ? "check_unknown" : "check_place_" + place));
            line(text, "check_known", Lang.t(known.isEmpty() ? "check_unknown" : "check_known_" + known));
            line(text, "check_tor", Lang.t(tor == null ? "check_unknown" : tor ? "check_yes" : "check_no"));
            line(text, "check_lists", asked == 0 ? Lang.t("check_unknown") : Lang.t("check_lists_of", lists, asked));
            return text.toString();
        }
    }

    /** Whether anything goes past the VPN. */
    public static final class Leaks {
        public enum Verdict { NONE, PART, OPEN, UNKNOWN, OWN }

        final String address, six, names;   // hidden, closed, visible or unknown
        final Boolean routes;               // Android sends every public address into the VPN. Null: it does not tell
        final boolean everything;           // the setting "all sites"
        final int apart, inside;            // only one list applies to the connection
        public final Verdict verdict;

        /** What the core cannot know is added by the app: routes, everything, apart and own. */
        Leaks(Map<String, Object> answer) {
            List<String> states = Arrays.asList("hidden", "closed", "visible");
            address = one(answer, "address", states);
            six = one(answer, "six", states);
            names = one(answer, "names", states);
            routes = answer.get("routes") instanceof Boolean ? (Boolean) answer.get("routes") : null;
            everything = !Boolean.FALSE.equals(answer.get("everything"));
            apart = number(answer, "apart");
            inside = number(answer, "inside");
            verdict = Boolean.TRUE.equals(answer.get("own")) ? Verdict.OWN : judge();
        }

        private Verdict judge() {
            if (Boolean.FALSE.equals(routes)) return Verdict.OPEN;
            if (!everything) return Verdict.PART; // ordinary sites see this phone, because the person wants it so
            if (address.equals("visible") || six.equals("visible") || names.equals("visible")) return Verdict.OPEN;
            return address.isEmpty() ? Verdict.UNKNOWN : names.isEmpty() || six.isEmpty() ? Verdict.UNKNOWN : Verdict.NONE;
        }

        private String name() { return "check_leaks_" + verdict.name().toLowerCase(Locale.ROOT); }
        public String word() { return Lang.t(verdict == Verdict.UNKNOWN ? "check_unknown" : name()); }
        public String advice() {
            if (verdict == Verdict.NONE && inside > 0) return Lang.t("note_only_apps", inside);
            return verdict == Verdict.NONE && apart > 0 ? Lang.t("check_leaks_apart", apart) : Lang.t(name() + "_more");
        }

        public String facts() {
            StringBuilder text = new StringBuilder();
            line(text, "check_address", state(address));
            line(text, "check_six", state(six));
            line(text, "check_names", state(names));
            if (routes != null) line(text, "check_routes", Lang.t(routes ? "check_yes" : "check_no"));
            if (apart > 0) line(text, "check_apart", Lang.number(apart));
            if (inside > 0) line(text, "apps_only", Lang.number(inside));
            return text.toString();
        }

        private static String state(String state) { return Lang.t(state.isEmpty() ? "check_unknown" : "check_state_" + state); }
    }

    private static void line(StringBuilder text, String name, String value) {
        if (text.length() > 0) text.append('\n');
        text.append(Lang.t("check_line", Lang.t(name), value));
    }
}
