// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.Configuration;
import android.graphics.Insets;
import android.net.Uri;
import android.net.VpnService;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.provider.Settings;
import android.view.DisplayCutout;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.ByteArrayInputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.channels.Channels;
import java.nio.channels.SeekableByteChannel;
import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.CountriesScreen;
import org.proxyworkbench.vpn.screens.EntryScreen;
import org.proxyworkbench.vpn.screens.FirstScreen;
import org.proxyworkbench.vpn.screens.HomeScreen;
import org.proxyworkbench.vpn.screens.MoreScreen;
import org.proxyworkbench.vpn.screens.MoveScreen;
import org.proxyworkbench.vpn.screens.Pages;
import org.proxyworkbench.vpn.screens.PauseSheet;
import org.proxyworkbench.vpn.screens.RiskScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.screens.SharedSiteScreen;
import org.proxyworkbench.vpn.screens.WelcomeScreen;
import org.proxyworkbench.vpn.screens.keys.FamilyScreen;
import org.proxyworkbench.vpn.screens.keys.LoadScreen;
import org.proxyworkbench.vpn.screens.keys.MovedScreen;
import org.proxyworkbench.vpn.screens.keys.OvpnScreen;
import org.proxyworkbench.vpn.screens.keys.PasswordScreen;
import org.proxyworkbench.vpn.screens.keys.KitScreen;
import org.proxyworkbench.vpn.screens.keys.ReceiveScreen;
import org.proxyworkbench.vpn.screens.keys.ReviewScreen;
import org.proxyworkbench.vpn.screens.keys.ScanScreen;
import org.proxyworkbench.vpn.screens.settings.UpdateScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.servers.FamilyAddress;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.Incoming;
import org.proxyworkbench.vpn.servers.KitFile;
import org.proxyworkbench.vpn.servers.OpenLinks;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.OvpnFile;
import org.proxyworkbench.vpn.servers.OpenStore;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Crash;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;
import org.proxyworkbench.vpn.state.Polish;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.state.Television;
import org.proxyworkbench.vpn.ui.Haptics;
import org.proxyworkbench.vpn.ui.Navigation;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.QuietScene;
import org.proxyworkbench.vpn.ui.Remote;
import org.proxyworkbench.vpn.ui.Sheet;
import org.proxyworkbench.vpn.ui.Theme;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** The only window: a stack of pages, the saved keys, the start of the VPN and everything that comes from outside. */
public final class MainActivity extends Activity {
    private static final int PICK = 1, PREPARE = 2, NOTIFY = 3, CAMERA = 4;
    private static final long UNSEEN_MS = 700;
    private final List<Screen> stack = new ArrayList<>();
    private Ui ui;
    private FrameLayout root;
    private ScrollView scroll;
    private Parts.Backdrop light;   // behind all pages
    private Remote remote;
    private boolean back;           // the page that comes was left before
    private Screen displayed;
    private Sheet sheet;
    private TextView banner;
    private String message = "";
    private int tone;
    private VpnRequest pending;
    private long asked;     // when Android was told to show its window
    private int refusals;   // one after another
    private boolean interrupted, typing;
    private final AppLock appLock = new AppLock();
    private final Runnable onChanged = this::refresh;
    public AlertDialog preview;
    public OpenStore store;        // null when the saved list cannot be read
    public String failure = "";    // why the last start did not work, for the main page
    public boolean locked;         // the same button may only fail again, so the settings of Android are offered too

    @Override protected void attachBaseContext(Context base) { super.attachBaseContext(Locales.wrap(base)); }

