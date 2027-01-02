// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.widget.LinearLayout;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.keys.ReceiveScreen;
import org.proxyworkbench.vpn.screens.settings.RotateScreen;
import org.proxyworkbench.vpn.screens.settings.ShieldScreen;
import org.proxyworkbench.vpn.screens.settings.UpdateScreen;
import org.proxyworkbench.vpn.state.HelpTree;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.Delivery;

/**
 * Help in three questions, without internet: what do you see, which network, one step and the button that leads to it. The tree is
 * the one of the computer program and the website, see HelpTree. Each answer is a page of its own, so Back and a remote control
 * work as everywhere.
 */
public final class HelpTreeScreen extends Screen {
    private static final String NAME = "HelpTreeScreen";
    private static HelpTree tree;

    /** Nothing: the first question. device/answer, device/answer/network, all, or all/group. */
    private final String place;
    /** The text of this app that the person has just read, or null. */
    private final String message;

    private HelpTreeScreen(String place, String message) {
        this.place = place;
        this.message = message;
    }

    public static HelpTreeScreen first() { return new HelpTreeScreen("", null); }

    /** The step for a message of this app, by the name of its text. */
    public static HelpTreeScreen about(MainActivity app, String text) {
        String found = tree(app).place(text);
        return new HelpTreeScreen(found == null ? "" : found, found == null ? null : text);
    }

    /** From saved(), or null. */
    static Screen restored(String name) { return name.startsWith(NAME) ? new HelpTreeScreen(name.substring(NAME.length()), null) : null; }

    /** The row that leads here. */
    static void offer(Parts p, LinearLayout list) {
        p.row(list, "help", Parts.AZURE, Lang.t("help_tree"), Lang.t("help_tree_hint"), "", () -> p.app.open(first()));
    }

    private static synchronized HelpTree tree(MainActivity app) {
        if (tree == null) {
            ByteArrayOutputStream text = new ByteArrayOutputStream(120 << 10);
            byte[] block = new byte[16 << 10];
            try (InputStream input = app.getAssets().open("help_tree.json")) {
                for (int size; (size = input.read(block)) > 0; ) text.write(block, 0, size);
            } catch (IOException impossible) { throw new IllegalStateException(impossible); }
            tree = new HelpTree(new String(text.toByteArray(), StandardCharsets.UTF_8));
        }
        return tree;
    }

    @Override public String title() { return t("help_tree"); }

