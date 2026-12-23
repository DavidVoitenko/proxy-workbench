// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.util.ArrayList;
import java.util.Collection;
import java.util.Collections;
import java.util.HashSet;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Lang;

/**
 * AI services such as ChatGPT, which let only some addresses and countries in. The rules are those of the desktop: the app
 * carries its catalog unchanged and hands the chosen ones to the core, see engine/services.go. No Android here.
 */
public final class Services {
    static final String FILE = "service_sets.json";

    /** What a person learns about one service. */
    public enum Answer {
        WORKS,      // lets this address and this country in
        HUMAN,      // asks whether somebody is human
        COUNTRY,    // not in this country
        REFUSED,    // does not accept this address
        SILENT;     // no answer that says anything

        /** From a code of the core, which is empty when the service works. */
        public static Answer of(String code) {
            switch (code) {
                case "": return WORKS;
                case "site_captcha": return HUMAN;
                case "site_country": return COUNTRY;
                case "site_refused": case "site_rate_limited": return REFUSED;
                default: return SILENT;
            }
        }

        public String text() {
            return Lang.t(this == WORKS ? "service_works" : this == HUMAN ? "service_human" : this == COUNTRY ? "service_country"
                : this == REFUSED ? "service_refused" : "service_silent");
        }
    }

    public static final class Row {
        public final String id, name;
        public final boolean needed;       // the person has ticked it
        public final Answer answer;        // or null while nobody has asked

        private Row(String id, String name, boolean needed, Answer answer) {
            this.id = id;
            this.name = name;
            this.needed = needed;
            this.answer = answer;
        }
    }

    private static final class Rule {
        final String name;
        final Set<String> outside = new HashSet<>();
        final Map<String, Object> question = new LinkedHashMap<>();

        Rule(String name) { this.name = name; }
    }

    private final Map<String, Rule> rules = new LinkedHashMap<>();
    private final String trace;     // the page that names the country of an address

    /** Reads the catalog of the desktop. An incomplete one is an error of the build and no state of the phone. */
    Services(String catalog) {
        Map<String, Object> document = Json.object(Json.loose(catalog));
        Map<String, Map<String, Object>> presets = new LinkedHashMap<>();
        for (Object item : Json.list(document, "presets")) presets.put(Json.string(Json.object(item), "id"), Json.object(item));
        for (Object item : Json.list(document, "service_sets")) {
            Map<String, Object> set = Json.object(item);
            if (Json.string(set, "id").equals("ai")) for (String id : Json.strings(set, "required")) rules.put(id, rule(id, presets.get(id)));
        }
        trace = Json.string(Json.object(Json.list(presets.get("cloudflare-trace"), "probes").get(0)), "url");
        if (rules.isEmpty()) throw new OpenNodes.Failure("invalid_json");
    }

    private static Rule rule(String id, Map<String, Object> preset) {
        Map<String, Object> access = Json.object(preset.get("access"));
        Rule rule = new Rule(Json.string(access, "name"));
        rule.outside.addAll(Json.strings(access, "outside"));
        List<Object> refusals = new ArrayList<>(), probes = new ArrayList<>();
        for (Object item : Json.list(access, "refusals")) {
            Map<String, Object> refusal = new LinkedHashMap<>();
            refusal.put("Marker", Json.string(Json.object(item), "marker"));
            refusal.put("Code", Json.string(Json.object(item), "code"));
            refusals.add(refusal);
        }
        for (Object item : Json.list(preset, "probes")) {
            Map<String, Object> from = Json.object(item), probe = new LinkedHashMap<>();
            probe.put("URL", Json.string(from, "url"));
            probe.put("Method", Json.string(from, "method"));
            probe.put("Contains", from.get("contains") == null ? "" : Json.string(from, "contains"));
            probe.put("Statuses", Json.list(from, "statuses"));
            probes.add(probe);
        }
        rule.question.put("ID", id);
        rule.question.put("Decides", Json.flag(access, "outside_decides"));
        rule.question.put("Outside", Json.strings(access, "outside"));
        rule.question.put("Refusals", refusals);
        rule.question.put("Probes", probes);
        return rule;
    }

    Set<String> ids() { return Collections.unmodifiableSet(rules.keySet()); }

    /** The known ones among these, in the order of the catalog. */
    Set<String> known(Collection<String> ids) {
        Set<String> result = new LinkedHashSet<>(rules.keySet());
        result.retainAll(ids);
        return result;
    }

    /** What the core has to know about them, for a request. A name with a dot is an ordinary site, which only has to open. */
    public Map<String, Object> question(Collection<String> ids) {
        List<Object> list = new ArrayList<>();
        for (String id : known(ids)) list.add(rules.get(id).question);
        for (String site : ids) if (site.indexOf('.') >= 0) {
            Map<String, Object> open = new LinkedHashMap<>();
            open.put("ID", site);
            open.put("Site", site);
            list.add(open);
        }
        Map<String, Object> result = new LinkedHashMap<>();
        result.put("Services", list);
        result.put("Trace", trace);
        return result;
    }

    /** Whether one of them leaves this country out. A server there is asked last. */
    public boolean outside(Collection<String> ids, String country) {
        for (String id : known(ids)) if (country != null && rules.get(id).outside.contains(country)) return true;
        return false;
    }

    /** All of them, always in the same order. `codes` are the last answers of the core. */
    List<Row> rows(Collection<String> needed, Map<String, String> codes) {
        List<Row> result = new ArrayList<>();
        for (Map.Entry<String, Rule> rule : rules.entrySet()) {
            String code = codes.get(rule.getKey());
            result.add(new Row(rule.getKey(), rule.getValue().name, needed.contains(rule.getKey()), code == null ? null : Answer.of(code)));
        }
        return Collections.unmodifiableList(result);
    }
}
