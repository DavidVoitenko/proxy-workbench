// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.settings;

import android.content.Intent;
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
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * Apps with their own icons and a switch. All of them use this VPN but those that are turned off here: banks and
 * state services often refuse to work with one.
 */
public final class AppsScreen extends Screen {
    private static final int PORTION = 30;

    private static final class App {
        final String name;
        final Drawable icon;
        App(String name, Drawable icon) {
            this.name = name;
            this.icon = icon;
        }
    }

    private Map<String, App> apps;                              // by package
    private final Set<String> outside = new LinkedHashSet<>();
    private String saved, query = "";
    private boolean failed;
    private LinearLayout list;
    private int shown;

    @Override public String title() { return t("more_apps"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        if (failed) {
            p.art(page, "empty", 220);
            p.main(page, t("help_retry"), () -> {
                failed = false;
                redraw();
            });
            p.calm();
            return;
        }
        if (apps == null) {
            p.busy(page, t("apps_loading"), null);
            p.calm();
            if (!working()) load();
            return;
        }
        p.lead(page, t("apps_lead"), false);
        Parts.Field search = p.new Field(page, "search", t("apps_search"), t("apps_search"), false);
        search.edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.search();
        search.edit.setText(query);
        list = p.column(page);
        fill(p);
        search.edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                query = text.toString().trim();
                fill(p);
            }
        });
    }

    private void fill(Parts p) {
        list.removeAllViews();
        List<String> found = new ArrayList<>();
        String wanted = query.toLowerCase(Locale.getDefault());
        for (Map.Entry<String, App> row : apps.entrySet())
            if (row.getValue().name.toLowerCase(Locale.getDefault()).contains(wanted) || row.getKey().contains(wanted)) found.add(row.getKey());
        if (found.isEmpty()) {
            p.art(list, "empty", 190);
            p.lead(list, t("apps_none"), true);
            return;
        }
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
            list.removeView(more[0]);
            portion(p, group, found);
        });
    }

    private void row(Parts p, LinearLayout group, String name) {
        App found = apps.get(name);
        LinearLayout row = p.bare(group, null);
        ImageView icon = new ImageView(app);
        icon.setImageDrawable(found.icon != null ? found.icon : p.line("apps", 30, ui.muted()));
        icon.setImportantForAccessibility(android.view.View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(icon, new LinearLayout.LayoutParams(p.dp(44), p.dp(44)));
        LinearLayout text = p.text(row, Lang.quoted(found.name), outside.contains(name) ? t("apps_direct") : "");
        p.toggle(row, !outside.contains(name), on -> {
            if (!on && outside.size() >= VpnRequest.APART) {
                app.notice(t("apps_limit", VpnRequest.APART)); // here, and not at the top of a list of a hundred apps
                return false;
            }
            // Android routes whole user IDs. An app that shares one, or is switched off, cannot be left out.
            if (!on && !VpnRequest.open(new byte[0], name, app.getPackageName(), android.os.Process.myUid(), new AndroidApps(app), 0).includes(name)) {
                app.notice(t("apps_refused", Lang.quoted(found.name)));
                return false;
            }
            if (on) outside.remove(name);
            else outside.add(name);
            if (text.getChildCount() > 1) text.removeViewAt(1);
            if (!on) p.words(text, t("apps_direct"), 16, 400, ui.muted()).setPadding(0, p.dp(4), 0, 0);
            return true;
        });
    }

    private void load() {
        saved = app.state().outside;
        for (String name : saved.split(",")) if (!name.trim().isEmpty()) outside.add(name.trim());
        MainActivity owner = app;
        run(() -> {
            PackageManager manager = owner.getPackageManager();
            List<Object[]> rows = new ArrayList<>();
            Set<String> known = new LinkedHashSet<>();
            // The manifest asks Android for the apps of the start screen only.
            for (ResolveInfo info : manager.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) {
                String name = info.activityInfo.packageName;
                if (!name.equals(owner.getPackageName()) && known.add(name)) rows.add(new Object[]{name, String.valueOf(info.loadLabel(manager)), info.loadIcon(manager)});
            }
            for (String name : outside) if (known.add(name)) rows.add(new Object[]{name, name, null}); // no longer installed
            Collator order = Collator.getInstance();
            rows.sort((a, b) -> outside.contains((String) a[0]) != outside.contains((String) b[0]) ? (outside.contains((String) a[0]) ? -1 : 1)
                : order.compare((String) a[1], (String) b[1]));
            Map<String, App> result = new LinkedHashMap<>();
            for (Object[] row : rows) result.put((String) row[0], new App((String) row[1], (Drawable) row[2]));
            return result;
        }, null, new Look.Answer<Map<String, App>>() {
            @Override public void done(Map<String, App> found) {
                apps = found;
                redraw();
            }
            @Override public void failed(String code) {
                failed = true;
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    /** Every switch counts from the moment when the person leaves the page. */
    @Override public boolean back() {
        String packages = String.join(",", outside);
        if (apps == null || packages.equals(saved)) return false;
        OpenNodes next;
        try { next = app.state().details(String.join("\n", app.state().sites), packages); }
        catch (OpenNodes.Failure invalid) {
            app.say(Problem.text(invalid.code), Ui.BAD);
            saved = packages; // the next step back leads out
            return true;
        }
        boolean running = TunnelService.openSession();
        saved = packages;
        if (!app.save(next)) return true;
        app.onBackPressed();
        app.say(t(running ? "apps_reconnect" : "saved"), running ? Ui.WAIT : Ui.GOOD);
        return true;
    }
}
