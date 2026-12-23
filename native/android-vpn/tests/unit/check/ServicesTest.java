// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Paths;
import java.util.Arrays;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Texts;

/** The phone takes the same rules out of the catalog as the desktop does. The engine is compared by TestServices. */
public final class ServicesTest {
    private static void expect(boolean ok, String what) { if (!ok) throw new AssertionError(what); }
    private static String read(String file) throws Exception { return new String(Files.readAllBytes(Paths.get(file)), StandardCharsets.UTF_8); }

    public static void main(String[] args) throws Exception {
        Services services = new Services(read("../../proxy_workbench/data/service_sets.json"));
        Map<String, Object> table = Json.object(Json.loose(read("engine/testdata/services.json"))), all = services.question(services.ids());
        expect(all.get("Services").equals(table.get("rules")), "The rules differ from those of the desktop");
        expect(all.get("Trace").equals(table.get("trace")), "The page about the country differs");
        expect(services.ids().toString().equals("[chatgpt, claude, gemini, copilot, grok, perplexity, deepseek, midjourney, mistral]"), services.ids().toString());

        expect(((List<?>) services.question(Arrays.asList("grok", "chatgpt", "gone")).get("Services")).size() == 2, "Only the chosen ones");
        expect(services.known(Arrays.asList("mistral", "gone", "claude")).toString().equals("[claude, mistral]"), "In the order of the catalog");
        expect(services.outside(Arrays.asList("chatgpt", "grok"), "CN") && !services.outside(Collections.singleton("grok"), "CN") && !services.outside(services.ids(), "PL")
            && !services.outside(services.ids(), null), "Published lists");

        // A name with a dot is an ordinary site beside them.
        List<?> mixed = (List<?>) services.question(Arrays.asList("example.org", "grok")).get("Services");
        expect(mixed.size() == 2 && mixed.get(1).toString().equals("{ID=example.org, Site=example.org}") && services.known(Arrays.asList("example.org")).isEmpty(), mixed.toString());

        List<Services.Row> rows = services.rows(Arrays.asList("claude", "grok"), Collections.singletonMap("claude", "site_country"));
        expect(rows.size() == 9 && rows.get(1).needed && rows.get(1).answer == Services.Answer.COUNTRY && rows.get(4).needed && rows.get(4).answer == null && !rows.get(0).needed, "Rows");
        expect(rows.get(0).name.equals("ChatGPT") && rows.get(7).name.equals("Midjourney"), "Names");

        // Every code that the desktop gives in the recorded answers has its word here.
        int[] seen = new int[Services.Answer.values().length];
        for (Object item : Json.list(table, "cases")) for (Object code : Json.object(Json.object(item).get("want")).values()) seen[Services.Answer.of((String) code).ordinal()]++;
        for (Services.Answer answer : Services.Answer.values()) expect(seen[answer.ordinal()] > 0, "No example of " + answer);
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            java.util.Set<String> words = new java.util.HashSet<>();
            for (Services.Answer answer : Services.Answer.values()) words.add(answer.text());
            expect(words.size() == 5 && !words.contains(""), "Five different answers in " + language);
        }
        System.out.println("AI services OK");
    }
}
