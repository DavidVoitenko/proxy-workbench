// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;

/**
 * Servers of strangers that came with the app, from release/seeds.py. They are for the first press in a network where
 * no list can be downloaded, and like all others they are used only after the consent. The older the app, the fewer live.
 */
final class Seeds {
    static final String FILE = "seed_servers.json";
    static final Seeds NONE = new Seeds(Collections.emptyList(), Collections.emptyMap());
    private final OpenNodes open;
    private final Map<String, List<OpenNodes.Node>> limited; // for networks with approved sites, by country

    private Seeds(List<OpenNodes.Node> open, Map<String, List<OpenNodes.Node>> limited) {
        this.open = OpenNodes.strangers(open);
        this.limited = limited;
    }

    static Seeds read(String text) {
        Map<String, Object> document = Json.read(text);
        if (!Long.valueOf(1).equals(document.get("schema"))) return NONE;
        Map<String, List<OpenNodes.Node>> limited = new java.util.HashMap<>();
        for (Map.Entry<String, Object> row : Json.object(document.get("limited")).entrySet()) limited.put(row.getKey(), nodes((List<?>) row.getValue()));
        return new Seeds(nodes(Json.list(document, "open")), limited);
    }

    private static List<OpenNodes.Node> nodes(List<?> rows) {
        List<OpenNodes.Node> nodes = new ArrayList<>();
        for (Object item : rows) try {
            Map<String, Object> raw = Json.object(item);
            OpenNodes.Node node = OpenNodes.Node.build(raw, Json.string(raw, "name"));
            if (!node.proxy()) nodes.add(node);
        } catch (OpenNodes.Failure other) { /* a kind that this version does not know */ }
        return nodes;
    }

    OpenNodes open() { return open; }

    /** What may answer in a network with approved sites: servers made for it, then those that need nothing unusual. */
    List<OpenNodes.Node> limited(String country) {
        List<OpenNodes.Node> result = new ArrayList<>(limited.getOrDefault(country, Collections.emptyList()));
        for (OpenNodes.Node node : open.nodes) if (result.size() < Reserve.SIZE && Queue.usual(node) && !Queue.datagrams(node)) result.add(node);
        return result;
    }
}
