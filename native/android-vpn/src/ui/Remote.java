// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.app.Dialog;
import android.app.UiModeManager;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.pm.ResolveInfo;
import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Outline;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.drawable.Drawable;
import android.os.SystemClock;
import android.view.FocusFinder;
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewParent;
import android.view.ViewTreeObserver;
import android.widget.AbsListView;
import android.widget.EditText;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Television;

/**
 * The app without a finger: the arrows and OK of a television remote, or a keyboard. Android moves the focus between the controls.
 * This class shows from three metres where it is, puts it on the button that a page is about, and keeps it there when a
 * page draws itself again. While somebody touches the screen it does nothing at all.
 */
public final class Remote implements ViewTreeObserver.OnPreDrawListener {
    /** A second press of OK that was meant for the page before must not answer a question that has just appeared. */
    private static final long EARLY_MS = 450;
    private final Ui ui;
    private final ViewGroup root;
    private final Ring ring;
    private final Map<Screen, Place> places = new WeakHashMap<>();
    private final Rect box = new Rect();
    private View last;          // that had the focus, and what it was
    private Place place;
    private long shown = -EARLY_MS;
    private int tries;          // to find a control for a focus that belongs to nobody
    private boolean opening;    // a new page, before its first picture
    private View start;         // the control that had the light then
    private boolean waiting;    // the page has nothing to press yet, so the light stands on its tab

    /** Which control it was. Pages are built anew, so the view itself is of no use. */
    private static final class Place {
        final String key, name;
        final int index;
        final boolean alone; // while a page was still being read, it had nothing but the way back
        Place(String key, String name, int index, boolean alone) {
            this.key = key;
            this.name = name;
            this.index = index;
            this.alone = alone;
        }

        boolean is(View view) { return key != null ? key.equals(key(view)) : name.equals(name(view)); }
    }

    /** The sign of a row whose words change while a check goes on, so that the light stays on the same country or server. */
    private static final class Key {
        final String name;
        Key(String name) { this.name = name; }
    }

    public static void mark(View view, String key) { view.setTag(new Key(key)); }

    private static String key(View view) { return view.getTag() instanceof Key ? ((Key) view.getTag()).name : null; }

    public Remote(Ui ui, ViewGroup root) {
        this.ui = ui;
        this.root = root;
        ring = new Ring(ui);
        root.getOverlay().add(ring);
        root.getViewTreeObserver().addOnPreDrawListener(this);
    }

    /** A television, or a box that is connected to one. */
    public static boolean tv(Context context) {
        return ((UiModeManager) context.getSystemService(Context.UI_MODE_SERVICE)).getCurrentModeType() == Configuration.UI_MODE_TYPE_TELEVISION
            || context.getPackageManager().hasSystemFeature(PackageManager.FEATURE_LEANBACK);
    }

    /** Whether an app here can show this page or file. On a phone nobody has to ask first. */
    public static boolean opens(Context context, Intent intent) {
        if (!tv(context)) return true;
        ResolveInfo app = context.getPackageManager().resolveActivity(intent, PackageManager.MATCH_DEFAULT_ONLY);
        return Television.opens(app == null || app.activityInfo == null ? null : app.activityInfo.packageName);
    }

    public static boolean camera(Context context) { return context.getPackageManager().hasSystemFeature(PackageManager.FEATURE_CAMERA_ANY); }

    // ---- Where the focus goes ----

    /** Before another page takes the place of this one. */
    public void leave(Screen screen) {
        if (root.isInTouchMode()) places.remove(screen);
        else places.put(screen, place(root.findFocus()));
    }

    /** After a page was built. `again`: the same page as before. `back`: the person returns to it. */
    public void arrive(Screen screen, boolean again, boolean back) {
        Place before = again ? place : back ? places.get(screen) : null;
        if (before != null && before.alone) before = null;
        last = null;
        tries = 0;
        opening = before == null; // also of a page that draws itself twice before its first picture
        if (!again) {
            place = null; // of a page that is drawn twice in one frame it is still the right one
            shown = SystemClock.uptimeMillis();
        }
        waiting = false;
        if (!root.isInTouchMode()) move(before); // else Android asks for the same button itself when the first key is pressed
        start = opening ? root.findFocus() : null;
    }

    /** "Show more" has put rows below the last one: the light goes to the first of them, and not after the button to the new end. */
    public void more(ViewGroup list, int from) {
        if (root.isInTouchMode()) return;
        for (int i = from; i < list.getChildCount(); i++) {
            View row = list.getChildAt(i);
            if (!row.isFocusable() || !row.requestFocus()) continue;
            last = row;
            place = place(row);
            return;
        }
    }

