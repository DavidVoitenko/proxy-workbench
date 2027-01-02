// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.io.File;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;

/** The help that needs no internet: every way ends in one step, in every language, and every failure of the main page leads to one. */
public final class HelpTreeTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static void text(HelpTree tree, String name, String where) {
        String text = tree.say(name);
        expect(text.length() > 1 && !text.equals(name) && !text.equals(name.substring(1)) && !text.matches("(?s).*(?:%[0-9s]|[{}]|workspace\\.).*"), where + " " + name + ": " + text);
    }

    private static void step(HelpTree tree, HelpTree.Step step, boolean here, String where) {
        text(tree, step.text, where);
        expect(!here || !step.open.isEmpty(), "No button for " + where);
        expect(new File("../../docs/start/" + step.guide + ".md").isFile(), "No guide " + step.guide);
    }

    public static void main(String[] args) throws Exception {
        String file = new String(Files.readAllBytes(new File("help_tree.json").toPath()), StandardCharsets.UTF_8);
        HelpTree tree = new HelpTree(file);
        int ways = 0;
        Set<String> english = new HashSet<>();
        for (String language : Texts.LANGUAGES) {
            Texts.use(language);
            for (String name : new String[]{"@see", "@net", "@device", "@all", "@find", "@guide"}) text(tree, name, language);
            for (HelpTree.Device device : tree.devices) {
                text(tree, device.name, language);
                boolean here = device.id.equals(HelpTree.HERE);
                expect(!here || device.see.size() > 5, "Too few answers");
                for (HelpTree.Seen seen : device.see) {
                    String where = language + " " + device.id + "/" + seen.id;
                    expect(!tree.say(seen).isEmpty() && !tree.say(seen).contains("{"), where);
                    expect(tree.seen(device.id, seen.id) == seen, "Another answer for " + where);
                    expect((seen.open == null ? 0 : 1) + (seen.step == null ? 0 : 1) + (seen.nets.isEmpty() ? 0 : 1) == 1, "Not one way: " + where);
                    if (seen.step != null) step(tree, seen.step, here, where);
                    for (Map.Entry<String, HelpTree.Step> net : seen.nets.entrySet()) {
                        expect(!tree.net(net.getKey()).startsWith("@"), "No words for " + net.getKey());
                        step(tree, net.getValue(), here, where + "/" + net.getKey());
                    }
                    ways++;
                }
            }
            for (HelpTree.Group group : tree.groups) {
                text(tree, group.name, language);
                for (String message : group.messages) text(tree, "%" + message, language + " " + group.id);
                if (language.equals("en")) english.add(tree.say(group.name));
                else if (!language.equals("in") && group.id.equals("server")) expect(!english.contains(tree.say(group.name)), "Not translated in " + language);
            }
        }
        expect(ways == Texts.LANGUAGES.size() * (tree.device("android").see.size() + tree.device("computer").see.size()), "Every answer was looked at");

        for (Trouble.Reason reason : Trouble.Reason.values()) {
            String place = tree.place("trouble_" + reason.name().toLowerCase(java.util.Locale.ROOT));
            expect(place != null, "No step for " + reason);
            String[] way = place.split("/");
            expect(way[0].equals("all") ? tree.group(way[1]) != null : tree.seen(way[0], way[1]) != null, "Leads nowhere: " + place);
        }
        expect(tree.place("trouble_blocked").equals("android/android-blocked"), "The words of the tree come first");
        expect(tree.place("trouble_clock").equals("all/clock") && tree.group("clock").open.equals("date"), "A wrong clock leads to the date");
        expect(tree.place("health_title") == null, "Open-only row must not be returned as a step");
        expect(tree.net("unknown").equals("unknown"), "Unknown network id falls back safely");
        for (HelpTree.Seen seen : tree.device(HelpTree.HERE).see) {
            if (!seen.say.startsWith("%")) continue;
            String found = tree.place(seen.say.substring(1));
            if (found != null && !found.startsWith("all/")) {
                String[] parts = found.split("/");
                HelpTree.Seen target = tree.seen(parts[0], parts[1]);
                expect(target != null && (target.step != null || !target.nets.isEmpty()), "Dead place for " + seen.say + ": " + found);
            }
        }
        expect(tree.place("health_msg_engine_ok") == null && tree.place("nothing_like_this") == null, "What is fine needs no step");

        expect(HelpTree.guide("connect", "en").equals("https://proxyworkbench.com/start/connect.html"), "English");
        expect(HelpTree.guide("connect", "zh").endsWith("/connect.zh-CN.html") && HelpTree.guide("connect", "in").endsWith("/connect.id.html")
            && HelpTree.guide("connect", "uk").endsWith("/connect.uk.html"), "Other languages");
        // A long address would make no code that a phone can read from a television.
        for (HelpTree.Group group : tree.groups) expect(HelpTree.guide(group.guide, "zh").length() < Television.ADDRESS, group.guide);
        expect(HelpTree.clean("Up to %1$d servers, %s left, %d ms, %2$s").equals("Up to … servers, … left, … ms, …"), "All placeholders");
        System.out.println("Help tree OK: " + tree.groups.size() + " groups, " + file.length() / 1024 + " KB");
    }
}
