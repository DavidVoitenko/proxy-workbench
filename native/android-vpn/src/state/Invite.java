// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.content.pm.ApplicationInfo;
import android.content.pm.InstallSourceInfo;
import android.content.pm.PackageManager;
import android.graphics.Rect;
import android.graphics.drawable.Drawable;
import android.net.Uri;
import android.os.Build;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewTreeObserver;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.screens.LinkScreen;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * What the main page says about GitHub, below everything else and only while sites open: once in a lifetime a small invitation,
 * and in the very first connection one line for a copy that somebody has handed over. Project has the rules. The number
 * of connections, up to three, stays in a private file of this phone, and an answer deletes it.
 */
public final class Invite {
    private static final int ENOUGH = 3;
    private static final long LOOK_MS = 4_000;
    private static boolean counted;     // the connection of now
    private static boolean placed;      // the invitation, in the connection of now. It stays until that one ends
    private static Runnable later;
    private static View.OnAttachStateChangeListener laterAttach;

    private Invite() { }

    /** Removes any pending delayed invite callback bound to this view. */
    public static void cancel(View foot) {
        if (later != null && foot != null) foot.removeCallbacks(later);
        if (laterAttach != null && foot != null) foot.removeOnAttachStateChangeListener(laterAttach);
        later = null;
        laterAttach = null;
    }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences("project", Context.MODE_PRIVATE); }

    /** The browser shows the page. The person decides there. */
    public static void open(MainActivity app, String address) {
        app.launch(new Intent(Intent.ACTION_VIEW, Uri.parse(address)), -1, "error_generic");
    }

    /** From the main page, each time when it has drawn its parts for a state anew. */
    public static void below(MainActivity app, Ui ui, LinearLayout foot, Moment.Now now) {
        cancel(foot);
        if (now.state == Moment.State.WEAK) return; // the same connection is being brought back
        if (now.state != Moment.State.CONNECTED || now.since == 0) {
            counted = placed = false;
            return;
        }
        SharedPreferences memory = memory(app);
        if (memory.getBoolean("over", false) && !placed || (app.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) != 0) return;
        int worked = memory.getInt("worked", 0);
        if (worked + (counted ? 0 : 1) == 1 && handed(app)) line(app, ui, foot);
        long rest = Project.HELD_MS - (SystemClock.elapsedRealtime() - now.since);
        if (counted || rest <= 0) offer(app, ui, foot, now);
        else {
            Runnable task = new Runnable() {
                @Override public void run() {
                    if (later != this) return;
                    cancel(foot);
                    Moment.Now then = Model.now(app);
                    if (then.since == now.since && foot.isAttachedToWindow()) offer(app, ui, foot, then);
                }
            };
            View.OnAttachStateChangeListener detach = new View.OnAttachStateChangeListener() {
                @Override public void onViewAttachedToWindow(View view) { }
                @Override public void onViewDetachedFromWindow(View view) {
                    if (later == task) cancel(view);
                }
            };
            later = task;
            laterAttach = detach;
            foot.addOnAttachStateChangeListener(detach);
            foot.postDelayed(task, rest);
        }
    }

    private static void offer(MainActivity app, Ui ui, LinearLayout foot, Moment.Now now) {
        SharedPreferences memory = memory(app);
        int worked = memory.getInt("worked", 0);
        if (!counted) {
            counted = true;
            SharedPreferences.Editor change = memory.edit();
            if (worked < ENOUGH) change.putInt("worked", ++worked);
            change.apply();
        }
        if (now.reason != null || now.cut) return; // something is wrong, so this is no moment for a request
        if (!placed && !Project.due(worked, java.util.TimeZone.getDefault().getID(), false)) return;
        if (placed || !foot.isLaidOut()) card(app, ui, foot);
        else away(foot, () -> {
            Moment.Now then = Model.now(app);
            if (then.since == now.since && then.reason == null && !then.cut && foot.isAttachedToWindow() && !memory.getBoolean("over", false)) card(app, ui, foot);
        });
    }

    /** The card moves what is above it. Nothing may move under a finger, so a page that somebody looks at gets it when that person looks away. */
    private static void away(View page, Runnable action) {
        if (!page.hasWindowFocus()) {
            action.run();
            return;
        }
        ViewTreeObserver window = page.getViewTreeObserver();
        ViewTreeObserver.OnWindowFocusChangeListener listener = new ViewTreeObserver.OnWindowFocusChangeListener() {
            @Override public void onWindowFocusChanged(boolean focus) {
                if (focus) return;
                if (window.isAlive()) window.removeOnWindowFocusChangeListener(this);
                action.run();
            }
        };
        window.addOnWindowFocusChangeListener(listener);
        page.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View view) { }
            @Override public void onViewDetachedFromWindow(View view) {
                view.removeOnAttachStateChangeListener(this);
                ViewTreeObserver now = view.getViewTreeObserver();
                if (now.isAlive()) now.removeOnWindowFocusChangeListener(listener);
                if (window.isAlive()) window.removeOnWindowFocusChangeListener(listener);
            }
        });
    }

    private static void over(Context context) { memory(context).edit().clear().putBoolean("over", true).apply(); }

    private static void card(MainActivity app, Ui ui, LinearLayout foot) {
        if (foot.findViewWithTag("invite") != null) return;
        placed = true;
        LinearLayout card = ui.card(foot);
        card.setTag("invite");
        card.setPadding(ui.dp(16), ui.dp(14), ui.dp(16), ui.dp(4));
        card.setLayoutParams(Ui.wide(ui.dp(16)));
        LinearLayout row = ui.horizontal(card, 0);
        row.setGravity(Gravity.TOP);
        ImageView star = new ImageView(app);
        Drawable sign = ui.line("star");
        sign.setTint(ui.amber());
        star.setImageDrawable(sign);
        star.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        row.addView(star, new LinearLayout.LayoutParams(ui.dp(26), ui.dp(26)));
        LinearLayout words = Face.words(ui, row);
        TextView request = ui.type(words, Lang.t("invite_text"), 18, 600);
        TextView open = ui.type(words, Lang.t("invite_public"), 15, 400);
        open.setTextColor(ui.muted());
        open.setPadding(0, ui.dp(6), 0, 0);
        Button go = ui.button(card, Lang.t("project_star"), Ui.TONAL, () -> answer(app, card, () -> open(app, Project.PAGE)));
        go.setTextSize(17);
        go.setLayoutParams(Ui.wide(ui.dp(14)));
        LinearLayout pair = ui.horizontal(card, 2);
        if (ui.large()) pair.setOrientation(LinearLayout.VERTICAL);
        quiet(ui, pair, "project_tell", () -> answer(app, card, () -> app.open(new LinkScreen())));
        quiet(ui, pair, "invite_later", () -> answer(app, card, () -> { }));
        look(card, request, () -> over(app));
    }

    private static void quiet(Ui ui, LinearLayout pair, String name, Runnable action) {
        Button button = ui.quiet(pair, Lang.t(name), action);
        button.setTextSize(16);
        button.setLayoutParams(ui.large() ? Ui.wide(0) : Ui.share());
    }

    /** Any answer is the last one. */
    private static void answer(MainActivity app, View card, Runnable action) {
        placed = false;
        over(app);
        if (card.getParent() != null) ((ViewGroup) card.getParent()).removeView(card);
        action.run();
    }

    /**
     * On a low screen the card lies below the edge, and the app may be in the background. As long as nobody had some seconds
     * for the request or for most of the card, it has not been there.
     */
    private static void look(View card, View request, Runnable then) {
        Runnable check = new Runnable() {
            private boolean done;
            @Override public void run() {
                if (done || !card.hasWindowFocus() || !asked(request) && !asked(card)) return; // of a tall card the buttons may be all that is there
                done = true;
                then.run();
            }
        };
        Runnable soon = () -> {
            card.removeCallbacks(check);
            card.postDelayed(check, LOOK_MS);
        };
        ViewTreeObserver.OnScrollChangedListener scrolled = soon::run;
        ViewTreeObserver.OnWindowFocusChangeListener returned = focus -> soon.run();
        ViewTreeObserver window = card.getViewTreeObserver();
        window.addOnScrollChangedListener(scrolled);
        window.addOnWindowFocusChangeListener(returned);
        card.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
            @Override public void onViewAttachedToWindow(View view) { }
            @Override public void onViewDetachedFromWindow(View view) {
                view.removeCallbacks(check);
                ViewTreeObserver now = view.getViewTreeObserver(); // the first one is of no use when the page came before its window
                now.removeOnScrollChangedListener(scrolled);
                now.removeOnWindowFocusChangeListener(returned);
            }
        });
        soon.run();
    }

    private static boolean asked(View part) {
        Rect there = new Rect();
        return Project.asked(part.getGlobalVisibleRect(there) ? there.height() : 0, part.getHeight());
    }

    private static void line(MainActivity app, Ui ui, LinearLayout foot) {
        TextView line = ui.type(foot, Lang.t("project_source"), ui.compact() ? 15 : 16, 500);
        line.setTextColor(ui.ink());
        line.setGravity(Gravity.CENTER);
        line.setPadding(ui.dp(8), ui.dp(10), ui.dp(8), ui.dp(4));
        LinearLayout.LayoutParams middle = new LinearLayout.LayoutParams(-2, -2);
        middle.gravity = Gravity.CENTER_HORIZONTAL;
        middle.topMargin = ui.dp(6);
        line.setLayoutParams(middle);
        ui.touch(line, () -> open(app, Project.VERSIONS));
    }

    private static boolean handed(Context context) {
        String own = context.getPackageName();
        try {
            if (Build.VERSION.SDK_INT >= 30) return Source.handed(context.getPackageManager(), own);
            return Project.handed(context.getPackageManager().getInstallerPackageName(own), 0);
        } catch (PackageManager.NameNotFoundException | RuntimeException unknown) {
            return false;
        }
    }

    /** Android 11 and later know who has installed the app, and Android 13 what the file was. */
    private static final class Source {
        static boolean handed(PackageManager packages, String own) throws PackageManager.NameNotFoundException {
            InstallSourceInfo info = packages.getInstallSourceInfo(own);
            return Project.handed(info.getInstallingPackageName(), Build.VERSION.SDK_INT >= 33 ? info.getPackageSource() : 0);
        }
    }
}
