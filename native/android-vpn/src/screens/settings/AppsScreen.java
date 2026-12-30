// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.graphics.drawable.Drawable;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.widget.ImageView;
import android.widget.LinearLayout;
import java.text.Collator;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.PassingStore;
import org.proxyworkbench.vpn.PhoneOptions;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Passing;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** In either mode a switch that is on sends the app through the VPN. */
public final class AppsScreen extends Screen {
    private static final int PORTION = 30, MAX_ICONS = 64;

    private static final class App {
        final String name;
        final ResolveInfo start;       // its place on the start screen, or null
        final ApplicationInfo rest;    // of an app without one, or null
        App(String name, ResolveInfo start, ApplicationInfo rest) {
            this.name = name;
            this.start = start;
            this.rest = rest;
        }
        /** A part of the phone that nobody opens. Such rows would bury the others. */
        boolean system() { return rest != null && (rest.flags & ApplicationInfo.FLAG_SYSTEM) != 0; }
        Drawable icon(PackageManager manager) { return start != null ? start.loadIcon(manager) : rest.loadIcon(manager); }
    }

    private static final class Found {
        final Map<String, App> apps;
        final Map<Passing.Who, Set<String>> parts;
        Found(Map<String, App> apps, Map<Passing.Who, Set<String>> parts) {
            this.apps = apps;
            this.parts = parts;
        }
    }

    private Map<String, App> apps;                              // by package
    private Map<Passing.Who, Set<String>> parts;                // of the phone, see PassingLine
    private Set<String> road;
    private final Map<String, Drawable> iconCache = new LinkedHashMap<String, Drawable>(16, 0.75f, true) {
        @Override protected boolean removeEldestEntry(Map.Entry<String, Drawable> eldest) { return size() > MAX_ICONS; }
    };
    private final Set<String> outside = new LinkedHashSet<>(), inside = new LinkedHashSet<>();
    private final java.util.concurrent.ExecutorService iconLoader = java.util.concurrent.Executors.newSingleThreadExecutor();
    private String query = "";
    private boolean only, failed, locked, system;
    private LinearLayout list;
    private Parts lastParts;
    private int shown, iconGen;
    private final Runnable filterTick = () -> { if (list != null && lastParts != null) fill(lastParts); };

