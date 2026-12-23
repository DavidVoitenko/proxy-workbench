// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.state.Json;

/** Every spelling of a proxy that the desktop reads, with its answers in tests/desktop/proxies.json. An argument names a longer file. */
public final class ProxyLinesTest {
    private static String rows(ProxyLines.Found found) {
        StringBuilder text = new StringBuilder();
        for (ProxyLines.Row row : found.rows)
            text.append(Arrays.asList(row.line, row.last, row.host, row.port, row.user, row.word, row.kind, row.country)).append('\n');
        for (Object[] skip : found.skipped) text.append("skip ").append(Arrays.asList(skip)).append('\n');
        return text + "rest " + found.rest;
    }

    private static String wanted(Map<String, Object> example) {
        StringBuilder text = new StringBuilder();
        for (Object row : Json.list(example, "rows")) text.append(row).append('\n');
        for (Object row : Json.list(example, "skipped")) text.append("skip ").append(row).append('\n');
        return text + "rest " + example.get("rest");
    }

    public static void main(String[] args) throws Exception {
        String file = new String(Files.readAllBytes(Paths.get(args.length > 0 ? args[0] : "tests/desktop/proxies.json")), StandardCharsets.UTF_8);
        int count = 0, wrong = 0;
        for (Object item : (List<?>) Json.loose(file)) {
            Map<String, Object> example = Json.object(item);
            String text = (String) example.get("text"), here = rows(ProxyLines.read(text)), there = wanted(example);
            count++;
            if (here.equals(there)) continue;
            if (wrong++ < 12) System.out.println("== " + Json.text(text) + "\n-- desktop\n" + there + "\n-- phone\n" + here);
        }
        if (wrong > 0) throw new AssertionError(wrong + " of " + count + " are read in another way");
        System.out.println("Spellings of proxies OK: " + count);
    }
}