    @Override public String saved() { return NAME + place; }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        HelpTree all = tree(app);
        String[] way = place.split("/");
        if (way[0].equals("all")) {
            HelpTree.Group group = way.length > 1 ? all.group(way[1]) : null;
            if (group == null) groups(p, all);
            else group(p, all, group);
            return;
        }
        HelpTree.Seen seen = way.length > 1 ? all.seen(way[0], way[1]) : null;
        if (seen == null || (seen.step == null && seen.nets.isEmpty())) see(p, all, all.device(way[0]));
        else if (seen.step != null) step(p, all, seen, seen.step);
        else if (way.length > 2 && seen.nets.containsKey(way[2])) step(p, all, seen, seen.nets.get(way[2]));
        else nets(p, all, seen);
    }

    private void go(String next) { app.open(new HelpTreeScreen(next, null)); }

    /** What do you see? The other devices stand below, because most people ask about the one in their hands. */
    private void see(Parts p, HelpTree all, HelpTree.Device chosen) {
        HelpTree.Device device = chosen == null ? all.device(HelpTree.HERE) : chosen;
        if (chosen != null) p.lead(page, all.say(chosen.name), false);
        p.section(page, all.say("@see"));
        LinearLayout list = p.group(page);
        for (HelpTree.Seen seen : device.see)
            p.row(list, icon(seen), seen.open == null ? Parts.AZURE : Parts.GREEN, all.say(seen), () -> {
                if (seen.open == null) go(device.id + "/" + seen.id);
                else act(seen.open);
            });
        if (chosen != null) return;
        p.row(p.group(page), "list", Parts.BLUE, all.say("@all"), all.say("@find"), "", () -> go("all"));
        p.section(page, all.say("@device"));
        LinearLayout others = p.group(page);
        for (HelpTree.Device other : all.devices) if (!other.id.equals(HelpTree.HERE))
            p.row(others, other.id.equals("iphone") ? "phone" : other.id.equals("tv") ? "tv" : "code", Parts.PURPLE, all.say(other.name), () -> {
                if (other.see.isEmpty()) guide(all, other.name, other.guide);
                else go(other.id);
            });
    }

    private static String icon(HelpTree.Seen seen) {
        String open = seen.open != null ? seen.open : seen.step != null ? seen.step.open : "";
        switch (open) {
            case "health": return "check";
            case "networks": return "wifi";
            case "fastest": return "flash";
            case "vpn-settings": return "shield";
            case "site": return "globe";
            default: return "help";
        }
    }

    /** Which network? */
    private void nets(Parts p, HelpTree all, HelpTree.Seen seen) {
        p.lead(page, all.say(seen), false);
        p.section(page, all.say("@net"));
        LinearLayout list = p.group(page);
        for (String net : seen.nets.keySet())
            p.row(list, net.equals("home") ? "phone" : net.equals("cafe") ? "wifi" : net.equals("work") ? "people" : "list", Parts.AZURE, all.net(net),
                () -> go(place + "/" + net));
    }

    private void step(Parts p, HelpTree all, HelpTree.Seen seen, HelpTree.Step step) {
        p.lead(page, all.say(seen), false);
        String text = all.say(step.text);
        if (!text.equals(label(step.open))) p.headline(page, text, 20);
        end(p, all, step.open, seen.id, step.guide);
    }

    private void groups(Parts p, HelpTree all) {
        p.lead(page, all.say("@find"), false);
        LinearLayout list = p.group(page);
        for (HelpTree.Group group : all.groups) p.row(list, "help", Parts.AZURE, all.say(group.name), all.say("%" + group.messages.get(0)), "",
            () -> go("all/" + group.id));
    }

    /** All messages with one step. The one from which the person has come stands first and alone. */
    private void group(Parts p, HelpTree all, HelpTree.Group group) {
        p.lead(page, message == null ? all.say(group.name) : all.say("%" + message), false);
        end(p, all, group.open, group.name, group.guide);
        LinearLayout more = message == null ? p.card(page) : p.details(page, false);
        java.util.Set<String> texts = new java.util.LinkedHashSet<>();
        for (String name : group.messages) texts.add(all.say("%" + name)); // two codes can say the same words
        for (String text : texts) p.note(more, text);
    }

    /** The button to the right place, the guide, and a person who answers when nothing of it has helped. */
    private void end(Parts p, HelpTree all, String open, String name, String guide) {
        if (!open.isEmpty() && !(Delivery.STORE && open.equals("update"))) p.main(page, label(open), () -> act(open));
        p.second(page, all.say("@guide"), () -> guide(all, name, guide));
        if (Look.link(app) == null) p.note(page, t("help_tree_guide"));
        p.quiet(page, t("write_button"), () -> app.open(new WriteScreen(null, "help")));
    }

    /** The only thing here that leaves the app, and only by a tap. Without a browser the address stands there with a code. */
    private void guide(HelpTree all, String name, String stem) {
        Pages.open(app, all.say("@guide"), HelpTree.guide(stem, t("language_code")));
    }

    // ---- The screens ----

    private static Screen screen(String open) {
        switch (open) {
            case "health": return new HealthScreen();
            case "sign-in": return new SignInScreen();
            case "closed": return new ClosedNetScreen();
            case "site": return new WhyScreen();
            case "keys": return new KeysScreen();
            case "server": return new AddScreen();
            case "check": return new ConnectionScreen();
            case "shield": return new ShieldScreen();
            case "rotate": return new RotateScreen();
            case "share": return new ShareVpnScreen();
            case "update": return Delivery.STORE ? null : new UpdateScreen(); // a store updates the app itself, see end()
            case "receive": return new ReceiveScreen(null);
            case "entry": return new EntryScreen(null);
            default: return null;
        }
    }

    private String label(String open) {
        switch (open) {
            case "": return "";
            case "networks": return t("help_other_network");
            case "sign-in": return t("help_sign_in");
            case "date": return t("help_date");
            case "vpn-settings": return t("help_settings");
            case "fastest": return t("help_fastest");
            case "connect": return t("connect");
            case "home": return t("face_home");
            case "countries": return t("face_countries");
            default: Screen target = screen(open); return target == null ? "" : target.title();
        }
    }

    private void act(String open) {
        switch (open) {
            case "networks": app.networks(); break;
            case "date": Model.take(app, Trouble.Help.DATE); break;
            case "vpn-settings": app.vpnSettings(); break;
            case "fastest":
                app.home("", Ui.IDLE);
                if (Model.asked(app)) Model.take(app, Trouble.Help.FASTEST);
                else HomeScreen.press(app);
                break;
            case "connect":
                app.home("", Ui.IDLE);
                if (app.idle()) HomeScreen.press(app);
                break;
            case "home": app.home("", Ui.IDLE); break;
            case "countries": app.tab(1); break;
            default: Screen target = screen(open); if (target != null) app.open(target);
        }
    }
}
