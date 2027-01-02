// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.drawable.Drawable;
import android.view.View;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.text.Collator;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.settings.AppsScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Calls;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.PacketLoss;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.state.ServiceFace;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.ServiceBadgeView;
import org.proxyworkbench.vpn.ui.Ui;

/** Shows UDP answer time for calls and games, finds a lower-latency server, and lets games alone use the VPN. */
public final class GamesScreen extends Screen {
    private static final int PORTION = 20;
    private static int lossSeq = 10_000;

    private static final class GameApp {
        final String name;
        final Drawable icon;

        GameApp(String name, Drawable icon) {
            this.name = name;
            this.icon = icon;
        }
    }

    private Map<String, GameApp> games;
    private boolean loadFailed, locked, needsReconnect;
    private String appsNote, drawn, appsSignature;
    private TextView progressLine;
    private int shown, limit = PORTION;
    private int lossReqId;
    private String lossServer;
    private boolean lossMeasuring;
    private PacketLoss.Result lossResult;

    @Override public String title() { return t("games_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);

        Model.Now now = Model.now(app);
        boolean connected = TunnelService.openSession() && TunnelService.health.good();
        boolean finding = Model.findingForGames();
        boolean otherSearch = AutoRun.view().running() && !finding;
        locked = TunnelService.lockdown();
        appsSignature = appState(app.state());

        LinearLayout stateCard = p.card(page);
        if (!connected) {
            clearLoss();
            progressLine = null;
            if (TunnelService.active >= 0 && !TunnelService.openSession()) {
                p.hint(stateCard, "warned", t("disconnect_first"), Parts.AMBER);
            } else if (otherSearch || now.state == Model.State.SEARCHING || now.state == Model.State.WEAK) {
                p.busy(stateCard, t("games_connecting"), () -> AutoRun.cancel(app));
            } else {
                serviceStatus(p, stateCard, t("games_off"), ServiceFace.Badge.NOT_CHECKED, ui.muted());
                p.main(stateCard, t("connect"), this::connect);
            }
        } else {
            if (now.serverless) {
                clearLoss();
                serviceStatus(p, stateCard, t("games_no_server"), ServiceFace.Badge.SLOW, ui.warn());
            } else if (!app.state().everything) {
                clearLoss();
                serviceStatus(p, stateCard, t("games_only_blocked"), ServiceFace.Badge.SLOW, ui.warn());
            } else if (now.calls == 0) {
                clearLoss();
                serviceStatus(p, stateCard, t("games_measuring"), ServiceFace.Badge.CHECKING, ui.muted());
            } else {
                Calls.Level level = Calls.level(now.calls);
                ServiceFace.Badge badge = ServiceFace.badgeForCalls(level, false);
                int color = badge == ServiceFace.Badge.OPENED ? ui.good()
                    : badge == ServiceFace.Badge.SLOW ? ui.warn() : ui.tone(Ui.BAD);
                serviceStatus(p, stateCard, Calls.verdict(now.calls), badge, color);
                if (now.calls > 0) {
                    ensureLossChecked(finding, otherSearch);
                    showLossLine(p, stateCard);
                } else {
                    clearLoss();
                }
            }
            if (!finding && Model.gamesMissed()) {
                p.hint(stateCard, "help", t("games_none_better"), Parts.AMBER);
            }
            if (finding) {
                progressLine = p.busy(stateCard, progressText(), () -> AutoRun.cancel(app));
            } else if (otherSearch) {
                progressLine = null;
                p.busy(stateCard, t("games_connecting"), () -> AutoRun.cancel(app));
            } else {
                progressLine = null;
                p.main(stateCard, t("games_find"), this::findServer);
            }
        }

        p.section(page, t("games_apps_section"));
        if (locked) {
            p.hint(page, "help", t("apps_locked"), Parts.AMBER);
            p.row(page, "power", Parts.AZURE, t("auto_open"), app::vpnSettings);
        }
        if (appsNote != null) p.hint(page, "help", appsNote, Parts.AZURE);
        if (needsReconnect && TunnelService.openSession()) {
            p.second(page, t("apps_reconnect_now"), this::reconnectNow);
        }
        if (loadFailed) {
            p.second(page, t("help_retry"), () -> {
                loadFailed = false;
                redrawHere();
            });
        } else if (games == null) {
            p.note(page, t("apps_loading"));
            if (!working()) loadGames();
        } else if (games.isEmpty()) {
            p.note(page, t("games_no_installed"));
        } else {
            LinearLayout area = p.column(page);
            LinearLayout list = p.group(area);
            List<String> keys = new ArrayList<>(games.keySet());
            shown = 0;
            portion(p, area, list, keys, limit);
        }
        p.second(page, t("games_all_apps"), () -> app.open(new AppsScreen()));

        p.section(page, t("games_honest_section"));
        LinearLayout info = p.group(page);
        TextView pingNote = p.note(info, t("games_honest_ping"));
        pingNote.setPadding(p.dp(16), p.dp(12), p.dp(16), p.dp(12));
        ((LinearLayout.LayoutParams) pingNote.getLayoutParams()).topMargin = 0;
        int ownCount = Model.ownServers(app);
        p.row(info, "server", Parts.BLUE, t("help_own_server"), t("games_own_hint"),
            ownCount > 0 ? Lang.number(ownCount) : "", () -> app.open(new AddScreen()));
        LinearLayout more = p.details(page, false);
        p.note(more, t("games_honest_own"));

        drawn = snapshot(now, connected, finding, otherSearch);
    }

    private void serviceStatus(Parts p, LinearLayout card, String text, ServiceFace.Badge badge, int color) {
        LinearLayout row = new LinearLayout(app);
        row.setGravity(android.view.Gravity.CENTER_VERTICAL);
        int side = p.dp(p.large() ? 36 : Parts.TILE);
        row.addView(new ServiceBadgeView(ui, ServiceFace.Sign.of("games"), badge, false), new LinearLayout.LayoutParams(side, side));
        TextView label = p.words(row, text, 16, 600, color);
        label.setLineSpacing(0f, 1.15f);
        label.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        label.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout.LayoutParams lp = Ui.share();
        lp.setMarginStart(p.dp(12));
        label.setLayoutParams(lp);
        card.addView(row, Ui.wide(0));
    }

    private void portion(Parts p, LinearLayout area, LinearLayout group, List<String> keys, int target) {
        int end = Math.min(keys.size(), target);
        for (; shown < end; shown++) gameRow(p, group, keys.get(shown));
        if (end == keys.size()) return;
        Button[] more = new Button[1];
        more[0] = p.quiet(area, t("keys_show_more"), () -> {
            int from = group.getChildCount();
            limit += PORTION;
            portion(p, area, group, keys, limit);
            app.more(group, from);
            area.removeView(more[0]);
        });
    }

    private void gameRow(Parts p, LinearLayout group, String pkg) {
        GameApp item = games.get(pkg);
        LinearLayout row = p.bare(group, null);
        ImageView icon = new ImageView(app);
        icon.setImageDrawable(item.icon != null ? item.icon : p.line("apps", 30, ui.muted()));
        icon.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(icon, new LinearLayout.LayoutParams(p.dp(Parts.TILE), p.dp(Parts.TILE)));
        OpenNodes state = app.state();
        boolean ticked = state.only && insideSet(state).contains(pkg);
        p.text(row, Lang.quoted(item.name), "");
        p.toggle(row, ticked, on -> toggleGame(pkg, on));
    }

    private boolean toggleGame(String pkg, boolean on) {
        OpenNodes state = app.state();
        Set<String> current = insideSet(state);
        if (on) {
            if (!available(pkg)) {
                app.notice(t("error_generic"));
                return false;
            }
            Set<String> nextInside = new LinkedHashSet<>();
            if (state.only) nextInside.addAll(current);
            nextInside.add(pkg);
            if (nextInside.size() > VpnRequest.APART) {
                app.notice(t("apps_limit", VpnRequest.APART));
                return false;
            }
            Runnable apply = () -> {
                OpenNodes latest = app.state();
                Set<String> updated = new LinkedHashSet<>();
                if (latest.only) updated.addAll(insideSet(latest));
                updated.add(pkg);
                if (updated.size() > VpnRequest.APART) {
                    app.notice(t("apps_limit", VpnRequest.APART));
                    return;
                }
                OpenNodes next = latest.apps(true, latest.outside, String.join(",", updated));
                if (!app.saveApps(next)) return;
                if (!latest.only) appsNote = t("games_apps_changed");
                if (TunnelService.openSession()) needsReconnect = true;
                redrawHere();
            };
            if (!state.only && state.hide) {
                app.confirm(t("games_only_shows_address"), t("apps_only"), apply);
                return false;
            }
            apply.run();
            return true;
        }
        Set<String> remaining = new LinkedHashSet<>(current);
        remaining.remove(pkg);
        boolean any = false;
        for (String name : remaining) if (available(name)) { any = true; break; }
        if (any) {
            OpenNodes next = state.apps(true, state.outside, String.join(",", remaining));
            if (!app.saveApps(next)) return false;
            if (TunnelService.openSession()) needsReconnect = true;
            redrawHere();
            return true;
        }
        OpenNodes next = state.apps(false, state.outside, "");
        if (!app.saveApps(next)) return false;
        appsNote = state.outside.isEmpty() ? t("games_apps_all_again") : t("games_apps_restored");
        if (TunnelService.openSession()) needsReconnect = true;
        redrawHere();
        return true;
    }

    private void connect() {
        if (!app.readable()) return;
        if (!Model.asked(app)) {
            app.open(new FirstScreen());
            return;
        }
        if (app.idle() && !AutoRun.view().running()) Model.press(app);
    }

    private void findServer() {
        if (!app.readable()) return;
        if (Shield.doubled(app)) {
            app.say(t(Shield.sealed(app) ? "seal_games" : "games_two_servers"), Ui.WAIT);
            return;
        }
        if (!Model.others(app) && Model.ownServers(app) <= 1) {
            app.consent(t("way_risk"), t("allow_public"), () -> {
                AutoRun.strangers(app, true);
                Model.findForGames(app);
                redrawHere();
            });
            return;
        }
        Model.findForGames(app);
        redrawHere();
    }

    private void reconnectNow() {
        needsReconnect = false;
        if (!TunnelService.openSession()) {
            redrawHere();
            return;
        }
        app.confirm(t(TunnelService.lockdown() ? "saved" : "apps_gap"), t("apps_reconnect_now"), () -> {
            app.reconnect();
            redrawHere();
        }, () -> {
            needsReconnect = true;
            redrawHere();
        });
    }

    private String progressText() {
        int sampled = Model.gamesSampled();
        return sampled > 0 ? t("games_searching_count", sampled, Calls.SAMPLE) : t("games_searching");
    }

    private static Set<String> insideSet(OpenNodes state) {
        Set<String> result = new LinkedHashSet<>();
        for (String name : state.inside.split(",")) {
            String trimmed = name.trim();
            if (!trimmed.isEmpty()) result.add(trimmed);
        }
        return result;
    }

    private static String appState(OpenNodes state) {
        return state.only + ":" + state.outside + ":" + state.inside;
    }

    private void clearLoss() {
        if (lossMeasuring) {
            TunnelService.examine(lossReqId, "stop", ignored -> { });
        }
        lossMeasuring = false;
        lossServer = null;
        lossResult = null;
    }

    private void ensureLossChecked(boolean finding, boolean otherSearch) {
        if (finding || otherSearch) return;
        String currentKey = TunnelService.lastKey();
        if (currentKey == null || currentKey.equals(lossServer)) return;
        lossServer = currentKey;
        lossResult = null;
        lossMeasuring = true;
        int reqId = ++lossSeq;
        lossReqId = reqId;
        boolean started = TunnelService.examine(reqId, "loss", text -> {
            if (lossReqId != reqId || !currentKey.equals(lossServer)) return;
            lossMeasuring = false;
            lossResult = PacketLoss.Result.parse(text);
            if (lossResult != null && lossResult.lossPct >= 0) {
                PacketLoss.remember(currentKey, lossResult.lossPct);
            }
            redrawHere();
        });
        if (!started) {
            lossMeasuring = false;
        }
    }

    private void showLossLine(Parts p, LinearLayout card) {
        String text = null;
        int color = ui.muted();
        if (lossMeasuring) {
            text = t("loss_measuring");
        } else if (lossResult != null && lossResult.lossPct >= 0) {
            PacketLoss.Level level = PacketLoss.level(lossResult.lossPct);
            text = PacketLoss.line(lossResult.lossPct);
            if (level == PacketLoss.Level.GOOD) color = ui.good();
            else if (level == PacketLoss.Level.FAIR) color = ui.warn();
            else if (level == PacketLoss.Level.POOR) color = ui.tone(Ui.BAD);
        }
        if (text == null) return;
        TextView line = p.words(card, text, 14, 500, color);
        line.setPadding(0, p.dp(8), 0, 0);
        line.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        line.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        line.setLayoutParams(Ui.wide(0)); // words() has put it into the card already
    }

    private String snapshot(Model.Now now, boolean connected, boolean finding, boolean otherSearch) {
        return now.state + ":" + connected + ":" + finding + ":" + otherSearch + ":" + now.serverless + ":"
            + app.state().everything + ":" + now.calls + ":" + Model.gamesMissed() + ":" + locked + ":"
            + needsReconnect + ":" + lossServer + ":" + lossMeasuring + ":"
            + (lossResult == null ? -1 : lossResult.lossPct) + ":" + appState(app.state());
    }

    private boolean available(String name) {
        try {
            return VpnRequest.open(new byte[0], name, true, app.getPackageName(), android.os.Process.myUid(),
                new AndroidApps(app), 0).includes(name);
        } catch (IllegalArgumentException refused) { return false; }
    }

    @SuppressWarnings("deprecation")
    private static boolean isGame(ApplicationInfo info) {
        return info != null && (info.category == ApplicationInfo.CATEGORY_GAME
            || (info.flags & ApplicationInfo.FLAG_IS_GAME) != 0);
    }

    private void loadGames() {
        MainActivity owner = app;
        run(() -> {
            PackageManager manager = owner.getPackageManager();
            List<Object[]> rows = new ArrayList<>();
            Set<String> known = new LinkedHashSet<>();
            List<ResolveInfo> found = new ArrayList<>(manager.queryIntentActivities(
                new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0));
            found.addAll(manager.queryIntentActivities(
                new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LEANBACK_LAUNCHER), 0));
            for (ResolveInfo info : found) {
                if (info.activityInfo == null) continue;
                String name = info.activityInfo.packageName;
                if (name.equals(owner.getPackageName()) || !isGame(info.activityInfo.applicationInfo) || !known.add(name)) continue;
                rows.add(new Object[]{name, String.valueOf(info.loadLabel(manager)), info.loadIcon(manager)});
            }
            Collator order = Collator.getInstance();
            rows.sort((a, b) -> order.compare((String) a[1], (String) b[1]));
            Map<String, GameApp> result = new LinkedHashMap<>();
            for (Object[] row : rows) result.put((String) row[0], new GameApp((String) row[1], (Drawable) row[2]));
            return result;
        }, null, new Look.Answer<Map<String, GameApp>>() {
            @Override public void done(Map<String, GameApp> found) {
                games = found;
                redrawHere();
            }
            @Override public void failed(String code) {
                loadFailed = true;
                redrawHere();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    @Override public void refresh() {
        if (drawn == null || app == null || app.top() != this) return;
        Model.Now now = Model.now(app);
        boolean connected = TunnelService.openSession() && TunnelService.health.good();
        boolean finding = Model.findingForGames();
        boolean otherSearch = AutoRun.view().running() && !finding;
        boolean nowLocked = TunnelService.lockdown();
        String next = now.state + ":" + connected + ":" + finding + ":" + otherSearch + ":" + now.serverless + ":"
            + app.state().everything + ":" + now.calls + ":" + Model.gamesMissed() + ":" + nowLocked + ":"
            + needsReconnect + ":" + lossServer + ":" + lossMeasuring + ":"
            + (lossResult == null ? -1 : lossResult.lossPct) + ":" + appState(app.state());
        if (!next.equals(drawn)) redrawHere();
        else if (progressLine != null && finding) Ui.put(progressLine, progressText());
    }

    @Override public void leave() {
        clearLoss();
        super.leave();
    }

    @Override public void paused() {
        clearLoss();
        super.paused();
    }

    @Override public boolean awake() {
        return working() || Model.findingForGames();
    }

    @Override public void resumed() {
        if (games != null && appsSignature != null && !appsSignature.equals(appState(app.state()))) {
            needsReconnect = false;
        }
        redrawHere();
    }

    @Override public boolean back() {
        if (!needsReconnect || !TunnelService.openSession()) return false;
        needsReconnect = false;
        app.confirm(t(TunnelService.lockdown() ? "saved" : "apps_gap"), t("apps_reconnect_now"),
            () -> {
                app.onBackPressed();
                app.reconnect();
            },
            () -> {
                app.onBackPressed();
                app.say(t("apps_reconnect"), Ui.WAIT);
            });
        return true;
    }
}
