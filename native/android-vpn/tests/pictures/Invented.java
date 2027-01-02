// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.pictures;

import java.util.Base64;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;
import org.proxyworkbench.vpn.search.Atlas;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.session.Rate;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.session.VpnRequest;

/** The connection in the pictures: servers that do not exist, on names and addresses that are kept free for examples. No Android here. */
final class Invented {
    /** What the picture of the computer shows as well, see packaging/readme/demo/service.js. */
    static final String PLACE = "NL", ADDRESS = "192.0.2.30";
    /** Countries with servers that answer: country, ms, how many. */
    private static final Object[][] WORKING = {{"NL", 42, 4}, {"DE", 58, 3}, {"PL", 74, 2}, {"FI", 118, 2}, {"US", 364, 3}, {"JP", 436, 1}, {"BR", 941, 1}};
    /** And how many the lists name there, with some countries where nobody has answered yet. */
    private static final Object[][] NAMED = {{"NL", 486}, {"DE", 811}, {"PL", 118}, {"FI", 164}, {"US", 1042}, {"JP", 231}, {"BR", 47}, {"GB", 352}, {"FR", 463}, {"SE", 97},
        {"CA", 530}, {"KR", 88}, {"SG", 212}, {"AU", 76}, {"IN", 64}, {"ZA", 12}, {"IT", 71}, {"ES", 59}, {"CH", 84}, {"AT", 37}, {"CZ", 41}, {"NO", 22}, {"MX", 29}, {"TR", 66}};

    private Invented() { }

    private static Map<String, Object> server(int number) {
        Map<String, Object> raw = new LinkedHashMap<>();
        raw.put("type", "trojan");
        raw.put("server", "s" + number + ".example.net");
        raw.put("port", 443L);
        raw.put("password", "example");
        return raw;
    }

    static Health health(long since) {
        OpenNodes nodes = OpenNodes.strangers(Collections.singletonList(OpenNodes.Node.build(server(30), PLACE))).choose(OpenNodes.Mode.AUTO, null);
        return Health.of(nodes, Recovery.Phase.WORKS, new OpenNodes.Report("{\"now\":0,\"real\":42}"), Health.OFF, since);
    }

    static Exit exit() { return new Exit(PLACE, ADDRESS, true); }

    /** The VPN carries all apps. */
    static VpnRequest request(String owner) { return VpnRequest.open(new byte[32], "", false, owner, 0, null, 0); }

    /** As if pages had just been loaded: three soft waves, in bytes of every second. */
    static Rate speed() {
        Rate rate = new Rate();
        long in = 0, out = 0;
        for (int second = 0; second <= Rate.SIZE; second++) {
            double at = second / (double) Rate.SIZE, wave = .55 + .3 * Math.sin(at * 9) + .15 * Math.sin(at * 23);
            in += (long) (wave * at * 4_900_000);
            out += (long) (wave * at * 1_050_000);
            rate.sample(in, out, second * 1000L);
        }
        return rate;
    }

    /** Servers that have answered this phone. */
    static Finds working(long now) {
        StringBuilder rows = new StringBuilder();
        int number = 30;
        for (Object[] row : WORKING) for (int i = 0; i < (Integer) row[2]; i++, number++)
            rows.append(rows.length() == 0 ? "" : ",").append("{\"node\":{\"type\":\"trojan\",\"server\":\"").append(server(number).get("server"))
                .append("\",\"port\":443,\"password\":\"example\",\"name\":\"").append(row[0]).append("\"},\"country\":\"").append(row[0])
                .append("\",\"ms\":").append((Integer) row[1] + i * 9).append(",\"at\":").append(now).append(",\"star\":false}");
        return Finds.restore("{\"found\":[" + rows + "]}");
    }

    /** What the public lists would promise. `at`: when they were read. */
    static Atlas lists(long at) {
        StringBuilder rows = new StringBuilder();
        for (Object[] row : NAMED) rows.append(rows.length() == 0 ? "" : ",").append("[\"").append(row[0]).append("\",").append(row[1]).append(",0,0]");
        return Atlas.open("{\"at\":" + at + ",\"key\":\"" + Base64.getEncoder().encodeToString(new byte[16]) + "\",\"rows\":[" + rows + "]}");
    }
}
