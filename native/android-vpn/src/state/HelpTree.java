// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Help in three questions: which device, what do you see, which network, and one step at the end. The computer program and the
 * website draw the same tree. help_tree.json is its copy for this app, written by packaging/help_tree.py, so nothing is fetched.
 * A name with "%" is a text of this app, any other one has its words in that file.
 */
public final class HelpTree {
    /** The last answer: what to do, the guide on the website, and the name of a screen, or nothing where no screen helps. */
    public static final class Step {
        public final String text, guide, open;

        Step(String text, String guide, String open) {
            this.text = text;
            this.guide = guide;
            this.open = open;
        }
    }

    /** One answer to "What do you see?". It has a step, or a step for each network, or it only opens a screen. */
    public static final class Seen {
        public final String id, open;
        final String say, said;
        public final Step step;
        public final Map<String, Step> nets;

        Seen(String id, String say, String said, String open, Step step, Map<String, Step> nets) {
            this.id = id;
            this.say = say;
            this.said = said;
            this.open = open;
            this.step = step;
            this.nets = nets;
        }
    }

    public static final class Device {
        public final String id, name, guide;
        public final List<Seen> see;

        Device(String id, String name, String guide, List<Seen> see) {
            this.id = id;
            this.name = name;
            this.guide = guide;
            this.see = see;
        }
    }

    /** Messages of this app with the same step. */
    public static final class Group {
        public final String id, name, guide, open;
        public final List<String> messages;

        Group(String id, String name, String guide, String open, List<String> messages) {
            this.id = id;
            this.name = name;
            this.guide = guide;
            this.open = open;
            this.messages = messages;
        }
    }

    /** This app runs on it. */
    public static final String HERE = "android";

    public final List<Device> devices;
    public final List<Group> groups;
    private final Map<String, String> nets = new LinkedHashMap<>();
    private final Map<String, Object> words;

    /** `text` is help_tree.json. */
    public HelpTree(String text) {
        Map<String, Object> all = Json.read(text);
        words = Json.object(all.get("words"));
        Map<String, Object> names = Json.object(all.get("nets"));
        for (String id : names.keySet()) nets.put(id, Json.string(names, id));
        List<Device> found = new ArrayList<>();
        for (Object row : Json.list(all, "tree")) {
            Map<String, Object> device = Json.object(row);
            List<Seen> see = new ArrayList<>();
            for (Object one : Json.list(device, "see")) see.add(seen(Json.object(one)));
            found.add(new Device(Json.string(device, "id"), Json.string(device, "name"), Json.string(device, "guide"), Collections.unmodifiableList(see)));
        }
        devices = Collections.unmodifiableList(found);
        List<Group> same = new ArrayList<>();
        for (Object row : Json.list(all, "groups")) {
            Map<String, Object> group = Json.object(row);
            same.add(new Group(Json.string(group, "id"), Json.string(group, "name"), Json.string(group, "guide"), Json.string(group, "open"),
                Collections.unmodifiableList(Json.strings(group, "keys"))));
        }
        groups = Collections.unmodifiableList(same);
    }

    private static Seen seen(Map<String, Object> row) {
        Map<String, Step> nets = new LinkedHashMap<>();
        if (row.containsKey("net")) {
            Map<String, Object> steps = Json.object(row.get("net"));
            for (String net : steps.keySet()) nets.put(net, step(Json.object(steps.get(net))));
        }
        return new Seen(Json.string(row, "id"), Json.string(row, "say"), (String) row.get("said"), (String) row.get("open"),
            row.containsKey("step") ? step(Json.object(row.get("step"))) : null, Collections.unmodifiableMap(nets));
    }

    private static Step step(Map<String, Object> row) {
        Object open = row.get("open");
        return new Step(Json.string(row, "do"), Json.string(row, "guide"), open == null ? "" : (String) open);
    }

    // ---- Words ----

    /** Replaces printf-style string and integer placeholders with an ellipsis. */
    static String clean(String text) { return text.replaceAll("%(?:[0-9]+\\$)?[sd]", "…"); }

    /** The words in the language of the app. A part that changes, such as a number, becomes three dots. */
    public String say(String name) {
        if (name.startsWith("%")) return clean(Lang.t(name.substring(1)));
        Object own = words.get(Lang.t("language_code")), english = words.get("en");
        Object text = own == null ? null : Json.object(own).get(name);
        if (text == null) text = Json.object(english).get(name);
        return text == null ? name : Lang.side((String) text);
    }

    public String say(Seen seen) { return say(seen.say).replace("{said}", seen.said == null ? "" : say(seen.said)); }

    public String net(String id) {
        String key = nets.get(id);
        return key == null ? id : say(key);
    }

    // ---- Places ----

    public Device device(String id) {
        for (Device device : devices) if (device.id.equals(id)) return device;
        return null;
    }

    public Group group(String id) {
        for (Group group : groups) if (group.id.equals(id)) return group;
        return null;
    }

    /** Among the answers of a device, or null. */
    public Seen seen(String device, String id) {
        Device of = device(device);
        if (of != null) for (Seen seen : of.see) if (seen.id.equals(id)) return seen;
        return null;
    }

    /**
     * Where a message of this app stands: the answer of the tree with the same words, or the group with its step. Null for a message
     * that needs nothing.
     */
    public String place(String message) {
        Device here = device(HERE);
        if (here != null) for (Seen seen : here.see)
            if (seen.open == null && (seen.step != null || !seen.nets.isEmpty()) && seen.say.equals("%" + message))
                return HERE + "/" + seen.id;
        for (Group group : groups) if (group.messages.contains(message)) return "all/" + group.id;
        return null;
    }

    /** The guide on the website in this language. The English one has no code in its name. */
    public static String guide(String stem, String code) {
        String site = code.equals("zh") ? "zh-CN" : code.equals("in") ? "id" : code;
        return Links.SITE + "start/" + stem + (site.equals("en") ? "" : "." + site) + ".html";
    }
}
