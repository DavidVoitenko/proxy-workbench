// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Polish;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** One country: how far the search is, what was found there, and what to do when nothing answers. */
final class CountryScreen extends Screen {
    private static final int SERVERS = 20, FEW = 8;
    private final String code;
    private Parts p;
    private LinearLayout state, list;
    private TextView busy;
    private TextView extra;
    private TextView serversHeading;
    private final List<String> shownKeys = new ArrayList<>();
    private final List<String> shownSigs = new ArrayList<>();
    private String lastUsing;
    private String shape, rows;
    private boolean asked;      // more servers have been looked for since this page was opened

    CountryScreen(String code) { this.code = code; }

    /** A tap on a country: its page opens, and the search there begins at once unless the connection leads there already. */
    static void open(MainActivity app, String code) {
        if (!Model.asked(app)) {
            Model.hunt(app, code, null, false);
            return;
        }
        CountryScreen now = app.top() instanceof CountryScreen ? (CountryScreen) app.top() : null;
        if (now != null && now.code.equals(code)) return;
        if (now == null) app.open(new CountryScreen(code));
        else app.replace(new CountryScreen(code)); // a country near by, or two fingers on two rows
        Countries.Stage stage = Model.place(app, code).stage;
        if (stage == Countries.Stage.REST || stage == Countries.Stage.VAIN) Model.hunt(app, code, null, false);
        else if (stage == Countries.Stage.HERE && !code.equals(Model.country(app))) Model.stay(app, code);
    }

    @Override public String title() { return Countries.name(code); }
    @Override public String saved() { return null; }
    @Override public void turned() { redraw(); }

    @Override public void build() {
        p = new Parts(this);
        p.head(title(), false, true);
        state = part();
        state.setMinimumHeight(p.dp(156));
        list = p.column(page);
        shownKeys.clear();
        shownSigs.clear();
        serversHeading = null;
        lastUsing = null;
        shape = rows = null;
    }

    private LinearLayout part() {
        LinearLayout box = new LinearLayout(app);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setClipChildren(false);
        page.addView(box, Ui.wide(0));
        return box;
    }

    @Override public void refresh() {
        if (state == null) return;
        Countries.Place now = Model.place(app, code);
        boolean works = now.stage == Countries.Stage.READING || now.stage == Countries.Stage.TESTING || now.stage == Countries.Stage.OPENING;
        String next = (works ? "works" : now.stage.name() + now.asked) + now.keeps + now.hidden + now.vain + now.trouble + now.help + now.widened + now.more + (now.extra != null);
        if (!next.equals(shape)) {
            shape = next;
            state.removeAllViews();
            busy = extra = null;
            if (works) works(now);
            else switch (now.stage) {
                case HERE: here(now); break;
                case VAIN: vain(now); break;
                default: rest(now);
            }
        }
        // The numbers of the last servers stay until the next ones are there, so nobody has to wonder where they went.
        if (busy != null) Ui.put(busy, now.stage == Countries.Stage.READING ? Face.word("reading")
            : now.stage == Countries.Stage.OPENING ? Face.word("found_opening")
            : now.total > 0 ? Face.word(now.widened ? "checking_rest" : "checking", now.done, now.total) : t("step_servers"));
        if (extra != null && now.extra != null) Ui.put(extra, now.extra[1] > 0 ? Face.word("more_busy", now.extra[0], now.extra[1]) : t("step_servers"));
        servers(now);
        // Who opens this page wants to choose. On Wi-Fi the choice fills by itself, the connection does not move.
        if (now.stage == Countries.Stage.HERE && now.more && now.extra == null && !asked && now.servers.size() < FEW && !Model.metered(app)) {
            asked = true;
            Model.more(app, code);
        }
    }

    @Override public void leave() {
        super.leave();
        Model.enough();
    }

    @Override public void paused() {
        super.paused();
        Model.enough();
    }

    private void works(Countries.Place now) {
        LinearLayout card = p.card(state);
        LinearLayout row = new LinearLayout(app);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setMinimumHeight(p.dp(54));
        row.addView(new Parts.Ring(p), new LinearLayout.LayoutParams(p.dp(44), p.dp(44)));
        busy = p.words(row, "", 16, 600, ui.text());
        busy.setLineSpacing(0, 1.15f);
        busy.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        busy.setHyphenationFrequency(android.text.Layout.HYPHENATION_FREQUENCY_NONE);
        busy.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        busy.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout.LayoutParams bp = Ui.share();
        bp.setMarginStart(p.dp(12));
        busy.setLayoutParams(bp);
        p.iconButton(row, "close", t("cancel"), () -> AutoRun.cancel(app));
        card.addView(row, Ui.wide(0));
        if (now.widened) p.note(card, Face.word("widened"));
        if (now.keeps) p.note(card, Face.word("keeps"));
    }