    /** Gives the focus back. Where that is another control now, like Cancel after Connect, a second press of OK was not meant for it. */
    private void move(Place before) {
        if (!find(before)) first();
        View now = root.findFocus();
        if (before == null || now == null || !before.is(now)) shown = SystemClock.uptimeMillis();
    }

    /** The bright button, else the first control that is neither the way back nor a field that would open a keyboard. */
    private void first() {
        List<View> all = controls();
        for (View view : all) if (view.isFocusedByDefault() && view.requestFocus()) return;
        for (View view : all) if (begins(view) && view.requestFocus()) return;
        for (View view : all) if (view.getParent() instanceof Navigation && ((Navigation) view.getParent()).here() == view && view.requestFocus()) {
            waiting = true;
            return;
        }
        root.restoreDefaultFocus();
    }

    /** Neither the way out of this page nor a field that would open a keyboard. */
    private static boolean begins(View view) {
        return view.getId() != android.R.id.home && !(view.getParent() instanceof Navigation) && !(view instanceof EditText);
    }

    /** A list was still being read when its page opened, and now it is there. Whoever has pressed a key meanwhile is left alone. */
    private void ready() {
        for (View view : controls()) if (begins(view)) {
            waiting = false;
            first();
            shown = SystemClock.uptimeMillis();
            return;
        }
    }

    /**
     * A page begins with its words and not with its button. Where the button stands further down than the screen reaches, the
     * light goes to the first control that is in sight, or to the way back, and the arrow down moves the page on.
     */
    private void begin() {
        View now = root.findFocus();
        ScrollView scroll = scroll(now);
        if (scroll == null || !Television.low(Math.round(scroll.getScrollY() / ui.activity.getResources().getDisplayMetrics().density))) return;
        View page = scroll.getChildAt(0), start = null;
        List<View> all = new ArrayList<>();
        collect(page, all);
        for (View view : all) {
            if (view.getId() == android.R.id.home) {
                start = view;
                continue;
            }
            if (view instanceof EditText || page instanceof ViewGroup && bottom((ViewGroup) page, view) > scroll.getHeight()) continue;
            start = view;
            break;
        }
        if (start == null) return;
        scroll.scrollTo(0, 0);
        start.requestFocus();
        shown = SystemClock.uptimeMillis();
    }

    private int bottom(ViewGroup page, View view) {
        view.getDrawingRect(box);
        page.offsetDescendantRectToMyCoords(view, box);
        return box.bottom;
    }

    private static ScrollView scroll(View view) {
        for (ViewParent parent = view == null ? null : view.getParent(); parent != null; parent = parent.getParent())
            if (parent instanceof ScrollView) return (ScrollView) parent;
        return null;
    }

    private boolean find(Place before) {
        if (before == null) return false;
        List<View> all = controls();
        if (before.key != null) for (View view : all) if (before.is(view)) return view.requestFocus();
        boolean there = before.index >= 0 && before.index < all.size();
        // Every row of a list may have a button with the same name, so the one at the same place comes first.
        if (there && !before.name.isEmpty() && before.name.equals(name(all.get(before.index)))) return all.get(before.index).requestFocus();
        if (!before.name.isEmpty()) for (View view : all) if (before.name.equals(name(view))) return view.requestFocus();
        for (View view : all) if (view.isFocusedByDefault()) return view.requestFocus();
        return there && all.get(before.index).requestFocus();
    }

    private Place place(View view) {
        if (view == null) return null;
        List<View> all = controls();
        return new Place(key(view), name(view), all.indexOf(view), all.size() == 1 && view.getId() == android.R.id.home);
    }

    private static String name(View view) {
        CharSequence name = view.getContentDescription();
        if (name == null && view instanceof TextView && !(view instanceof EditText)) name = ((TextView) view).getText();
        return name == null ? "" : name.toString();
    }

    /** In the order of the page. */
    private List<View> controls() {
        List<View> all = new ArrayList<>();
        collect(root, all);
        return all;
    }

    private static void collect(View view, List<View> all) {
        if (view.getVisibility() != View.VISIBLE || !view.isEnabled()) return;
        if (view.isFocusable() && !(view instanceof ScrollView)) all.add(view);
        if (!(view instanceof ViewGroup) || ((ViewGroup) view).getDescendantFocusability() == ViewGroup.FOCUS_BLOCK_DESCENDANTS) return;
        for (int i = 0; i < ((ViewGroup) view).getChildCount(); i++) collect(((ViewGroup) view).getChildAt(i), all);
    }

