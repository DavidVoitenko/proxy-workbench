// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.ByteArrayInputStream;
import java.io.FileInputStream;

public class PoolTest {
    private static final String LINK = "trojan://Example_Key-123@8.8.8.8:443?sni=server.example";
    private static void reject(String text) {
        try {
            new Pool(text);
            throw new AssertionError("Invalid input accepted");
        } catch (IllegalArgumentException expected) { }
    }

    public static void main(String[] args) throws Exception {
        // A failure probes each consented exit once. A local process
        // failure must not move traffic to another endpoint.
        for (int size = 1; size <= 8; size++) {
            for (int i = 0; i < size; i++) {
                Pool.Selection choice = new Pool.Selection(i, size, true);
                for (int step = 1; step <= size; step++) {
                    choice = choice.afterFailure(true, false);
                    if (choice.index != (i + step) % size || choice.waitBeforeRetry != (step == size))
                        throw new AssertionError("incorrect pool order or cooldown");
                }
                Pool.Selection manual = new Pool.Selection(i, size, false).afterFailure(true, true);
                Pool.Selection stopped = choice.afterFailure(false, false);
                if (manual.index != i || !manual.waitBeforeRetry || stopped.index != i || !stopped.waitBeforeRetry)
                    throw new AssertionError("unapproved change");
            }
        }
        Pool.Selection resumed = new Pool.Selection(0, 2, true).afterFailure(true, false).afterFailure(true, true);
        if (resumed.index != 0 || resumed.waitBeforeRetry)
            throw new AssertionError("healthy path did not reset the attempt count");
        Pool p = new Pool(LINK + "\r\n" + LINK.replace(":443", ":4430") + "&type=tcp&security=tls\n");
        if (p.nodes.size() != 2 || !p.nodes.get(1).label().equals("server.example  ·  8.8.8.8:4430"))
            throw new AssertionError();
        for (String ip : new String[]{"0.0.0.0", "10.0.0.1", "127.0.0.1", "169.254.169.254",
                "100.64.1.1", "172.16.0.1", "192.168.1.1", "192.0.2.3", "224.1.1.1", "01.2.3.4",
                "256.1.1.1", "1.1.1", "168.63.129.16", "198.18.0.1", "host.example"})
            reject(LINK.replace("8.8.8.8", ip));
        for (String bad : new String[]{"", "https://server.example", LINK + "&insecure=1",
                LINK + "&security=none", LINK + "&sni=b.example", LINK + "#x", LINK + "&type=tcp&type=tcp",
                LINK + "\n" + LINK, LINK + "\n\n", LINK.replace("443", "65536"),
                LINK.replace("Example_Key-123", "short"), LINK.replace("trojan", "socks5"),
                LINK.replace("server.example", "other.local"), LINK.replace("server.example", "-a.example")})
            reject(bad);
        StringBuilder text = new StringBuilder();
        for (int i = 1; i <= 9; i++) text.append(LINK.replace(":443", ":44" + i)).append('\n');
        reject(text.toString());
        try {
            Pool.read(new ByteArrayInputStream(new byte[4097]));
            throw new AssertionError();
        } catch (IllegalArgumentException expected) { }
        System.out.println("Pool validation OK");
        if (args.length == 1) {
            try (FileInputStream input = new FileInputStream(args[0])) {
                System.out.println("Imported nodes: " + Pool.read(input).nodes.size());
            }
        }
    }
}
