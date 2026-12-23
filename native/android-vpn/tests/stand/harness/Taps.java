package org.proxyworkbench.vpn;

import static org.junit.Assert.*;
import android.app.*;
import android.content.*;
import android.content.res.Configuration;
import android.os.Looper;
import android.os.SystemClock;
import android.view.*;
import android.widget.*;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.junit.*;
import org.junit.runner.RunWith;
import org.robolectric.*;
import org.robolectric.android.controller.ActivityController;
import org.robolectric.annotation.*;
import org.robolectric.shadows.*;
import stand.StandRunner;

/** Touches everything that can be touched, on every page and in every state, twice, with a rotation and the way back in between. */
@RunWith(StandRunner.class)
@Config(sdk = 35, qualifiers = "ru-w392dp-h872dp-port-night-mdpi")
@GraphicsMode(GraphicsMode.Mode.NATIVE)
@LooperMode(LooperMode.Mode.PAUSED)
public final class Taps {
    static final List<String> broken = Collections.synchronizedList(new ArrayList<>());
    static String at = "";
    private ActivityController<MainActivity> control;
    private MainActivity app;
    private int taps;

    static void note(String thread, Throwable e) {
        StringBuilder text = new StringBuilder(at + " [" + thread + "] ");
        for (Throwable t = e; t != null; t = t.getCause()) {
            text.append(t.getClass().getName()).append(": ").append(t.getMessage()).append('\n');
            int shown = 0;
            for (StackTraceElement line : t.getStackTrace()) if (shown < 14 && !line.getClassName().startsWith("org.robolectric") && !line.getMethodName().startsWith("$$")) { text.append("    ").append(line).append('\n'); shown++; }
        }
        String all = text.toString(), key = all.substring(all.indexOf(']'));
        synchronized (broken) { for (String old : broken) if (old.substring(old.indexOf(']')).equals(key)) return; broken.add(all); }
        System.out.println("BROKEN " + all);
    }

    void run(long ms) {
        try { ShadowLooper.idleMainLooper(ms, TimeUnit.MILLISECONDS); }
        catch (Throwable e) { note("main", e); }
    }

    private final android.graphics.RenderNode record = new android.graphics.RenderNode("page");
    /** The recording canvas of a real window, which refuses what a GPU cannot draw, without the pixels. */
    void draw() {
        try {
            View decor = app.getWindow().getDecorView();
            record.setPosition(0, 0, decor.getWidth(), decor.getHeight());
            decor.draw(record.beginRecording());
        } catch (Throwable e) { note("draw", e); }
        finally { if (record.hasDisplayList() || true) try { record.endRecording(); } catch (IllegalStateException none) { } }
    }

