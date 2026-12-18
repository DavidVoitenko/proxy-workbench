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

    private static void rejectChange(Pool pool, int index, Pool.Edit action) {
        try {
            pool.new Change(index, action);
            throw new AssertionError("Invalid edit accepted");
        } catch (IllegalArgumentException expected) { }
    }

    private static void edits() {
        java.util.List<String> rows = new java.util.ArrayList<>();
        for (int size = 1; size <= 8; size++) {
            rows.add(LINK.replace("Key-123", "Key-123-" + size).replace(":443", ":44" + size)
                + (size % 2 == 0 ? "&security=tls&type=tcp" : ""));
            String end = size % 2 == 0 ? "\n" : "";
            String original = String.join("\n", rows) + end;
            Pool pool = new Pool(original.replace("\n", "\r\n"));
            rejectChange(pool, -1, Pool.Edit.REMOVE);
            rejectChange(pool, size, Pool.Edit.MOVE_FIRST);
            rejectChange(pool, 0, null);
            rejectChange(pool, 0, Pool.Edit.MOVE_FIRST);
            if (size == 1) rejectChange(pool, 0, Pool.Edit.REMOVE);
            for (int index = 0; size > 1 && index < size; index++) {
                for (Pool.Edit action : Pool.Edit.values()) {
                    if (action == Pool.Edit.MOVE_FIRST && index == 0) continue;
                    Pool.Change change = pool.new Change(index, action);
                    java.util.List<String> expected = new java.util.ArrayList<>(rows);
                    String selected = expected.remove(index);
                    if (action == Pool.Edit.MOVE_FIRST) expected.add(0, selected);
                    if (!pool.text.equals(original) || pool.nodes.size() != size
                            || !change.result.text.equals(String.join("\n", expected) + end)
                            || change.preview.contains("Example_Key") || change.preview.contains("trojan://")
                            || !change.preview.contains(pool.nodes.get(index).label()))
                        throw new AssertionError("Edit changed source, exposed credentials or lost data");
                    Pool.Selection choice = new Pool.Selection(0, expected.size(), true);
                    for (int step = 0; step < 2 * expected.size(); step++) {
                        Pool.Node server = change.result.nodes.get(choice.index);
                        if (!change.preview.contains("\n" + (choice.index + 1) + ". " + server.label())
                                || action == Pool.Edit.REMOVE && server.port == pool.nodes.get(index).port)
                            throw new AssertionError("Unexpected preview or backup target");
                        choice = choice.afterFailure(true, false);
                    }
                }
            }
        }
        System.out.println("Pool edits OK");
    }

    private static void checks() {
        for (int size = 1; size <= 8; size++) {
            for (int mask = 0; mask < (1 << size); mask++) {
                Pool.Checks pass = new Pool.Checks(size, 100);
                for (int i = 0; i < size; i++) {
                    Pool.Check outcome = (mask & (1 << i)) != 0 ? Pool.Check.PASSED :
                        i % 2 == 0 ? Pool.Check.FAILED : Pool.Check.ERROR;
                    if (pass.pending() != i || pass.firstPassed(101) >= 0
                            || pass.record(i + 1, outcome, 101) || !pass.record(i, outcome, 101)
                            || pass.record(i, Pool.Check.PASSED, 102))
                        throw new AssertionError("Out-of-order, duplicate or partial result accepted");
                }
                int expected = mask == 0 ? -1 : Integer.numberOfTrailingZeros(mask);
                if (pass.firstPassed(103) != expected || pass.pending() >= 0
                        || pass.firstPassed(100 + Pool.Checks.LIMIT_MS) >= 0)
                    throw new AssertionError("Wrong first server or expired selection");
                pass.stop();
                if (pass.firstPassed(104) >= 0) throw new AssertionError("Cancelled selection");
            }
        }
        Pool.Checks partial = new Pool.Checks(3, 0);
        partial.record(0, Pool.Check.PASSED, 1);
        partial.record(1, Pool.Check.ERROR, 2);
        if (!partial.report().equals("№1  ·  DNS работает\n№2  ·  Ошибка проверки\n№3  ·  Проверка…"))
            throw new AssertionError("Unexpected report");
        partial.stop();
        if (partial.record(2, Pool.Check.PASSED, 3) || partial.pending() >= 0 || partial.firstPassed(3) >= 0)
            throw new AssertionError("Accepted a result after stop");
        if (new Pool.Checks(1, 0).record(0, Pool.Check.PASSED, Pool.Checks.LIMIT_MS))
            throw new AssertionError("Accepted an expired result");
        System.out.println("Foreground pool checks OK");
    }

    public static void main(String[] args) throws Exception {
        edits();
        checks();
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