    /**
     * Whether this press of OK comes too early to be meant for what has the focus now. It counts when the person pressed, because
     * a slow box may handle two presses at once.
     */
    public boolean early(KeyEvent event) { return ok(event) && (event.getEventTime() - shown < EARLY_MS || lost(root.findFocus())); }

    private static boolean ok(KeyEvent event) {
        int key = event.getKeyCode();
        return key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER || key == KeyEvent.KEYCODE_NUMPAD_ENTER
            || key == KeyEvent.KEYCODE_BUTTON_A;
    }

    /** The control with the light has gone, and no picture has shown yet which one has the focus instead. */
    private boolean lost(View now) { return last != null && now != last && !there(last); }

    private static boolean there(View view) { return view.isAttachedToWindow() && view.isShown() && view.isFocusable() && view.isEnabled(); }

    // ---- The arrows to the side ----

    /** They lead to the buttons inside a row and back to it, and from a long list to the tabs. True when the key was used. */
    public boolean aside(KeyEvent event) {
        int key = event.getKeyCode();
        if (event.getAction() == KeyEvent.ACTION_DOWN) waiting = false;
        if (key != KeyEvent.KEYCODE_DPAD_LEFT && key != KeyEvent.KEYCODE_DPAD_RIGHT || event.getAction() != KeyEvent.ACTION_DOWN || root.isInTouchMode()) return false;
        View now = root.findFocus();
        if (now == null || now instanceof EditText || now instanceof ScrollView) return false;
        boolean on = key == KeyEvent.KEYCODE_DPAD_LEFT == ui.rtl();
        View row = now;
        int at = Television.ROW;
        List<View> buttons = buttons(now);
        if (buttons.isEmpty() && (row = row(now)) != null) {
            buttons = buttons(row);
            at = buttons.indexOf(now);
        }
        int next = buttons.isEmpty() ? Television.OUT : Television.inside(buttons.size(), at, on);
        if (next != Television.OUT) return (next == Television.ROW ? row : buttons.get(next)).requestFocus();
        return !on && tabs(now, key == KeyEvent.KEYCODE_DPAD_LEFT ? View.FOCUS_LEFT : View.FOCUS_RIGHT);
    }

    private static List<View> buttons(View row) {
        List<View> all = new ArrayList<>();
        if (row instanceof ViewGroup) for (int i = 0; i < ((ViewGroup) row).getChildCount(); i++) collect(((ViewGroup) row).getChildAt(i), all);
        return all;
    }

    /** The row that is pressed as a whole and has this button inside. */
    private View row(View button) {
        for (ViewParent parent = button.getParent(); parent instanceof View && parent != root; parent = parent.getParent())
            if (((View) parent).isFocusable() && ((View) parent).isClickable()) return (View) parent;
        return null;
    }

    private boolean tabs(View now, int direction) {
        ScrollView page = scroll(now);
        if (page == null || page.getChildCount() == 0 || !Television.endless(page.getChildAt(0).getHeight(), page.getHeight())
            || !(root.getChildAt(0) instanceof ViewGroup) || FocusFinder.getInstance().findNextFocus(root, now, direction) != null) return false;
        ViewGroup body = (ViewGroup) root.getChildAt(0);
        for (int i = 0; i < body.getChildCount(); i++)
            if (body.getChildAt(i) instanceof Navigation) return ((Navigation) body.getChildAt(i)).here().requestFocus();
        return false;
    }

    // ---- The light around it ----

    @Override public boolean onPreDraw() {
        if (opening) {
            opening = false;
            if (!root.isInTouchMode()) {
                if (start != null && !there(start)) first(); // the page has drawn itself twice, and the first control has gone
                begin();
            }
            start = null;
        } else if (waiting && !root.isInTouchMode()) ready();
        View now = root.isInTouchMode() ? null : root.findFocus();
        // The words are longer than the screen, and the arrows have moved the control out of sight, which is still there. Whoever
        // reads must not be taken back to it.
        if (now instanceof ScrollView && last != null && there(last)) {
            ring.hide();
            return true;
        }
        boolean nobody = !root.isInTouchMode() && (now == null || now instanceof ScrollView);
        if (nobody || lost(now)) {
            // A part of the page was drawn again or has gone, and Android has taken the next best place. The same control may be back.
            Place before = place;
            if (tries++ < 5) root.post(() -> { if (!root.isInTouchMode()) move(before); });
        } else if (now != null && now != last) {
            place = place(now);
            tries = 0;
        }
        last = nobody ? null : now;
        around(ui, root, nobody ? null : now, ring, box);
        return true;
    }

