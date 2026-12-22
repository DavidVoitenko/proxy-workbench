// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.widget.CheckBox;
import java.text.Collator;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Map;
import java.util.Set;

/** Apps that never use this VPN, chosen by name. Banks and state services often refuse to work with one. */
final class AppsScreen extends Screen {
    private static final int LIMIT = 8; // of VpnRequest
    private Map<String, String> names; // package, label
    private final Set<String> chosen = new LinkedHashSet<>();
    private boolean failed;

    @Override String title() { return t("apps_title"); }

    @Override void build() {
        if (failed) {
            ui.button(page, t("again"), Ui.PRIMARY, () -> {
                failed = false;
                redraw();
            });
            return;
        }
        if (names == null) {
            ui.progress(page, t("apps_loading"), null);
            if (!working()) load();
            return;
        }
        ui.label(page, t("apps_limit", LIMIT), 16);
        ui.button(page, t("save"), Ui.PRIMARY, this::save);
        for (Map.Entry<String, String> row : names.entrySet()) {
            CheckBox box = ui.check(page, Lang.quoted(row.getValue()), chosen.contains(row.getKey()));
            box.setOnCheckedChangeListener((view, on) -> {
                if (!on) chosen.remove(row.getKey());
                else if (chosen.size() < LIMIT) chosen.add(row.getKey());
                else {
                    view.setChecked(false);
                    app.notice(t("apps_limit", LIMIT)); // here, and not at the top of a list of a hundred apps
                }
            });
        }
    }

    private void load() {
        for (String name : app.state().outside.split(",")) if (!name.trim().isEmpty()) chosen.add(name.trim());
        MainActivity owner = app;
        run(() -> {
            PackageManager manager = owner.getPackageManager();
            List<String[]> rows = new ArrayList<>();
            Set<String> known = new LinkedHashSet<>();
            // The manifest asks Android for the apps of the start screen only.
            for (ResolveInfo info : manager.queryIntentActivities(new Intent(Intent.ACTION_MAIN).addCategory(Intent.CATEGORY_LAUNCHER), 0)) {
                String name = info.activityInfo.packageName;
                if (!name.equals(owner.getPackageName()) && known.add(name)) rows.add(new String[]{name, String.valueOf(info.loadLabel(manager))});
            }
            for (String name : chosen) if (known.add(name)) rows.add(new String[]{name, name}); // no longer installed
            Collator order = Collator.getInstance();
            rows.sort((a, b) -> chosen.contains(a[0]) != chosen.contains(b[0]) ? (chosen.contains(a[0]) ? -1 : 1) : order.compare(a[1], b[1]));
            Map<String, String> result = new LinkedHashMap<>();
            for (String[] row : rows) result.put(row[0], row[1]);
            return result;
        }, null, new Look.Answer<Map<String, String>>() {
            @Override public void done(Map<String, String> found) {
                names = found;
                redraw();
            }
            @Override public void failed(String code) {
                failed = true;
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    private void save() {
        // Android routes whole user IDs. An app that shares one, or is switched off, cannot be left out.
        String packages = String.join(",", chosen);
        VpnRequest known = VpnRequest.open(new byte[0], packages, app.getPackageName(), android.os.Process.myUid(), new AndroidApps(app), 0);
        for (String name : chosen) if (!known.includes(name)) {
            app.say(t("apps_refused", Lang.quoted(names.get(name))), Ui.BAD);
            return;
        }
        OpenNodes next;
        try { next = app.state().details(String.join("\n", app.state().sites), packages); }
        catch (OpenNodes.Failure invalid) {
            app.say(Problem.text(invalid.code), Ui.BAD);
            return;
        }
        boolean running = TunnelService.openSession();
        if (!app.save(next)) return;
        app.onBackPressed();
        app.say(t(running ? "apps_reconnect" : "saved"), running ? Ui.WAIT : Ui.GOOD);
    }
}
