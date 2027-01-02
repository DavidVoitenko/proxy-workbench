// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.pictures;

import android.app.Instrumentation;
import android.content.Context;
import android.content.Intent;
import android.content.pm.ApplicationInfo;
import android.graphics.Bitmap;
import android.os.Bundle;
import android.os.SystemClock;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.widget.TextView;
import java.io.File;
import java.io.FileOutputStream;
import java.lang.reflect.Field;
import java.util.Calendar;
import java.util.concurrent.Callable;
import java.util.concurrent.FutureTask;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Moment;
import org.proxyworkbench.vpn.state.Progress;

/**
 * Takes the pictures of the website and of README inside the real app, in one language.
 *
 * Nothing leaves the phone. What a connection would have told the pages is put into the same fields by hand, see Invented. So
 * the pictures are the same each time, no server of anybody is asked, and nobody's address is ever in a picture. Only the test
 * package lets this in, see take.py.
 *
 * The names of these fields are in tests/android/test_phone_pictures.py too, so that a change of the app is noticed at once.
 */
public final class Show extends Instrumentation {
    private String code;
    private MainActivity app;
    private File folder;

    @Override public void onCreate(Bundle args) {
        super.onCreate(args);
        code = args.getString("code");
        start();
    }

    private interface Step { void run() throws Exception; }

    private <T> T ask(Callable<T> question) throws Exception {
        FutureTask<T> task = new FutureTask<>(question);
        runOnMainSync(task);
        return task.get();
    }

    private void main(Step step) throws Exception {
        ask(() -> {
            step.run();
            return null;
        });
    }

    private static Field field(Class<?> type, String name) throws Exception {
        Field field = type.getDeclaredField(name);
        field.setAccessible(true);
        return field;
    }

    private static void put(Class<?> type, Object owner, String name, Object value) throws Exception { field(type, name).set(owner, value); }

    // ---- What the pages are told ----

    /** Nobody looks for a server. */
    private static void rest() throws Exception {
        TunnelService.health = Health.OFF;
        TunnelService.exit = null;
        TunnelService.active = -1;
        put(TunnelService.class, null, "queued", null);
        put(AutoWay.class, AutoRun.view(), "current", null);
    }

    private static void search(Moment.Step step, int done, int total, float fraction) throws Exception {
        rest();
        put(AutoWay.class, AutoRun.view(), "current", AutoWay.Way.PUBLIC);
        Progress progress = AutoRun.progress();
        put(Progress.class, progress, "step", step);
        put(Progress.class, progress, "done", done);
        put(Progress.class, progress, "total", total);
        put(Progress.class, progress, "fraction", fraction);
    }

    /** `seconds`: how long it has lasted. */
    private static void connected(Context context, int seconds) throws Exception {
        rest();
        TunnelService.health = Invented.health(SystemClock.elapsedRealtime() - seconds * 1000L);
        TunnelService.exit = Invented.exit();
        TunnelService.active = 0;
        put(TunnelService.class, null, "queued", Invented.request(context.getPackageName()));
    }

    private static void countries() throws Exception {
        Calendar noon = Calendar.getInstance();
        noon.set(Calendar.HOUR_OF_DAY, 11);
        noon.set(Calendar.MINUTE, 40);
        put(Known.class, null, "finds", Invented.working(System.currentTimeMillis()));
        put(Known.class, null, "atlas", Invented.lists(noon.getTimeInMillis()));
        Model.trimMemory();
    }

    // ---- The pictures ----

    /** The meter would overwrite the speed with that of a phone without a network. */
    private void draw() throws Exception {
        app.top().refresh();
        Model.unwatch();
        put(Model.class, null, "rate", Invented.speed());
        app.top().refresh();
        today(app.getWindow().getDecorView());
    }