    /** The same light in a window of Android above the pages, such as a question, and on the cover of the lock. */
    public static void light(Ui ui, ViewGroup where) {
        Ring ring = new Ring(ui);
        Rect box = new Rect();
        where.getOverlay().add(ring);
        where.getViewTreeObserver().addOnPreDrawListener(() -> {
            around(ui, where, where.isInTouchMode() ? null : where.findFocus(), ring, box);
            return true;
        });
    }

    /** A second press of OK was meant for the page below and not for "Delete" in the question that has just appeared. */
    public static void light(Ui ui, Dialog window) {
        View whole = window.getWindow() == null ? null : window.getWindow().getDecorView();
        if (!(whole instanceof ViewGroup)) return;
        light(ui, (ViewGroup) whole);
        long opened = SystemClock.uptimeMillis();
        window.setOnKeyListener((dialog, key, event) -> ok(event) && event.getEventTime() - opened < EARLY_MS);
    }

    private static void around(Ui ui, ViewGroup root, View now, Ring ring, Rect box) {
        // A list of Android keeps the focus for itself and moves a mark over its lines.
        if (now instanceof AbsListView) now = ((AbsListView) now).getSelectedView();
        if (now == null || !now.isShown()) {
            ring.hide();
            return;
        }
        now.getDrawingRect(box);
        root.offsetDescendantRectToMyCoords(now, box);
        float radius = ui.dp(16);
        if (now instanceof ConnectView) {
            int half = (now.getHeight() - ui.dp(ConnectView.PAD_DP)) / 2 + ui.dp(5), x = box.centerX(), y = box.centerY();
            box.set(x - half, y - half, x + half, y + half);
            radius = half;
        } else if (now.getBackground() != null) {
            Outline outline = new Outline();
            if (now.getBackground().getBounds().isEmpty()) now.getBackground().setBounds(0, 0, now.getWidth(), now.getHeight()); // not drawn yet
            now.getBackground().getOutline(outline);
            if (outline.getRadius() > 0) radius = outline.getRadius();
        }
        ring.show(box, radius);
    }

    /** The scrolling part of a page. The arrows keep a piece of the next row in sight, or the edge of the screen looks like the end of a list. */
    public static final class Page extends ScrollView {
        private final int more;

        public Page(Ui ui) {
            super(ui.activity);
            more = ui.dp(40);
            setDefaultFocusHighlightEnabled(false); // while somebody reads, the whole page has the focus
        }

        @Override protected int computeScrollDeltaToGetChildRectOnScreen(Rect place) {
            if (isInTouchMode() || place.height() + 2 * more >= getHeight()) return super.computeScrollDeltaToGetChildRectOnScreen(place);
            Rect wide = new Rect(place);
            wide.inset(0, -more);
            return super.computeScrollDeltaToGetChildRectOnScreen(wide);
        }
    }

    /** A line of light around the control, with a gap, so that it is seen on bright and on dark glass. */
    private static final class Ring extends Drawable {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF line = new RectF();
        private final boolean dark;
        private final float unit;
        private float radius;
        private boolean on;

        Ring(Ui ui) {
            dark = ui.dark;
            unit = ui.dp(100) / 100f;
            brush.setStyle(Paint.Style.STROKE);
        }

        void hide() {
            if (!on) return;
            on = false;
            invalidateSelf();
        }

        void show(Rect box, float round) {
            int more = Math.round(12 * unit);
            Rect old = getBounds();
            if (on && radius == round && old.left == box.left - more && old.top == box.top - more
                && old.right == box.right + more && old.bottom == box.bottom + more) return;
            invalidateSelf(); // the old place
            on = true;
            radius = round;
            line.set(box);
            line.inset(-4 * unit, -4 * unit);
            setBounds(box.left - more, box.top - more, box.right + more, box.bottom + more);
            invalidateSelf();
        }

        @Override public void draw(Canvas canvas) {
            if (!on) return;
            float round = radius + 4 * unit;
            for (int i = 3; i >= 0; i--) {
                brush.setStrokeWidth((3 + i * 3) * unit);
                brush.setColor(i == 0 ? dark ? 0xFFF4FFFB : 0xFF036245 : dark ? 0x2636F1B0 : 0x1F047552);
                canvas.drawRoundRect(line, round, round, brush);
            }
        }

        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }
}