    @Override public void onCreate(Bundle state) {
        Theme.apply(this);
        super.onCreate(state);
        Crash.watch(this);
        Locales.load(this);
        DiscreetStore.reconcile(this);
        DiscreetStore.nameTask(this);
        // Keys, server names and passwords stay out of screenshots, recordings and the list of recent apps.
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        ui = new Ui(this);
        root = new FrameLayout(this);
        light = new Parts.Backdrop(ui);
        root.setBackground(light);
        // The language may be chosen here alone, and then the window still has the direction of the phone.
        root.setLayoutDirection(getResources().getConfiguration().getLayoutDirection());
        root.setClipToPadding(false);
        root.setClipChildren(false);
        remote = new Remote(ui, root);
        root.setOnApplyWindowInsetsListener((view, insets) -> {
            fit(view, insets);
            // Some televisions cut the edges of the picture off.
            int x = ui.dp(Television.SAFE_X), y = ui.dp(Television.SAFE_Y);
            if (ui.tv) view.setPadding(Math.max(view.getPaddingLeft(), x), Math.max(view.getPaddingTop(), y),
                Math.max(view.getPaddingRight(), x), Math.max(view.getPaddingBottom(), y));
            cover();
            return insets;
        });
        // Below the bars of the system, as Android 15 does for every app. Before it, the light of the page ended there in a straight line.
        if (Build.VERSION.SDK_INT >= 30) getWindow().setDecorFitsSystemWindows(false);
        else root.setSystemUiVisibility(root.getSystemUiVisibility() | View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN | View.SYSTEM_UI_FLAG_LAYOUT_HIDE_NAVIGATION
            // The style can ask for dark buttons of the system on light pages only since Android 8.1.
            | (Build.VERSION.SDK_INT < 27 && !ui.dark ? View.SYSTEM_UI_FLAG_LIGHT_NAVIGATION_BAR : 0));
        setContentView(root);
        // The root paints the whole ground itself, so the one of the window goes, but not before the first page stands there.
        root.getViewTreeObserver().addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {
            @Override public boolean onPreDraw() {
                root.getViewTreeObserver().removeOnPreDrawListener(this);
                root.postDelayed(() -> { if (!isDestroyed()) getWindow().setBackgroundDrawable(null); }, 300);
                return true;
            }
        });
        load();
        stack.add(new HomeScreen());
        ArrayList<String> pages = state == null ? null : state.getStringArrayList("pages");
        if (pages != null) for (String name : pages) {
            Screen page = MoreScreen.page(name);
            if (page == null) break;
            stack.add(page);
        }
        if (stack.size() == 1 && !getSharedPreferences("screen", MODE_PRIVATE).getBoolean("welcome", false)
                && idle() && !AutoRun.view().running()) stack.add(new WelcomeScreen());
        else if (stack.size() == 1 && state != null && state.getBoolean("countries")) stack.add(new CountriesScreen());
        show(top());
        appLock.prepareOnCreate(this, root, ui);
        if (state == null) {
            if (appLock.locked()) appLock.deferIfLocked(getIntent());
            else handle(getIntent());
        }
        root.post(() -> { if (!isFinishing() && !isDestroyed() && preview == null && !appLock.locked()) Crash.ask(this); });
    }

    private WindowInsets fit(View view, WindowInsets insets) {
        int left, top, right, bottom;
        if (Build.VERSION.SDK_INT >= 30) {
            Insets bars = insets.getInsets(WindowInsets.Type.systemBars() | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
            left = bars.left;
            top = bars.top;
            right = bars.right;
            bottom = bars.bottom;
            keyboard(insets.getInsets(WindowInsets.Type.ime()).bottom > 0);
        } else {
            left = insets.getSystemWindowInsetLeft();
            top = insets.getSystemWindowInsetTop();
            right = insets.getSystemWindowInsetRight();
            bottom = insets.getSystemWindowInsetBottom();
            keyboard(bottom > ui.dp(160)); // no bar of the system is as high
            DisplayCutout cutout = Build.VERSION.SDK_INT >= 28 ? insets.getDisplayCutout() : null;
            if (cutout != null) {
                left = Math.max(left, cutout.getSafeInsetLeft());
                top = Math.max(top, cutout.getSafeInsetTop());
                right = Math.max(right, cutout.getSafeInsetRight());
                bottom = Math.max(bottom, cutout.getSafeInsetBottom());
            }
        }
        view.setPadding(left, top, right, bottom);
        return insets;
    }

    /**
     * The keyboard takes half of the screen. Pictures step aside for it, and the page shows the field together with the button
     * below it, or somebody types a line and sees nothing to press.
     */
    private void keyboard(boolean open) {
        if (typing == open) return;
        typing = open;
        root.post(() -> {
            if (scroll == null || top().page == null) return;
            Parts.pictures(top().page, !typing);
            View field = getCurrentFocus();
            if (!typing || field == null) return;
            // Only the next layout knows how much room is left and where the field stands without the pictures.
            root.getViewTreeObserver().addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {
                @Override public boolean onPreDraw() {
                    root.getViewTreeObserver().removeOnPreDrawListener(this);
                    field.requestRectangleOnScreen(new android.graphics.Rect(0, -ui.dp(44), field.getWidth(), field.getHeight() + ui.dp(116)), true);
                    return true;
                }
            });
            root.requestLayout();
        });
    }

    @Override protected void onSaveInstanceState(Bundle state) {
        super.onSaveInstanceState(state);
        ArrayList<String> pages = new ArrayList<>();
        for (Screen screen : stack.subList(1, stack.size())) {
            if (screen.saved() == null) break;
            pages.add(screen.saved());
        }
        state.putBoolean("countries", top() instanceof CountriesScreen);
        state.putStringArrayList("pages", pages);
    }

    @Override protected void onStart() {
        super.onStart();
        TunnelService.changed = onChanged;
        TunnelService.syncRotate();
        AutoNetWatch.sync(this);
        TunnelService.settle(); // the person may come back from the settings of Android with another "Block connections without VPN"
        TunnelService.look();
        ReserveKeeper.consider(this);
        Known.preload(this);
        Known.warm(this, state());
        AutoUpdate.opened(this);
        appLock.onStart(this, root, ui, this::afterUnlock);
        if (!(top() instanceof HomeScreen)) top().resumed();
        if (interrupted) {
            interrupted = false;
            top().redraw();
            if (!top().working()) say(Lang.t("interrupted"), Ui.WAIT); // some pages start again by themselves
        }
        refresh();
    }

    @Override protected void onResume() {
        super.onResume();
        // A permission prompt can pause the page without ever stopping the activity.
        if (top() instanceof HomeScreen) top().resumed();
    }

    @Override protected void onPause() {
        dismissPreview();
        top().paused();
        super.onPause();
    }

    @Override protected void onStop() {
        appLock.onStop();
        if (TunnelService.changed == onChanged) TunnelService.changed = null;
        interrupted = top().working();
        top().leave();
        super.onStop();
    }

    @Override public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        if (level >= TRIM_MEMORY_UI_HIDDEN) {
            org.proxyworkbench.vpn.state.Model.trimMemory();
            Known.trimMemory(false);
        }
    }

    @Override protected void onDestroy() {
        if (TunnelService.changed == onChanged) TunnelService.changed = null;
        dismissPreview();
        org.proxyworkbench.vpn.state.Model.unwatch();
        top().leave();
        for (Screen screen : stack) screen.closed();
        displayed = null;
        super.onDestroy();
    }

    @Override public void onConfigurationChanged(Configuration next) {
        super.onConfigurationChanged(next);
        top().turned();
    }

    // ---- Pages ----

    public Screen top() { return stack.get(stack.size() - 1); }

    public boolean below(Class<? extends Screen> page) {
        return stack.size() > 1 && page.isInstance(stack.get(stack.size() - 2));
    }

    public void tab(int destination) {
        if (Navigation.tab(top()) == destination) { place(0); return; }
        if (destination == 0) { home("", Ui.IDLE); return; }
        Screen next = destination == 1 ? new CountriesScreen() : new MoreScreen();
        if (stack.size() == 1) open(next);
        else replace(next);
    }

    public void show(Screen screen) {
        int previous = Navigation.tab(displayed);
        int destination = Navigation.tab(screen);
        boolean overlay = screen instanceof FirstScreen;
        boolean changed = screen != displayed;
        // Restored sheets and sheets reached from a private page get a clean, inactive backdrop.
        if (overlay && sheet == null && !(displayed instanceof HomeScreen || displayed instanceof MoreScreen)) {
            show(stack.get(0));
            stack.get(0).leave();
        }
        if (sheet != null) root.removeView(sheet);
        boolean closing = sheet != null && !overlay;
        sheet = null;
        boolean animate = displayed != null && changed;
        displayed = screen;
        screen.app = this;
        screen.ui = ui;
        LinearLayout page = ui.column(null);
        screen.page = page;
        if (overlay) {
            root.getChildAt(0).setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
            ((android.view.ViewGroup) root.getChildAt(0)).setDescendantFocusability(android.view.ViewGroup.FOCUS_BLOCK_DESCENDANTS);
            View behind = root.getChildAt(0);
            if (Ui.motion()) behind.animate().scaleX(.964f).scaleY(.964f).translationY(ui.dp(6))
                .setInterpolator(Ui.EASE).setDuration(200).start();
            sheet = new Sheet(this, ui, page);
            root.addView(sheet);
            cover();
            scroll = sheet.scroll;
            TextView heading = ui.heading(page, screen.title(), ui.compact() ? 27 : 30);
            heading.setGravity(Gravity.CENTER);
            heading.setLetterSpacing(Lang.spacing(-.025f));
            heading.setLineSpacing(0,1);
            heading.setPadding(ui.dp(4), 0, ui.dp(4), ui.dp(12));
        } else {
            root.removeAllViews();
            scroll = new Remote.Page(ui);
            scroll.setFillViewport(true);
            scroll.setOverScrollMode(View.OVER_SCROLL_IF_CONTENT_SCROLLS);
            light.plain(false);
            LinearLayout body = ui.column(null);
            body.setClipChildren(false); // the tabs keep their whole shadow, and only the page is cut at its place
            root.addView(body);
            FrameLayout place = new FrameLayout(this); // it cuts the page; clip bounds would move with the page without a GPU
            place.addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) ->
                light.frame(body.getTop() + t, body.getTop() + b));
            place.addView(scroll,new FrameLayout.LayoutParams(-1,-1));
            body.addView(place,new LinearLayout.LayoutParams(-1,0,1));
            if (destination >= 0 && !(screen instanceof HomeScreen && PhoneOptions.simple(this))) {
                LinearLayout.LayoutParams bar = Ui.wide(ui.dp(4));
                bar.leftMargin = bar.rightMargin = ui.dp(10);
                bar.bottomMargin = ui.dp(9);
                body.addView(new Navigation(this, ui, screen, previous),bar);
            }
            scroll.addView(page);
            // The pages of Parts bring the sign of the app, the way back and the headline themselves.
            if (screen instanceof MoreScreen || destination < 0 && !(screen instanceof WelcomeScreen))
                page.setPadding(ui.dp(16), ui.top(), ui.dp(16), ui.dp(24));
        }
        banner = ui.message(page, "", Ui.IDLE);
        if (screen instanceof HomeScreen) { // the only page without a margin of its own
            LinearLayout.LayoutParams place = (LinearLayout.LayoutParams) banner.getLayoutParams();
            place.leftMargin = place.rightMargin = ui.dp(16);
        }
        screen.build();
        if (!overlay && destination < 0) addQuietScene(screen, page);
        if (typing) Parts.pictures(page, false);
        if (animate && overlay) sheet.present();
        if (animate && !overlay && !closing) {
            if (destination >= 0 && previous >= 0 && Ui.motion()) {
                page.setAlpha(.65f);
                page.setTranslationX(ui.dp(18) * ((previous > destination) == ui.rtl() ? 1 : -1));
                page.animate().translationX(0).alpha(1).setInterpolator(Ui.EASE).setDuration(170).start();
            } else ui.enter(page,0,true);
        }
        if (Build.VERSION.SDK_INT >= 28) page.setAccessibilityPaneTitle(screen.title());
        ui.tell(banner, message, tone); // TalkBack reads only a change of a text that is on the screen
        screen.refresh();
        remote.arrive(screen, !changed, back);
        back = false;
        keepAwake();
    }

    /** The shade and the glass of a sheet reach below the bars of the system, its words do not. */
    private void cover() {
        if (sheet == null) return;
        FrameLayout.LayoutParams whole = (FrameLayout.LayoutParams) sheet.getLayoutParams();
        whole.setMargins(-root.getPaddingLeft(), -root.getPaddingTop(), -root.getPaddingRight(), -root.getPaddingBottom());
        sheet.setLayoutParams(whole);
        sheet.foot(root.getPaddingBottom());
    }

    /** Adds a faded static scene at the bottom of short sub-pages when no spacer already claims the height. */
    private void addQuietScene(Screen screen, LinearLayout page) {
        String art = Polish.quietArt(screen.getClass().getSimpleName());
        if (art == null) return;
        for (int i = 0; i < page.getChildCount(); i++) {
            View child = page.getChildAt(i);
            if (child instanceof QuietScene) return;
            android.view.ViewGroup.LayoutParams lp = child.getLayoutParams();
            if (lp instanceof LinearLayout.LayoutParams && ((LinearLayout.LayoutParams) lp).weight > 0f) return;
        }
        QuietScene scene = new QuietScene(ui, art);
        page.addView(scene, new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, 0, 1f));
    }

    /** The main page has a sky of its own, or takes it away again. */
    public void sky(boolean own) { light.plain(own); }

    /** The rows from this one on have just been added by a press on "Show more". */
    public void more(android.view.ViewGroup list, int from) { remote.more(list, from); }

    public int place() { return scroll.getScrollY(); }

    /** After the next layout, because a new page has no height before it. */
    public void place(int y) { scroll.post(() -> scroll.scrollTo(0, y)); }

    public void open(Screen screen) {
        remote.leave(top());
        top().leave();
        message = "";
        stack.add(screen);
        show(screen);
    }

    /** Puts a page in place of the top one, which was only a step on the way. */
    public void replace(Screen screen) {
        top().leave();
        message = "";
        if (stack.size() > 1) stack.remove(stack.size() - 1).closed();
        stack.add(screen);
        show(screen);
    }

    /** Back to the main page with a word about what was done. */
    public void home(String text, int color) {
        top().leave();
        while (stack.size() > 1) stack.remove(stack.size() - 1).closed();
        message = text;
        tone = color;
        show(top());
    }

    /** A message at the top of this page. It stays until the next page, unlike a toast. */
    public void say(String text, int color) {
        message = text;
        tone = color;
        ui.tell(banner, text, color);
        if (color == Ui.BAD && !text.isEmpty()) Haptics.error(banner);
        if (!text.isEmpty()) {
            if (Ui.motion()) scroll.smoothScrollTo(0, 0);
            else scroll.scrollTo(0, 0);
        }
    }

    public void notice(String text) { Toast.makeText(this, text, Toast.LENGTH_LONG).show(); }

    void afterUnlock() {
        Intent pendingIntent = appLock.takeDeferred();
        if (pendingIntent != null) handle(pendingIntent);
        root.post(() -> { if (!isFinishing() && !isDestroyed() && preview == null && !appLock.locked()) Crash.ask(this); });
    }

    public void verifyLock(String subtitle, java.util.function.Consumer<Boolean> callback) {
        appLock.verify(this, DiscreetStore.appLabel(this), subtitle, callback);
    }

    @Override public void onBackPressed() {
        if (appLock.locked()) {
            moveTaskToBack(true);
            return;
        }
        if (top().back()) return;
        if (stack.size() == 1) {
            super.onBackPressed();
            return;
        }
        top().leave();
        stack.remove(stack.size() - 1).closed();
        message = "";
        back = true;
        show(top());
    }

    @Override public boolean dispatchKeyEvent(android.view.KeyEvent event) { return remote.early(event) || remote.aside(event) || super.dispatchKeyEvent(event); }

    void refresh() {
        AutoRun.changed(this);
        if (TunnelService.active >= 0) {
            failure = "";
            locked = false;
        }
        top().refresh();
    }

    public void keepAwake() {
        if (top().awake()) getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        else getWindow().clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
    }

    // ---- One question at a time in a window ----

    public void dismissPreview() {
        AlertDialog window = preview;
        preview = null;
        if (window != null) window.dismiss();
    }

    private final java.util.List<AlertDialog> windows = new java.util.ArrayList<>();

    /** Whoever opens a window by itself names it here. */
    public void shown(AlertDialog window) {
        Remote.light(ui, window);
        windows.removeIf(earlier -> !earlier.isShowing());
        windows.add(window);
    }

    /** The lock covers the pages, and a question above them would still show what it is about. */
    void closeWindows() {
        for (AlertDialog window : new java.util.ArrayList<>(windows)) if (window.isShowing()) window.cancel();
        windows.clear();
    }

    public AlertDialog window(AlertDialog.Builder builder) {
        dismissPreview();
        AlertDialog window = builder.create();
        preview = window;
        window.setOnDismissListener(d -> { if (preview == window) preview = null; });
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.show();
        shown(window);
        for (int which : new int[]{AlertDialog.BUTTON_POSITIVE, AlertDialog.BUTTON_NEGATIVE, AlertDialog.BUTTON_NEUTRAL}) {
            Button button = window.getButton(which);
            if (button != null) button.setFilterTouchesWhenObscured(true);
        }
        return window;
    }

    /** A long list to choose from. Every row is read and tapped as one control. */
    public void choose(String title, List<String> names, int now, java.util.function.IntConsumer action) {
        AlertDialog window = window(new AlertDialog.Builder(this).setTitle(title).setNegativeButton(Lang.t("cancel"), null)
            .setSingleChoiceItems(names.toArray(new CharSequence[0]), now, (d, index) -> {
                dismissPreview();
                action.accept(index);
            }));
        window.setCanceledOnTouchOutside(true);
    }

    /** For a step that cannot be undone. */
    public void confirm(String question, String yes, Runnable action) {
        confirm(question, yes, action, () -> { });
    }

    public void confirm(String question, String yes, Runnable action, Runnable cancel) {
        AlertDialog window = window(new AlertDialog.Builder(this).setMessage(question)
            .setNegativeButton(Lang.t("cancel"), (d, which) -> cancel.run()).setPositiveButton(yes, null));
        window.setOnCancelListener(d -> cancel.run());
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (preview != window) return;
            dismissPreview();
            action.run();
        });
    }

    /** The same before something that strangers can see. Whoever wants to know more reads the page about it, and nothing is agreed. */
    public void consent(String question, String yes, Runnable action) {
        AlertDialog window = window(new AlertDialog.Builder(this).setMessage(question)
            .setNegativeButton(Lang.t("cancel"), null)
            .setNeutralButton(Lang.t("risk_title"), null)
            .setPositiveButton(yes, null));
        window.getButton(AlertDialog.BUTTON_NEUTRAL).setOnClickListener(v -> {
            if (preview != window) return;
            dismissPreview();
            open(new RiskScreen());
        });
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (preview != window) return;
            dismissPreview();
            action.run();
        });
    }

    // ---- Saved keys ----

    public void load() {
        try { store = OpenStore.load(this); }
        catch (Exception unreadable) { store = null; }
    }

    public OpenNodes state() { return store == null ? OpenNodes.EMPTY : store.state; }

    /** Whether new keys can be saved at all. Says what to do if not. */
    public boolean readable() {
        if (store == null) say(Lang.t("keys_unreadable") + "\n" + Lang.t("keys_unreadable_more"), Ui.BAD);
        return store != null;
    }

    /**
     * Saves a change. A running session takes it over and keeps its interface, so nothing leaks in between. False
     * also when it was saved but the tunnel had to block traffic.
     */
    public boolean save(OpenNodes next) { return save(next, true); }

    /** `now` false: only servers were added, and the session goes on as it is until a search beside it has found a way. */
    public boolean save(OpenNodes next, boolean now) {
        if (!write(next)) return false;
        if (!now) return true;
        if (!TunnelService.update(store.state)) {
            home("", Ui.IDLE);
            return false;
        }
        return true;
    }

    /** Android fixes the apps when the tunnel opens. Leave the running core alone until then. */
    public boolean saveApps(OpenNodes next) {
        if (!write(next)) return false;
        AutoRun.changed(this);
        return true;
    }

    private boolean write(OpenNodes next) {
        if (!readable()) return false;
        if (starting()) {
            say(Lang.t("error_busy"), Ui.WAIT);
            return false;
        }
        try {
            store = OpenStore.save(this, store, next);
            PassingStore.expire(this, next); // "always hide my address" may have changed
        } catch (Exception failed) {
            load();
            say(Problem.text(failed instanceof OpenNodes.Failure ? ((OpenNodes.Failure) failed).code : "not_saved"), Ui.BAD);
            return false;
        }
        return true;
    }

    /** The person has chosen to open sites without a server, so the main page offers it again. */
    boolean bare() { return getSharedPreferences("screen", MODE_PRIVATE).getBoolean("bare", false); }

    public void bare(boolean on) { getSharedPreferences("screen", MODE_PRIVATE).edit().putBoolean("bare", on).apply(); }

    /**
     * Android has allowed the VPN before. Remembered here, because VpnService.prepare() is not a question:
     * it takes the place of another VPN that runs now, and looking at a page must not do that.
     */
    public boolean permitted() { return getSharedPreferences("screen", MODE_PRIVATE).getBoolean("permitted", false); }

    private void permitted(boolean yes) { getSharedPreferences("screen", MODE_PRIVATE).edit().putBoolean("permitted", yes).apply(); }

    // ---- The VPN ----

    public boolean starting() { return pending != null || TunnelService.starting(); }

    /** Nothing runs and nothing is about to start. */
    public boolean idle() { return TunnelService.active < 0 && !starting(); }

    public void disconnect() { startService(new Intent(this, TunnelService.class).setAction(TunnelService.STOP)); }

    /** Starts the saved choice. A running open session has already taken it over in save(). */
    public void connect() {
        if (TunnelService.active >= 0 && !TunnelService.openSession()) say(Lang.t("disconnect_first"), Ui.WAIT);
        if (!idle() || store == null) return;
        VpnRequest request = openRequest();
        if (request != null) start(request);
    }

    public void reconnect() {
        if (starting()) {
            say(Lang.t("error_busy"), Ui.WAIT);
            return;
        }
        if (!readable() || !TunnelService.openSession()) return;
        VpnRequest request = openRequest();
        if (request == null) return;
        say("", Ui.IDLE);
        TunnelService.reconnect(request);
        String why = TunnelService.reconnectRefusal();
        if (why != null && !why.isEmpty()) say(why, Ui.BAD);
    }

    private VpnRequest openRequest() {
        try {
            VpnRequest request = VpnRequest.open(store.identity(), store.state.packages(), store.state.only, getPackageName(),
                android.os.Process.myUid(), new AndroidApps(this), SystemClock.elapsedRealtime()).passing(PassingStore.apps(this, store.state));
            request.confirmOpen(OpenStore.load(this).identity());
            return request;
        } catch (Exception stale) {
            load();
            top().redraw();
            say(Lang.t(stale instanceof IllegalArgumentException && state().only ? "apps_only_none" : "error_generic"), Ui.BAD);
            return null;
        }
    }

    /** The page has already confirmed the exact saved choice. */
    public void start(VpnRequest request) {
        if (!idle()) return;
        failure = "";
        locked = false;
        say("", Ui.IDLE);
        pending = request;
        refresh();
        try {
            Intent permission = VpnService.prepare(this);
            asked = SystemClock.elapsedRealtime();
            if (permission != null) startActivityForResult(permission, PREPARE);
            else begin();
        } catch (Exception missing) {
            refused(true);
        }
    }

    /** `silent`: Android gave no window to agree in. */
    private void refused(boolean silent) {
        pending = null;
        permitted(false);
        locked = ++refusals > 1 || silent; // a slow phone may need longer for its silent "no"
        failure = Lang.t(silent ? "vpn_no_window" : "vpn_refused");
        refresh();
    }

    /** Some televisions with Android 8 and 9 have no such page. There the settings open from the beginning. */
    public void vpnSettings() {
        Intent page = new Intent(Settings.ACTION_VPN_SETTINGS);
        if (!TunnelService.tellsLockdown() && page.resolveActivity(getPackageManager()) == null) page = new Intent(Settings.ACTION_SETTINGS);
        launch(page, -1, "error_generic");
    }

    /** Any page over plain http leads to the one that the network wants to show. This one is empty and asks for nothing. */

    /** Wi-Fi and mobile data in one small window, or the whole page of the settings where a phone has no such window. */
    public void networks() {
        if (Build.VERSION.SDK_INT >= 29) {
            try { startActivityForResult(new Intent(Settings.Panel.ACTION_INTERNET_CONNECTIVITY), -1); return; }
            catch (RuntimeException missing) { /* Fall through to wireless settings. */ }
        }
        launch(new Intent(Settings.ACTION_WIRELESS_SETTINGS), -1, "error_generic");
    }

    private void begin() {
        VpnRequest request = pending;
        pending = null;
        refusals = 0;
        permitted(true);
        if (request == null) { // Android has restarted the app meanwhile
            refresh();
            return;
        }
        try {
            TunnelService.enqueue(this, request);
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS") != PackageManager.PERMISSION_GRANTED)
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, NOTIFY);
        } catch (Exception refused) {
            failure = Lang.t("vpn_not_started");
        }
        refresh();
    }

    // ---- Other apps ----

    public void pick(String type) {
        Intent chooser = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType(type).addCategory(Intent.CATEGORY_OPENABLE)
            .putExtra(Intent.EXTRA_LOCAL_ONLY, true);
        if (Remote.opens(this, chooser)) launch(chooser, PICK, "no_file_app");
        else say(Lang.t("no_file_app"), Ui.BAD);
    }

    /** The person names the place for a new file. It comes to picked(), as one that was opened. */
    public void place(String type, String name) {
        launch(new Intent(Intent.ACTION_CREATE_DOCUMENT).setType(type).addCategory(Intent.CATEGORY_OPENABLE)
            .putExtra(Intent.EXTRA_TITLE, name), PICK, "no_file_app");
    }

    /** Starts another app, or says why that did not work. A negative request expects no answer. */
    public boolean launch(Intent intent, int request, String problem) {
        if (request < 0 && Pages.instead(this, intent)) return true;
        try {
            startActivityForResult(intent, request);
            return true;
        } catch (RuntimeException missing) {
            say(Lang.t(problem), Ui.BAD);
            return false;
        }
    }

    public void askForCamera() { requestPermissions(new String[]{android.Manifest.permission.CAMERA}, CAMERA); }

    /** Android will show its window once more. After the second refusal only its settings help. */
    public boolean mayAskForCamera() { return shouldShowRequestPermissionRationale(android.Manifest.permission.CAMERA); }

    public boolean hasCamera() { return checkSelfPermission(android.Manifest.permission.CAMERA) == PackageManager.PERMISSION_GRANTED; }

    @Override public void onRequestPermissionsResult(int request, String[] names, int[] results) {
        super.onRequestPermissionsResult(request, names, results);
        if (request == CAMERA) top().allowed(hasCamera());
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (appLock.onActivityResult(this, root, ui, request, result)) return;
        if (request == PREPARE) {
            if (result == RESULT_OK) {
                begin();
            } else if (pending != null) {
                // With another VPN set as always-on Android answers "no" at once, faster than anybody can read.
                refused(SystemClock.elapsedRealtime() - asked < UNSEEN_MS);
            }
        } else if (request == PICK && result == RESULT_OK && data != null && data.getData() != null) {
            if (document(data.getData())) top().picked(data.getData());
            else say(Problem.text("invalid_file"), Ui.BAD);
        }
    }

    // A file URI would be opened with this app's access to its own private files.
    private static boolean document(Uri uri) {
        return uri != null && "content".equals(uri.getScheme()) && !android.text.TextUtils.isEmpty(uri.getAuthority());
    }

    /**
     * Hands over the text of the clipboard, or says that there is none. A copied file is read from the app that owns
     * it, which may take its time or never answer, so that happens away from the main thread.
     */
    public void clipboard(java.util.function.Consumer<String> then) {
        ClipData clip = ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).getPrimaryClip();
        ClipData.Item item = clip == null || clip.getItemCount() == 0 ? null : clip.getItemAt(0);
        if (item == null || item.getText() != null || !document(item.getUri())) {
            pasted(item == null || item.getText() == null ? "" : item.getText().toString(), then);
            return;
        }
        top().run(() -> {
            try (InputStream file = getContentResolver().openInputStream(item.getUri())) {
                return OpenLinks.text(Pool.readBytes(file, OpenNodes.MAX_BYTES));
            }
        }, null, new Look.Answer<String>() {
            @Override public void done(String text) { pasted(text, then); }
            @Override public void failed(String code) { pasted("", then); }
        });
    }

    private void pasted(String text, java.util.function.Consumer<String> then) {
        if (text.length() > OpenNodes.MAX_BYTES || text.trim().isEmpty()) say(Lang.t("clipboard_empty"), Ui.WAIT);
        else then.accept(text);
    }

    /** Only for texts without a secret. A key leaves the phone as a sealed file or code, see GiveScreen. */
    public void copy(String text) {
        ((ClipboardManager) getSystemService(CLIPBOARD_SERVICE)).setPrimaryClip(ClipData.newPlainText("Workbench VPN", text));
        say(Lang.t("copied"), Ui.GOOD);
    }

    public void shareText(String text) {
        launch(Intent.createChooser(new Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, text), null), -1, "error_generic");
    }

    public String version() {
        try {
            String version = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            return version == null ? "" : version.trim();
        } catch (PackageManager.NameNotFoundException impossible) {
            return "";
        }
    }

    // ---- What comes in ----

    @Override protected void onNewIntent(Intent intent) {
        super.onNewIntent(intent);
        if (appLock.locked()) {
            appLock.deferIfLocked(intent);
            return;
        }
        handle(intent);
    }

    /** Links and files that another app or a web page sends. They only fill a page that asks the person. */
    private void handle(Intent intent) {
        setIntent(new Intent()); // the text of a key must not live on in the task
        if (intent == null || intent.getAction() == null || (intent.getFlags() & Intent.FLAG_ACTIVITY_LAUNCHED_FROM_HISTORY) != 0) return;
        boolean update = AutoUpdate.OPEN.equals(intent.getAction());
        boolean pause = PauseAlarm.ASK_PAUSE.equals(intent.getAction());
        Uri file = null;
        String text = null;
        try {
            if (update) {
                if (!AutoUpdate.fromNotice(this, intent)) return;
            } else if (pause) {
                if (!TunnelService.fromPauseNotice(intent)) return;
            } else if (Intent.ACTION_VIEW.equals(intent.getAction())) {
                Uri data = intent.getData();
                if (data != null && "content".equals(data.getScheme())) file = data;
                else if (data != null) text = data.toString();
            } else if (Intent.ACTION_SEND.equals(intent.getAction())) {
                file = intent.getParcelableExtra(Intent.EXTRA_STREAM);
                text = intent.getStringExtra(Intent.EXTRA_TEXT);
            }
        } catch (RuntimeException broken) {
            return; // a parcel of a hostile app
        }
        if (!update && !pause && file == null && text == null) return;
        home("", Ui.IDLE);
        if (update) open(new UpdateScreen(true));
        else if (pause) PauseSheet.askNotificationPause(this);
        else if (file != null) openFile(file);
        else take(text, false, Intent.ACTION_SEND.equals(intent.getAction()));
    }

    /**
     * Text from the clipboard, a code, a link or another app. Nothing is saved or contacted before the
     * person agrees on the next page. `own`: the person pasted it here and expects a download at once.
     */
    public void take(String raw, boolean own) { take(raw, own, false); }

    /** `shared`: another app has sent it. Then a web address may be a site that does not open, and only the person knows. */
    private void take(String raw, boolean own, boolean shared) {
        if (raw.length() > OpenNodes.MAX_BYTES) {
            say(Problem.text("too_large"), Ui.BAD);
            return;
        }
        String[] clean = {raw};
        OpenNodes current = state();
        List<OpenNodes.Node> saved = new ArrayList<>();
        for (OpenNodes.Node node : current.nodes)
            if (current.personal(node.key)) saved.add(node);
        top().run(() -> {
            Object vpn = OvpnFile.take(raw);
            if (vpn != null) return vpn;
            Incoming kind = Incoming.of(raw);
            if (kind == Incoming.UNKNOWN) kind = Incoming.of(clean[0] = Incoming.inside(raw)); // a message around a link
            if (kind == Incoming.ADDRESS) {
                FamilyAddress change = FamilyAddress.read(clean[0], saved);
                change.check(OpenStore.secret(this, FamilyAddress.FILE));
                return change;
            }
            if (shared && (kind == Incoming.SUBSCRIPTION || kind == Incoming.PAGE || kind == Incoming.UNKNOWN)) {
                if (reason(raw).equals("error_telegram")) return Incoming.UNKNOWN; // a proxy of that messenger looks like a page
                String site = Incoming.site(raw);
                if (site != null) return site;
            }
            return kind == Incoming.KEYS ? OpenNodes.parse(clean[0]) : kind;
        }, null, new Look.Answer<Object>() {
            @Override public void done(Object found) {
                String text = clean[0];
                if (found instanceof OpenNodes.Import) go(new ReviewScreen((OpenNodes.Import) found, null));
                else if (found instanceof FamilyAddress) go(new MovedScreen((FamilyAddress) found));
                else if (found instanceof OvpnFile) go(new OvpnScreen((OvpnFile) found));
                else if (found == Incoming.FINDS) go(new FamilyScreen(text));
                else if (found == Incoming.TASK) go(new EntryScreen(text));
                else if (found == Incoming.SERIES) go(new ScanScreen(text));
                else if (found == Incoming.SUBSCRIPTION) go(new LoadScreen(OpenNodes.subscription(text), own && text.equals(raw)));
                else if (found == Incoming.ANSWER) say(Lang.t("take_answer"), Ui.WAIT);
                else if (found instanceof String) go(new SharedSiteScreen((String) found, OpenNodes.subscription(text)));
                else say(Lang.t(found == Incoming.PAGE ? "take_page" : reason(raw)), Ui.BAD);
            }
            @Override public void failed(String code) { say(Problem.text(code), Ui.BAD); }
        });
    }

    /** The scanner has done its work, so Back must not lead to it. */
    private void go(Screen next) {
        if (top() instanceof ScanScreen) replace(next);
        else open(next);
    }

    /** Why a text is not a list of keys: another kind of file deserves another word. */
    private static String reason(String text) {
        try { OpenNodes.parse(text); }
        catch (OpenNodes.Failure failure) { return Problem.name(failure.code); }
        return "error_generic";
    }

    /** A .pwopen bundle, a protected pool.pwb, plain text or a picture of a code. */
    public void openFile(Uri uri) {
        if (!document(uri)) {
            say(Problem.text("invalid_file"), Ui.BAD);
            return;
        }
        android.os.CancellationSignal cancelled = new android.os.CancellationSignal();
        top().run(() -> {
            Object found = read(uri);
            // Screen drops a late result. The bundle still owns its open channel.
            if (found instanceof java.io.Closeable) cancelled.setOnCancelListener(() -> {
                try { ((java.io.Closeable) found).close(); }
                catch (IOException ignored) { }
            });
            return found;
        }, cancelled::cancel, new Look.Answer<Object>() {
            @Override public void done(Object found) {
                if (found instanceof String) take((String) found, false);
                else if (found instanceof KitFile) open(new KitScreen((KitFile) found));
                else if (found instanceof Handoff) open(((Handoff) found).hasPhoneMove() ? new MoveScreen((Handoff) found) : new ReceiveScreen((Handoff) found));
                else if (((PoolFile) found).open != null) take(((PoolFile) found).open, false);
                else open(new PasswordScreen((PoolFile) found));
            }
            @Override public void failed(String code) { say(Problem.text(code.equals("failed") ? "invalid_file" : code), Ui.BAD); }
        });
    }

    private Object read(Uri uri) throws IOException {
        // Whoever got a code as a picture looks for it here as well. Any other kind comes from the content, not from a name.
        String type = getContentResolver().getType(uri);
        if (type != null && type.startsWith("image/")) return ScanScreen.read(this, uri);
        SeekableByteChannel file = ShareFiles.open(this, uri);
        try {
            if (KitFile.claims(file)) {
                KitFile kit = new KitFile(file);
                file = null;
                return kit;
            }
            ByteBuffer head = ByteBuffer.allocate(4);
            while (head.hasRemaining() && file.read(head) > 0) { /* Four bytes tell a ZIP from the rest. */ }
            file.position(0);
            if (head.getInt(0) == 0x504B0304) {
                Handoff bundle = new Handoff(file);
                file = null; // read again later, piece by piece
                return bundle;
            }
            if (file.size() > PoolFile.MAX_OPEN + 64) throw new OpenNodes.Failure("too_large");
            byte[] bytes = Pool.readBytes(Channels.newInputStream(file), PoolFile.MAX_OPEN + 64);
            try { return new PoolFile(new ByteArrayInputStream(bytes), true); }
            catch (IllegalArgumentException broken) { throw new OpenNodes.Failure("invalid_file"); }
        } finally {
            if (file != null) file.close();
        }
    }
}