    void collect(View view, List<View> found) {
        if (view.getVisibility() != View.VISIBLE) return;
        if (view.isClickable() && view.isEnabled() && view.getWidth() > 0) found.add(view);
        if (view instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) view).getChildCount(); i++) collect(((ViewGroup) view).getChildAt(i), found);
    }
    List<View> all() { List<View> found = new ArrayList<>(); collect(app.getWindow().getDecorView(), found); return found; }

    void touch(View view) {
        taps++;
        try {
            view.requestRectangleOnScreen(new android.graphics.Rect(0, 0, view.getWidth(), view.getHeight()), true);
            run(20);
            int[] place = new int[2];
            view.getLocationInWindow(place);
            float x = place[0] + view.getWidth() / 2f, y = place[1] + view.getHeight() / 2f;
            View decor = app.getWindow().getDecorView();
            if (y < 0 || y >= decor.getHeight()) { view.performClick(); return; }
            long now = SystemClock.uptimeMillis();
            MotionEvent down = MotionEvent.obtain(now, now, MotionEvent.ACTION_DOWN, x, y, 0);
            decor.dispatchTouchEvent(down);
            run(60);
            MotionEvent up = MotionEvent.obtain(now, SystemClock.uptimeMillis(), MotionEvent.ACTION_UP, x, y, 0);
            decor.dispatchTouchEvent(up);
        } catch (Throwable e) { note("main", e); }
    }

    void rotate(int orientation) {
        try {
            Configuration next = new Configuration(app.getResources().getConfiguration());
            next.orientation = orientation;
            app.onConfigurationChanged(next);
        } catch (Throwable e) { note("main", e); }
    }

    Screen page(String name) {
        switch (name) {
            case "HomeScreen": return null;
            case "CountriesScreen": return new CountriesScreen();
            case "CountryScreen": return new CountryScreen("DE");
            case "SignInScreen": return new SignInScreen();
            case "KeyScreen": return app.state().nodes.isEmpty() ? null : new KeyScreen(app.state().nodes.get(0).key);
            case "ReviewScreen": return new ReviewScreen(OpenNodes.parse("1.2.3.4:80:bob:word"), null);
            default: return MoreScreen.page(name);
        }
    }

    void go(String state, String name) {
        if (app.preview != null) app.dismissPreview();
        app.home("", Ui.IDLE);
        run(30);
        if (name.equals("CountriesScreen")) app.tab(1);
        else if (name.equals("MoreScreen")) app.tab(2);
        else if (page(name) != null) app.open(page(name));
        run(60);
        draw();
        run(700);
        draw();
    }

    static final String[] PAGES = {"HomeScreen", "CountriesScreen", "MoreScreen", "AddScreen", "WhyScreen", "AppsScreen", "RoutesScreen", "AutoScreen", "LanguageScreen", "SupportScreen",
        "ExpertScreen", "UpdateScreen", "GiveScreen", "KeysScreen", "KeyScreen", "ReviewScreen", "NoKeyScreen", "ReportScreen", "ReceiveScreen", "EntryScreen", "ScanScreen", "PoolScreen", "FirstScreen",
        "ServicesScreen", "ConnectionScreen", "ProxiesScreen", "CountryScreen", "SignInScreen",
        "ShieldScreen", "SafetyScreen", "RiskScreen", "LicencesScreen", "ProjectScreen", "MustScreen", "TorScreen", "WarpScreen", "LinkScreen"};

    void state(String state) throws Exception {
        Auto.killed();
        if (state.equals("on")) app = Auto.abroad();
        else {
            Auto.prefs().edit().clear().putBoolean("welcome", true).putBoolean("strangers", true).commit();
            if (state.equals("bare")) Auto.prefs().edit().remove("strangers").commit();
            app = Robolectric.buildActivity(MainActivity.class).setup().get();
        }
        run(50);
    }

    void every(String state) throws Exception {
        String only = String.valueOf(System.getenv("TAPS_PAGE"));
        if (!only.equals("null") && !Arrays.asList(PAGES).containsAll(Arrays.asList(only.split(",")))) throw new AssertionError("Unknown page in " + only);
        for (String name : PAGES) {
            if (!only.equals("null") && !Arrays.asList(only.split(",")).contains(name)) continue;
            at = state + " " + name;
            state(state);
            try { go(state, name); } catch (Throwable e) { note("main", e); continue; }
            int count = all().size();
            System.out.println("PAGE " + at + " " + app.top().getClass().getSimpleName() + " " + count + " controls");
            for (int i = 0; i < count; i++) for (int turn = 0; turn < 2; turn++) {
                at = state + " " + name + " #" + i + (turn == 0 ? "" : " again");
                state(state);
                try { go(state, name); } catch (Throwable e) { note("main", e); break; }
                List<View> views = all();
                if (i >= views.size()) break;
                View view = views.get(i);
                at += " " + (view instanceof TextView ? ((TextView) view).getText() : view.getContentDescription());
                touch(view);
                run(turn == 0 ? 400 : 40);
                draw();
                if (turn == 1) { views = all(); if (i < views.size()) touch(views.get(i)); run(300); }
                rotate(Configuration.ORIENTATION_LANDSCAPE);
                run(100);
                draw();
                rotate(Configuration.ORIENTATION_PORTRAIT);
                run(100);
                draw();
                try { if (app.top() != null && !(app.top() instanceof HomeScreen)) app.onBackPressed(); } catch (Throwable e) { note("main", e); }
                run(300);
            }
        }
    }

    @Before public void begin() throws Exception {
        Thread.setDefaultUncaughtExceptionHandler((thread, e) -> note(thread.getName(), e));
        new Auto().begin();
    }
    void end() { System.out.println("TAPS " + taps + ", broken " + broken.size()); assertTrue(broken.size() + " different crashes", broken.isEmpty()); }

    /** The grip of the sheet, in every way a finger can use it. Closing takes the sheet away in the middle of the touch. */
    @Test public void grip() throws Exception {
        for (int pull : new int[]{0, 40, 900, -1}) {                // a tap, a short pull, a long one, and one that Android ends
            at = "grip " + pull;
            state("bare");
            app.open(new FirstScreen());
            run(700);
            View grip = null;
            for (View view : all()) if (view.getParent() instanceof ViewGroup && ((View) view.getParent()).getParent() instanceof ScrollView && ((ViewGroup) view.getParent()).getChildAt(0) == view) grip = view;
            assertNotNull(grip);
            View decor = app.getWindow().getDecorView();
            int[] place = new int[2];
            grip.getLocationInWindow(place);
            float x = place[0] + grip.getWidth() / 2f, y = place[1] + grip.getHeight() / 2f;
            long begun = SystemClock.uptimeMillis();
            try {
                decor.dispatchTouchEvent(MotionEvent.obtain(begun, begun, MotionEvent.ACTION_DOWN, x, y, 0));
                for (int i = 1; i <= 8; i++) {
                    run(30);
                    decor.dispatchTouchEvent(MotionEvent.obtain(begun, SystemClock.uptimeMillis(), MotionEvent.ACTION_MOVE, x, y + Math.max(0, pull) * i / 8f, 0));
                }
                run(pull == 40 ? 400 : 30);                         // a slow end, so that only the way counts
                if (pull == 40) for (int i = 0; i < 3; i++) { decor.dispatchTouchEvent(MotionEvent.obtain(begun, SystemClock.uptimeMillis(), MotionEvent.ACTION_MOVE, x, y + 40, 0)); run(60); }
                decor.dispatchTouchEvent(MotionEvent.obtain(begun, SystemClock.uptimeMillis(), pull < 0 ? MotionEvent.ACTION_CANCEL : MotionEvent.ACTION_UP, x, y + Math.max(0, pull), 0));
            } catch (Throwable e) { note("main", e); }
            run(900);
            assertEquals(at, pull == 0 || pull == 900, app.top() instanceof HomeScreen);
        }
        end();
    }

    @Test public void connected() throws Exception { every("on"); end(); }
    @Test public void off() throws Exception { every("off"); end(); }
    @Test public void bare() throws Exception { every("bare"); end(); }
}