    @Override public String title() { return t("more_apps"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (failed) {
            Parts.fit(page, p.art(page, "empty", 156), p.dp(88));
            p.main(page, t("help_retry"), () -> {
                failed = false;
                redraw();
            });
            p.calm();
            return;
        }
        if (apps == null) {
            p.busy(page, t("apps_loading"), null);
            if (!working()) load();
            return;
        }
        locked = TunnelService.lockdown();
        if (locked) {
            p.hint(page, "help", t("apps_locked"), Parts.AMBER);
            p.row(page, "power", Parts.AZURE, t("auto_open"), app::vpnSettings);
        } else if (only) p.note(page, t("apps_only_hint"));
        else p.lead(page, t("apps_lead"), false);
        Parts.Flow ways = p.chips(page); // most people switch their bank off and need no other choice
        p.chip(ways, null, t("apps_except"), !only, () -> choose(false));
        p.chip(ways, null, t("apps_only"), only, () -> choose(true));
        OpenNodes state = app.state();
        road = PhoneOptions.outside(app, state.apps(only, state.outside, state.inside));
        if (!road.isEmpty()) p.row(page, "apps", Parts.GREEN, t("phone_road"),
            t("phone_road_direct"), "", () -> {
                if (app.below(PhoneScreen.class)) app.onBackPressed();
                else app.open(new PhoneScreen());
            });
        if (!only) {
            LinearLayout group = null;
            for (Passing.Who who : parts.keySet()) PassingLine.add(this, p, group == null ? group = p.group(page) : group, who);
        }
        Parts.Field search = p.new Field(page, "search", t("apps_search"), t("apps_search"), false);
        search.edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.search();
        search.edit.setText(query);
        if (list != null) list.removeCallbacks(filterTick);
        lastParts = p;
        LinearLayout more = p.bare(p.group(page), null);
        p.text(more, t("apps_system"), t("apps_system_hint"));
        p.toggle(more, system, on -> {
            system = on;
            fill(p);
            return true;
        });
        list = p.column(page);
        fill(p);
        search.edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                query = text.toString().trim();
                if (list != null) {
                    list.removeCallbacks(filterTick);
                    list.postDelayed(filterTick, 120);
                }
            }
        });
    }

    @Override public void refresh() {
        if (apps != null && locked != TunnelService.lockdown()) redrawHere();
    }

    private Set<String> selected() { return only ? inside : outside; }

    private void choose(boolean next) {
        if (next == only) return;
        Runnable change = () -> {
            only = next;
            redrawHere();
        };
        if (next && app.state().hide) app.confirm(t("shows_address"), t("apps_only"), change);
        else change.run();
    }

    private void fill(Parts p) {
        if (list != null) list.removeCallbacks(filterTick);
        iconGen++;
        list.removeAllViews();
        List<String> found = new ArrayList<>();
        String wanted = query.toLowerCase(Locale.getDefault());
        for (Map.Entry<String, App> row : apps.entrySet()) {
            // Whoever types a name looks for one app and does not know whether Android counts it to the system.
            if (wanted.isEmpty() && !system && row.getValue().system() && !selected().contains(row.getKey())) continue;
            if (row.getValue().name.toLowerCase(Locale.getDefault()).contains(wanted) || row.getKey().toLowerCase(Locale.ROOT).contains(wanted)) found.add(row.getKey());
        }
        if (found.isEmpty()) {
            p.art(list, "empty", 156);
            p.lead(list, t("apps_none"), true);
            p.note(list, t("apps_none_more"));
            return;
        }
        found.sort((a, b) -> Boolean.compare(selected().contains(b), selected().contains(a)));
        LinearLayout group = p.group(list);
        shown = 0;
        portion(p, group, found);
    }

    private void portion(Parts p, LinearLayout group, List<String> found) {
        int end = Math.min(found.size(), shown + PORTION);
        for (; shown < end; shown++) row(p, group, found.get(shown));
        if (end == found.size()) return;
        android.widget.Button[] more = new android.widget.Button[1];
        more[0] = p.quiet(list, t("keys_show_more"), () -> {
            int from = group.getChildCount();
            portion(p, group, found);
            app.more(group, from);
            list.removeView(more[0]);
        });
    }

    private void row(Parts p, LinearLayout group, String name) {
        App found = apps.get(name);
        LinearLayout row = p.bare(group, null);
        row.setMinimumHeight(p.dp(60));
        ImageView icon = new ImageView(app);
        Drawable cached = iconCache.get(name);
        icon.setImageDrawable(cached != null ? cached : p.line("apps", 24, ui.muted()));
        icon.setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(icon, new LinearLayout.LayoutParams(p.dp(Parts.TILE), p.dp(Parts.TILE)));
        if (cached == null && (found.start != null || found.rest != null) && !iconLoader.isShutdown()) {
            int gen = iconGen;
            PackageManager manager = app.getApplicationContext().getPackageManager();
            iconLoader.execute(() -> {
                Drawable loaded = found.icon(manager);
                icon.post(() -> {
                    if (gen != iconGen || !icon.isAttachedToWindow()) return;
                    iconCache.put(name, loaded);
                    icon.setImageDrawable(loaded);
                });
            });
        }
        Set<String> chosen = selected();
        Passing.Who by = past(name);
        boolean through = only == chosen.contains(name) && by == null && !road.contains(name);
        LinearLayout text = p.text(row, Lang.quoted(found.name), !through && !locked ? t("apps_direct") : found.system() ? Lang.quoted(name) : "");
        Parts.Toggle[] toggle = new Parts.Toggle[1];
        toggle[0] = p.toggle(row, through, on -> {
            boolean add = on == only;
            if (road.contains(name)) {
                app.notice(t("past_row", t("phone_road")));
                return false;
            }
            if (by != null) {
                app.notice(t("past_row", Passing.title(by)));
                return false;
            }
            if (add && chosen.size() >= VpnRequest.APART) {
                app.notice(t("apps_limit", VpnRequest.APART));
                return false;
            }
            if (add && !available(name)) {
                app.notice(only ? t("error_generic") : t("apps_refused", Lang.quoted(found.name)));
                return false;
            }
            Runnable change = () -> {
                if (add) chosen.add(name);
                else chosen.remove(name);
                if (text.getChildCount() > 1) text.removeViewAt(1);
                if (!on && !locked) p.words(text, t("apps_direct"), 16, 400, ui.muted()).setPadding(0, p.dp(4), 0, 0);
            };
            if (!only && !on && outside.isEmpty() && app.state().hide) {
                app.confirm(t("shows_address"), t("pool_confirm"), () -> {
                    change.run();
                    toggle[0].set(false);
                });
                return false;
            }
            change.run();
            return true;
        });
    }

    /** The line above the list that sends this app past the VPN now, or null. */
    private Passing.Who past(String name) {
        if (only || selected().contains(name)) return null;
        for (Map.Entry<Passing.Who, Set<String>> part : parts.entrySet())
            if (part.getValue().contains(name) && PassingStore.place(app, app.state(), part.getKey()) == Passing.Place.PAST) return part.getKey();
        return null;
    }

    private boolean available(String name) {
        try {
            return VpnRequest.open(new byte[0], name, only, app.getPackageName(), android.os.Process.myUid(),
                new AndroidApps(app), 0).includes(name);
        } catch (IllegalArgumentException refused) { return false; }
    }

    private void load() {
        OpenNodes state = app.state();
        only = state.only;
        for (String name : state.outside.split(",")) if (!name.trim().isEmpty()) outside.add(name.trim());
        for (String name : state.inside.split(",")) if (!name.trim().isEmpty()) inside.add(name.trim());
        Set<String> saved = new LinkedHashSet<>(outside);
        saved.addAll(inside);
        MainActivity owner = app;
        run(() -> {
            PackageManager manager = owner.getPackageManager();
            List<Object[]> rows = new ArrayList<>();
            Set<String> known = new LinkedHashSet<>();
            // Most apps of a television are only on the start screen of televisions.
            List<ResolveInfo> found = new ArrayList<>(manager.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0));
            found.addAll(manager.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LEANBACK_LAUNCHER), 0));
            for (ResolveInfo info : found) {
                String name = info.activityInfo.packageName;
                if (!name.equals(owner.getPackageName()) && known.add(name)) rows.add(new Object[]{name, String.valueOf(info.loadLabel(manager)), info, null});
            }
            // Android Auto, keyboards, clocks and many others have no place there, and people looked for them here in vain.
            for (ApplicationInfo rest : manager.getInstalledApplications(0)) {
                boolean online = manager.checkPermission(android.Manifest.permission.INTERNET, rest.packageName) == PackageManager.PERMISSION_GRANTED;
                if (!online && (rest.flags & ApplicationInfo.FLAG_SYSTEM) != 0) continue; // cannot reach any network
                if (!rest.packageName.equals(owner.getPackageName()) && known.add(rest.packageName))
                    rows.add(new Object[]{rest.packageName, String.valueOf(rest.loadLabel(manager)), null, rest});
            }
            for (String name : saved) if (known.add(name)) rows.add(new Object[]{name, name, null, null}); // no longer installed
            Collator order = Collator.getInstance();
            rows.sort((a, b) -> order.compare((String) a[1], (String) b[1]));
            Map<String, App> result = new LinkedHashMap<>();
            for (Object[] row : rows) result.put((String) row[0], new App((String) row[1], (ResolveInfo) row[2], (ApplicationInfo) row[3]));
            return new Found(result, PassingStore.look(owner));
        }, null, new Look.Answer<Found>() {
            @Override public void done(Found found) {
                apps = found.apps;
                parts = found.parts;
                redraw();
            }
            @Override public void failed(String code) {
                failed = true;
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    @Override public void paused() {
        if (list != null) list.removeCallbacks(filterTick);
        super.paused();
    }

    @Override public void leave() {
        if (list != null) list.removeCallbacks(filterTick);
        iconGen++;
        iconCache.clear();
        super.leave();
    }

    @Override public void closed() {
        iconLoader.shutdownNow();
        iconCache.clear();
        super.closed();
    }

    @Override public boolean back() {
        if (apps == null) return false;
        if (only && inside.stream().noneMatch(this::available)) {
            app.say(t("apps_only_none"), Ui.BAD);
            return true;
        }
        OpenNodes state = app.state();
        OpenNodes next = state.apps(only, String.join(",", outside), String.join(",", inside));
        if (next == state) return false;
        boolean reconnect = TunnelService.openSession() && (only != state.only || !next.packages().equals(state.packages()));
        if (!app.saveApps(next)) return true;
        app.onBackPressed();
        if (reconnect) app.confirm(t(TunnelService.lockdown() ? "saved" : "apps_gap"), t("apps_reconnect_now"),
            app::reconnect, () -> app.say(t("apps_reconnect"), Ui.WAIT));
        else app.say(t("saved"), Ui.GOOD);
        return true;
    }
}
