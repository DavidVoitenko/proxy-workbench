// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The text of a WireGuard or AmneziaWG .conf, as in proxy_workbench/unblock/nodes/formats.py. */
final class WireGuardFile {
    private WireGuardFile() { }

    /** One node for every peer with an address: the core gives an outbound one server. */
    static List<OpenNodes.Node> nodes(String file) {
        try {
            Map<String, String> own = new HashMap<>(), section = own;
            List<Map<String, String>> peers = new ArrayList<>();
            for (String line : file.split("[\r\n]+")) {
                line = line.replaceFirst("^\\s*[#;].*$", "").trim();
                if (line.isEmpty()) continue;
                if (line.startsWith("[")) {
                    if (line.equalsIgnoreCase("[peer]")) peers.add(section = new HashMap<>());
                    else section = own;
                    continue;
                }
                int equal = line.indexOf('=');
                String key = line.substring(0, equal).trim().toLowerCase(Locale.ROOT), value = line.substring(equal + 1).trim();
                section.merge(key, value, (old, more) -> old + "," + more);
            }
            List<OpenNodes.Node> nodes = new ArrayList<>();
            for (Map<String, String> peer : peers) {
                Matcher endpoint = Pattern.compile("(\\[[^\\]]*\\]|[^:]*)(?::([0-9]+))?").matcher(peer.getOrDefault("endpoint", ""));
                if (!endpoint.matches() || endpoint.group(1).isEmpty()) continue;
                Map<String, Object> o = OpenLinks.map("type", "wireguard", "udp", true, "server", endpoint.group(1),
                    "port", endpoint.group(2) == null ? "51820" : endpoint.group(2), "private-key", own.get("privatekey"),
                    "public-key", peer.get("publickey"), "pre-shared-key", peer.get("presharedkey"), "mtu", own.get("mtu"),
                    "allowed-ips", peer.get("allowedips"), "reserved", OpenLinks.first(peer, "reserved"),
                    "persistent-keepalive", peer.getOrDefault("persistentkeepalive", "").replace("off", ""));
                if (o.get("reserved") == null) o.put("reserved", own.get("reserved"));
                OpenLinks.addresses(o, own.getOrDefault("address", ""));
                OpenLinks.resolvers(o, own.getOrDefault("dns", ""));
                Map<String, String> hidden = new HashMap<>(own);
                hidden.keySet().retainAll(OpenLinks.AMNEZIA.keySet());
                o.put("amnezia-wg-option", hidden);
                nodes.add(OpenLinks.make(o, ""));
            }
            if (nodes.isEmpty()) throw new OpenNodes.Failure("invalid_server");
            return nodes;
        } catch (OpenNodes.Failure known) {
            throw known;
        } catch (RuntimeException broken) {
            throw new OpenNodes.Failure("invalid_file");
        }
    }
}