    private void here(Countries.Place now) {
        LinearLayout head = new LinearLayout(app);
        head.setGravity(Gravity.CENTER_VERTICAL);
        p.flag(head, code, 32);
        TextView word = p.words(head, t("health_connected"), 20, 700, ui.good());
        word.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout.LayoutParams wp = Ui.share();
        wp.setMarginStart(p.dp(12));
        word.setLayoutParams(wp);
        Countries.Speed activeSpeed = Countries.Speed.of(Model.now(app).ms);
        if (activeSpeed != Countries.Speed.UNKNOWN && !p.large()) {
            LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-2, -2);
            sp.setMarginStart(p.dp(8));
            head.addView(CountriesScreen.signalWithWord(ui, activeSpeed, false), sp);
        }
        state.addView(head, Ui.wide(p.dp(12)));
        if (now.hidden) p.lead(state, t("address_hidden"), false); // the headline has the country already
        if (now.vain) p.hint(state, "help", Face.word("no_other"), Parts.AMBER);
        p.second(state, Face.word("other"), () -> Model.hunt(app, code, null, true));
        if (now.extra != null) {
            extra = p.lead(state, "", false);
        } else if (now.more && now.servers.size() < SERVERS) p.quiet(state, Face.word("more"), () -> {
            asked = true;
            Model.more(app, code);
            refresh();
        });
    }

    private void rest(Countries.Place now) {
        LinearLayout head = new LinearLayout(app);
        head.setGravity(Gravity.CENTER_VERTICAL);
        p.flag(head, code, 32);
        TextView place = p.words(head, Countries.name(code), 17, 600, ui.muted());
        LinearLayout.LayoutParams pp = Ui.share();
        pp.setMarginStart(p.dp(12));
        place.setLayoutParams(pp);
        state.addView(head, Ui.wide(p.dp(12)));
        if (now.trouble != null) {
            p.lead(state, now.trouble.text(), false).setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            if (now.keeps) p.lead(state, Face.word("kept"), false);
        }
        p.main(state, Face.word("seek"), () -> Model.hunt(app, code, null, false));
        if (now.help != null) p.second(state, now.help.text(), () -> take(now.help));
    }

    /** The fastest server of all is looked for on the main page. */
    private void take(Trouble.Help help) {
        if (help == Trouble.Help.FASTEST) app.home("", Ui.IDLE);
        Model.take(app, help);
    }

    private void vain(Countries.Place now) {
        TextView why = p.lead(state, now.asked > 0 ? Face.word("silent", now.asked) : t("trouble_country_silent"), false);
        why.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (now.keeps) p.lead(state, Face.word("kept"), false);
        if (now.near.isEmpty()) {
            p.main(state, Face.word("seek_more"), () -> Model.hunt(app, code, null, false));
            if (!now.keeps) p.second(state, t("help_fastest"), () -> take(Trouble.Help.FASTEST));
            return;
        }
        p.section(state, Face.word("near"));
        LinearLayout near = p.column(state);
        for (Countries.Country item : now.near) {
            LinearLayout row = p.bare(near, () -> open(app, item.code));
            p.flag(row, item.code, p.large() ? 36 : Parts.TILE);
            p.text(row, item.name(), p.large() ? item.speed().word() : "");
            if (!p.large() && item.speed() != Countries.Speed.UNKNOWN) {
                LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-2, -2);
                sp.setMarginStart(p.dp(8));
                row.addView(CountriesScreen.signalWithWord(ui, item.speed(), false), sp);
            }
            p.arrow(row);
        }
        p.second(state, Face.word("seek_more"), () -> Model.hunt(app, code, null, false));
    }

    /** What was found here before, or just now. The server in use stays first; new finds fade in without jumping. */
    private void servers(Countries.Place now) {
        List<Finds.Found> ordered = Polish.orderServers(now.servers, now.using);
        int count = Math.min(SERVERS, ordered.size());
        StringBuilder version = new StringBuilder().append(now.using);
        for (int i = 0; i < count; i++) {
            Finds.Found row = ordered.get(i);
            version.append(':').append(row.node.key, 0, Math.min(16, row.node.key.length())).append(row.star).append(brief(row));
        }
        if (version.toString().equals(rows)) return;

        // Soft incremental append when only new servers arrived at the tail.
        boolean canAppend = count > shownKeys.size() && !shownKeys.isEmpty()
            && serversHeading != null && java.util.Objects.equals(now.using, lastUsing);
        if (canAppend) {
            for (int i = 0; i < shownKeys.size(); i++) {
                Finds.Found item = ordered.get(i);
                String sig = item.star + ":" + brief(item);
                if (!shownKeys.get(i).equals(item.node.key) || !shownSigs.get(i).equals(sig)) {
                    canAppend = false;
                    break;
                }
            }
        }
        rows = version.toString();
        lastUsing = now.using;
        if (canAppend) {
            Ui.put(serversHeading, Face.word("found", now.servers.size()));
            for (int i = shownKeys.size(); i < count; i++) {
                Finds.Found item = ordered.get(i);
                LinearLayout row = addServerRow(now, item, i);
                shownKeys.add(item.node.key);
                shownSigs.add(item.star + ":" + brief(item));
                if (Ui.motion()) {
                    row.setAlpha(0f);
                    row.animate().alpha(1f).setDuration(180).setInterpolator(Ui.EASE).start();
                }
            }
            return;
        }

        int prevY = app.place();
        list.removeAllViews();
        shownKeys.clear();
        shownSigs.clear();
        serversHeading = null;
        if (count == 0) return;
        serversHeading = p.section(list, Face.word("found", now.servers.size()));
        for (int i = 0; i < count; i++) {
            Finds.Found item = ordered.get(i);
            addServerRow(now, item, i);
            shownKeys.add(item.node.key);
            shownSigs.add(item.star + ":" + brief(item));
        }
        if (prevY > 0) app.place(prevY);
    }

    private LinearLayout addServerRow(Countries.Place now, Finds.Found item, int index) {
        String key = item.node.key, name = Face.word("server", index + 1);
        boolean used = key.equals(now.using);
        LinearLayout row = p.bare(list, used ? null : () -> Model.hunt(app, code, key, false));
        if (used) row.setBackground(new Parts.Pane(p, Parts.Pane.SELECTED, Ui.RADIUS_CARD, null));
        row.setSelected(used);
        row.addView(new CountriesScreen.Signal(ui, item.fresh(System.currentTimeMillis()) ? Countries.Speed.of(item.ms) : Countries.Speed.UNKNOWN, used),
            new LinearLayout.LayoutParams(p.dp(32), p.dp(24)));
        LinearLayout words = p.text(row, name, brief(item));
        row.setContentDescription(used ? Lang.join(name + ".", t("health_connected") + ".", pace(item)) : Lang.join(name + ".", pace(item)));
        if (used) {
            p.bright(words);
            View mark = new View(app);
            mark.setBackground(new Parts.Mark(p, true));
            LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(p.dp(Parts.MARK), p.dp(Parts.MARK));
            mp.setMarginStart(p.dp(8));
            row.addView(mark, mp);
        }
        ImageView star = p.iconButton(row, item.star ? "starred" : "star", Face.word(item.star ? "unstar" : "star"), () -> {
            Known.star(app, key, !item.star);
            refresh();
        });
        star.setSelected(item.star);
        p.iconButton(row, "dots", Face.word("about", name), () -> app.open(new ServerScreen(code, key, name)));
        return row;
    }

    /** "340 ms · checked 5 min ago" */
    static String pace(Finds.Found row) {
        return pace(row, minutes -> minutes < 1 ? Face.word("now") : minutes < 60 ? Face.word("ago_minutes", minutes)
            : minutes < 48 * 60 ? Face.word("ago_hours", minutes / 60) : Face.word("ago_days", minutes / 1440));
    }

    /** The same in a row, where the two buttons leave little room: "340 ms · 5 min ago" */
    private static String brief(Finds.Found row) {
        return pace(row, minutes -> minutes < 1 ? Face.word("brief_now") : minutes < 60 ? Face.word("brief_ago_minutes", minutes)
            : minutes < 48 * 60 ? Face.word("brief_ago_hours", minutes / 60) : Face.word("brief_ago_days", minutes / 1440));
    }

    private static String pace(Finds.Found row, java.util.function.LongFunction<String> words) {
        long now = System.currentTimeMillis();
        if (!row.fresh(now)) return Face.word("untested");
        String when = words.apply(Math.max(0, now - row.at) / 60_000);
        if (row.ms <= 0) return when;
        String speedWord = Countries.Speed.of(row.ms).word();
        String time = Lang.t("ms", row.ms) + " · " + when;
        return speedWord.isEmpty() ? time : speedWord + " · " + time;
    }
}