    /** "Today: quiet" is true here and looks like a fault beside a speed. */
    private static boolean today(View view) {
        String word = Lang.t("ui_today"), text = view instanceof TextView ? ((TextView) view).getText().toString() : "";
        if (text.contains(word) && text.indexOf('\u00B7') > 0) {
            ((TextView) view).setText(word + " \u00B7 " + Lang.size(412L << 20));
            return true;
        }
        if (view instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) view).getChildCount(); i++) if (today(((ViewGroup) view).getChildAt(i))) return true;
        return false;
    }

    /** The bar that shows how far a page is scrolled fades away on a phone, and stays where nothing may move. */
    private static void still(View view) {
        view.setVerticalScrollBarEnabled(false);
        view.invalidate();
        if (view instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) view).getChildCount(); i++) still(((ViewGroup) view).getChildAt(i));
    }

    private void take(String name) throws Exception {
        waitForIdleSync();
        main(() -> still(app.getWindow().getDecorView()));
        SystemClock.sleep(name.equals("countries") ? 1800 : 450); // a long page shows its bar for a second
        Bitmap seen = null;
        for (int attempt = 0; attempt < 5 && seen == null; attempt++) {
            seen = getUiAutomation().takeScreenshot();
            if (seen == null) SystemClock.sleep(400);
        }
        if (seen == null) throw new IllegalStateException("Android gives no picture of " + name);
        try (FileOutputStream file = new FileOutputStream(new File(folder, name + ".png"))) { seen.compress(Bitmap.CompressFormat.PNG, 100, file); }
        seen.recycle();
    }

    private void page(Screen screen) throws Exception {
        main(() -> app.open(screen));
        waitForIdleSync();
    }

    private void walk(Context context) throws Exception {
        for (long end = SystemClock.elapsedRealtime() + 30_000; Look.link(context) == null; SystemClock.sleep(500))
            if (SystemClock.elapsedRealtime() > end) throw new IllegalStateException("The phone has no Wi-Fi, and every page would say so");
        Locales.choose(context, code);
        // The first page and the question about shared servers have been answered.
        context.getSharedPreferences("screen", Context.MODE_PRIVATE).edit().putBoolean("welcome", true).putBoolean("strangers", true).putString("theme", "dark").commit();
        main(Show::rest);
        put(Known.class, null, "warmNext", Long.MAX_VALUE); // the lists are not to be read while the pictures are taken
        app = (MainActivity) startActivitySync(new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK));
        main(() -> {
            // Nobody but this test draws the pages anew, and the window may be seen here.
            TunnelService.changed = null;
            app.getWindow().clearFlags(WindowManager.LayoutParams.FLAG_SECURE);
        });
        SystemClock.sleep(1500);
        main(() -> app.top().refresh());
        take("off");
        main(() -> { search(Moment.Step.NETWORK, 0, 0, .06f); app.top().refresh(); });
        take("search-1");
        main(() -> { search(Moment.Step.SERVERS, 38, 214, .31f); app.top().refresh(); });
        take("search-2");
        main(() -> { search(Moment.Step.SERVERS, 147, 214, .58f); app.top().refresh(); });
        take("search-3");
        main(() -> { search(Moment.Step.SITES, 0, 0, .86f); app.top().refresh(); });
        take("search-4");
        main(() -> { connected(context, 1); draw(); });
        take("on-1");
        main(() -> { connected(context, 31); draw(); });
        take("on");
        main(() -> {
            countries();
            put(Known.class, null, "loading", true);    // the page would ask the network for the lists
            app.tab(1);
            put(Known.class, null, "loading", false);
            app.top().refresh();
        });
        take("countries");
        main(() -> { rest(); app.home("", 0); });
        page(new AddScreen());
        take("own-proxy");
        main(app::finish);
    }

    @Override public void onStart() {
        Context context = getTargetContext();
        Bundle result = new Bundle();
        try {
            if (!"org.proxyworkbench.vpn.test".equals(context.getPackageName())
                || (context.getApplicationInfo().flags & ApplicationInfo.FLAG_TEST_ONLY) == 0) throw new IllegalStateException("Only the test package");
            if (!Locales.CODES.contains(code)) throw new IllegalArgumentException("The app does not speak " + code);
            folder = new File(context.getExternalFilesDir(null), "pictures/" + code);
            if (!folder.isDirectory() && !folder.mkdirs()) throw new IllegalStateException("No folder for the pictures");
            walk(context);
            result.putString("pictures", "ready");
        } catch (Throwable failure) {
            Throwable cause = failure.getCause() == null ? failure : failure.getCause();
            result.putString("pictures", cause + " at " + (cause.getStackTrace().length == 0 ? "?" : cause.getStackTrace()[0]));
        }
        finish(0, result);
    }
}
