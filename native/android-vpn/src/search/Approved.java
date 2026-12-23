// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.search;

import java.math.BigInteger;
import java.net.InetAddress;
import java.net.UnknownHostException;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Json;

/**
 * Subnets that stay open while a network lets only approved sites through, from
 * proxy_workbench/unblock/whitelist_data.json inside the APK. An address says that a server is likely to
 * open there. A name says nothing about the address it will have.
 */
final class Approved {
    static final String FILE = "whitelist_data.json";
    private final Map<String, Set<BigInteger>> open = new HashMap<>(), closed = new HashMap<>(); // by family and length

    Approved(String text) {
        for (Object item : Json.list(Json.read(text), "sources")) {
            Map<String, Object> row = Json.object(item);
            String kind = Json.string(row, "kind");
            if (kind.equals("names")) continue;
            Map<String, Set<BigInteger>> table = kind.equals("withdrawn") ? closed : open;
            for (String entry : Json.string(row, "entries").split(" ")) {
                String[] parts = entry.split("/");
                byte[] address = bytes(parts[0]);
                int length = Integer.parseInt(parts[1]);
                table.computeIfAbsent(address.length + "/" + length, name -> new HashSet<>())
                    .add(new BigInteger(1, address).shiftRight(address.length * 8 - length));
            }
        }
    }

    boolean covers(String server) {
        if (!OpenNodes.literal(server)) return false;
        byte[] address = bytes(server);
        return in(open, address) && !in(closed, address);
    }

    private static boolean in(Map<String, Set<BigInteger>> table, byte[] address) {
        BigInteger number = new BigInteger(1, address);
        for (int length = 0; length <= address.length * 8; length++) {
            Set<BigInteger> rows = table.get(address.length + "/" + length);
            if (rows != null && rows.contains(number.shiftRight(address.length * 8 - length))) return true;
        }
        return false;
    }

    // Literal addresses only, so nobody is asked.
    private static byte[] bytes(String address) {
        try { return InetAddress.getByName(address).getAddress(); }
        catch (UnknownHostException impossible) { throw new OpenNodes.Failure("invalid_address"); }
    }
}
