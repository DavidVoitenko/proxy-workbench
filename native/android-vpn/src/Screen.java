// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.widget.LinearLayout;

/** One page. MainActivity keeps a stack of them, and only the top one has views and work. */
abstract class Screen {
    /** Work that may take long. It runs on its own thread and reports a Failure with a known code. */
    interface Work<T> { T run() throws Exception; }

    MainActivity app;
    Ui ui;
    LinearLayout page;
    private final Handler main = new Handler(Looper.getMainLooper());
    private int turn;           // of the work whose result is still wanted
    private Runnable stop;      // ends that work early

    /** The heading. TalkBack reads it when the page opens. */
    abstract String title();

    /** Fills `page`. Called again after a rotation of the system language, of the theme or of the font. */
    abstract void build();

    /** The state of the VPN may have changed. */
    void refresh() { }

    /**
     * The name for MoreScreen.page(), or null for a page with somebody's keys or answers. A cheap phone often
     * stops the app while the person looks for a file, and must come back to the same page.
     */
    String saved() { return getClass().getSimpleName(); }

    /** The page is covered by another one, closed, or the person left the app. Ends work. */
    void leave() { forget(); }

    /** The page will not come back. Files and secrets are let go here. */
    void closed() { }

    /** True when the page used the button Back itself. */
    boolean back() { return false; }

    /** The app itself goes to the background, before leave(). */
    void paused() { }

    /** The person is back in the app. */
    void resumed() { }

    /** The phone was turned. The controls fit by themselves, a picture may need another size. */
    void turned() { }

    /** The screen of the phone must stay on, because work on this page ends when the person leaves the app. */
    boolean awake() { return working(); }

    /** A document that the person chose after app.pick(). */
    void picked(Uri document) { }

    /** The answer to a request for the camera. */
    void allowed(boolean granted) { }

    /** Draws the page again from its fields. A message about an earlier step is gone, so say a new one after this. */
    final void redraw() {
        if (app == null || app.top() != this) return;
        app.say("", Ui.IDLE);
        app.show(this);
    }

    /** The same for a small change further down, which the person must still see. */
    final void redrawHere() {
        if (app == null || app.top() != this) return;
        int place = app.place();
        redraw();
        app.place(place);
    }

    final String t(String name, Object... values) { return Lang.t(name, values); }

    /** A download says only that it failed. Without a network, or below another VPN, there is a better reason. */
    final String unreachable(String otherwise) {
        String link = Look.link(app);
        return link == null ? Problem.text("no_network") : link.equals("vpn") ? Problem.text("vpn_is_on") : otherwise;
    }

    boolean working() { return stop != null; }

    final void forget() {
        turn++;
        Runnable end = stop;
        stop = null;
        if (end != null) end.run();
        if (app != null) app.keepAwake();
    }

    /** Runs work in the background. The answer comes only while the person still waits for it on this page. */
    final <T> void run(Work<T> work, Runnable cancel, Look.Answer<T> then) {
        forget();
        app.say("", Ui.IDLE);
        int mine = turn;
        stop = cancel == null ? () -> { } : cancel;
        app.keepAwake();
        new Thread(() -> {
            T result = null;
            String code = null;
            try { result = work.run(); }
            catch (OpenNodes.Failure failure) { code = failure.code; }
            catch (Exception | OutOfMemoryError broken) { code = "failed"; } // no text of an exception reaches the log
            T found = result;
            String problem = code;
            main.post(() -> {
                if (mine != turn) return;
                stop = null;
                app.keepAwake();
                if (problem == null) then.done(found);
                else then.failed(problem);
            });
        }, "work").start();
    }

    /** The same for a question to the core, which has a thread of its own. */
    final void ask(Look look) {
        forget();
        stop = look::cancel;
        app.keepAwake();
    }

    /** Called first by the answer to a question. */
    final void answered() {
        stop = null;
        app.keepAwake();
    }
}
