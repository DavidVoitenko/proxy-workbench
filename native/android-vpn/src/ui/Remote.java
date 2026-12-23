// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.app.UiModeManager;
import android.content.Context;
import android.content.pm.PackageManager;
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
import android.view.KeyEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewTreeObserver;
import android.widget.EditText;
import android.widget.ScrollView;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.WeakHashMap;
import org.proxyworkbench.vpn.screens.Screen;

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

    /** Which control it was. Pages are built anew, so the view itself is of no use. */
    private static final class Place {
        final String name;
        final int index;
        Place(String name, int index) {
            this.name = name;
            this.index = index;
        }
    }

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
        last = null;
        tries = 0;
        if (!again) {
            place = null; // of a page that is drawn twice in one frame it is still the right one
            shown = SystemClock.uptimeMillis();
        }
        if (!root.isInTouchMode()) move(before); // else Android asks for the same button itself when the first key is pressed
    }

    /** Gives the focus back. Where that is another control now, like Cancel after Connect, a second press of OK was not meant for it. */
    private void move(Place before) {
        if (!find(before)) first();
        View now = root.findFocus();
        if (before == null || now == null || !before.name.equals(name(now))) shown = SystemClock.uptimeMillis();
    }

    /** The bright button, else the first control that is neither the way back nor a field that would open a keyboard. */
    private void first() {
        List<View> all = controls();
        for (View view : all) if (view.isFocusedByDefault() && view.requestFocus()) return;
        for (View view : all) if (view.getId() != android.R.id.home && !(view instanceof EditText) && view.requestFocus()) return;
        root.restoreDefaultFocus();
    }

    private boolean find(Place before) {
        if (before == null) return false;
        List<View> all = controls();
        if (!before.name.isEmpty()) for (View view : all) if (before.name.equals(name(view))) return view.requestFocus();
        for (View view : all) if (view.isFocusedByDefault()) return view.requestFocus();
        return before.index >= 0 && before.index < all.size() && all.get(before.index).requestFocus();
    }

    private Place place(View view) { return view == null ? null : new Place(name(view), controls().indexOf(view)); }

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
    public boolean early(KeyEvent event) {
        int key = event.getKeyCode();
        return (key == KeyEvent.KEYCODE_DPAD_CENTER || key == KeyEvent.KEYCODE_ENTER || key == KeyEvent.KEYCODE_NUMPAD_ENTER
            || key == KeyEvent.KEYCODE_BUTTON_A) && (event.getEventTime() - shown < EARLY_MS || lost(root.findFocus()));
    }

    /** The control with the light has gone, and no picture has shown yet which one has the focus instead. */
    private boolean lost(View now) { return last != null && now != last && !(last.isAttachedToWindow() && last.isShown() && last.isFocusable()); }

    // ---- The light around it ----

    @Override public boolean onPreDraw() {
        View now = root.isInTouchMode() ? null : root.findFocus();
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
        if (now == null || nobody || !now.isShown()) {
            ring.hide();
            return true;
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
        return true;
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
