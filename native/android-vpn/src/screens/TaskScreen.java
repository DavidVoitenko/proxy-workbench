// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.graphics.Rect;
import android.view.View;
import android.widget.LinearLayout;
import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.check.ServiceDesk;
import org.proxyworkbench.vpn.check.Services;
import org.proxyworkbench.vpn.screens.settings.ServicesScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Task;
import org.proxyworkbench.vpn.search.TaskStore;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Lets the person choose what the connection is for and starts looking for a fitting server when connected. */
public final class TaskScreen extends Screen {
    private String drawn;
    private boolean playMark, follow;

    @Override public String title() { return t("task_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);

        Task.Kind current = TaskStore.get(app);
        boolean searching = AutoRun.taskRunning();
        boolean missed = AutoRun.taskMissed(app);
        boolean metered = Model.metered(app);
        boolean animateNow = playMark;
        playMark = false;

        p.lead(page, t("task_lead"), false);

        for (Task.Kind kind : Task.Kind.values()) {
            boolean chosen = kind == current;
            LinearLayout row = p.answer(page, kind.icon(), null, t(kind.titleKey()), t(kind.hintKey()),
                "", chosen, animateNow && chosen, () -> choose(kind));
            row.setFocusedByDefault(chosen);
        }

        if (searching) {
            p.busy(page, t("task_searching"), () -> AutoRun.cancel(app));
        } else if (missed) {
            p.hint(page, "help", t("task_fallback"), Parts.AMBER);
        }
        // On a small screen the answer to the choice stands below the edge. Nobody would see that something has begun.
        if (follow && (searching || missed)) {
            View answer = page.getChildAt(page.getChildCount() - 1);
            page.post(() -> page.post(() -> {
                if (answer.isAttachedToWindow()) answer.requestRectangleOnScreen(new Rect(0, 0, answer.getWidth(), answer.getHeight() + ui.dp(12)), !Ui.motion());
            }));
        }

        if (current == Task.Kind.AI) {
            List<String> ticked = new ArrayList<>();
            for (Services.Row row : ServiceDesk.rows(app)) {
                if (row.needed) ticked.add(row.name);
            }
            LinearLayout group = p.group(page);
            String hint = ticked.isEmpty() ? t("task_ai_pick") : String.join(" \u00B7 ", ticked);
            p.row(group, "spark", Parts.PURPLE, t("ai_title"), hint, "", () -> app.open(new ServicesScreen()));
        }

        if (current == Task.Kind.VIDEO && metered) {
            p.note(page, t("task_metered_note"));
        }

        drawn = snapshot(current, searching, missed, metered);
    }

    private void choose(Task.Kind kind) {
        if (!app.readable()) return;
        if (kind == Task.Kind.AI && ServiceDesk.ticked(app).isEmpty()) {
            // Nobody needs all of them, and hardly any server opens all. First the question which ones.
            TaskStore.set(app, kind);
            app.open(new ServicesScreen());
            return;
        }
        playMark = follow = true;
        AutoRun.forTask(app, kind);
        if (app.top() == this) redrawHere();
    }

    private String snapshot(Task.Kind current, boolean searching, boolean missed, boolean metered) {
        StringBuilder sb = new StringBuilder();
        sb.append(current.id).append(':').append(searching).append(':').append(missed).append(':').append(metered);
        if (current == Task.Kind.AI) {
            for (Services.Row row : ServiceDesk.rows(app)) {
                if (row.needed) sb.append(':').append(row.id);
            }
        }
        return sb.toString();
    }

    @Override public void refresh() {
        if (drawn == null || app == null || app.top() != this) return;
        Task.Kind current = TaskStore.get(app);
        boolean searching = AutoRun.taskRunning();
        boolean missed = AutoRun.taskMissed(app);
        boolean metered = Model.metered(app);
        String next = snapshot(current, searching, missed, metered);
        if (!next.equals(drawn)) page.post(() -> {
            if (app != null && app.top() == this) redrawHere();
        });
    }

    @Override public boolean awake() { return AutoRun.taskRunning(); }
}
