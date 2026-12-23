// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.VelocityTracker;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.state.Lang;

/** Inside the secure activity window, above a paused page. Only the grip steals vertical drags. */
public final class Sheet extends FrameLayout {
    public final ScrollView scroll;
    private final Ui ui;
    private final MainActivity app;
    private float down;
    private VelocityTracker velocity;

    public Sheet(MainActivity app, Ui ui, LinearLayout page) {
        super(app);
        this.app = app;
        this.ui = ui;
        setBackgroundColor(ui.dark ? 0x9102070D : 0x55102220);
        setFilterTouchesWhenObscured(true);
        setOnClickListener(v -> app.onBackPressed());
        setFocusable(false); // for a finger beside the sheet. A remote control has its key for the way back
        setContentDescription(Lang.t("close"));

        scroll = new ScrollView(app);
        scroll.setOverScrollMode(OVER_SCROLL_IF_CONTENT_SCROLLS);
        int width = Math.min(ui.dp(560), app.getResources().getDisplayMetrics().widthPixels);
        addView(scroll, new LayoutParams(width, LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
        GradientDrawable glass = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
            ui.dark ? new int[]{0xFF14312F, ui.background(), ui.background(), ui.background(), ui.background(), ui.background(), 0xFF0A1B1C}
                : new int[]{0xFFE0FAF0, ui.background(), ui.background(), ui.background(), ui.background(), ui.background(), 0xFFE7FAF2});
        int r = ui.dp(32);
        glass.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});
        glass.setStroke(Math.max(1, ui.dp(1)), ui.dark ? 0xFF547573 : 0xFFD5E5DD);
        scroll.setBackground(glass);
        scroll.setClipToOutline(true);
        scroll.addView(page);
        Ui.airy(page);
        page.setClickable(true);
        page.setFocusable(false);
        page.setFilterTouchesWhenObscured(true);
        int edge = ui.edge();
        page.setPadding(edge, 0, edge, ui.dp(24));
        FrameLayout handle = new FrameLayout(app);
        View stripe = new View(app);
        stripe.setBackground(ui.box(ui.muted(), 0, 3));
        handle.addView(stripe, new LayoutParams(ui.dp(40), ui.dp(4), Gravity.CENTER));
        handle.setContentDescription(Lang.t("close"));
        ui.touch(handle, app::onBackPressed);
        handle.setOnTouchListener(this::drag);
        page.addView(handle, Ui.wide(0));
    }

    /** The height of the bar below the last button. */
    public void foot(int bar) {
        View page = scroll.getChildAt(0);
        page.setPadding(page.getPaddingLeft(), page.getPaddingTop(), page.getPaddingRight(), ui.dp(24) + bar);
    }

    private boolean drag(View view, MotionEvent event) {
        if (velocity == null) velocity = VelocityTracker.obtain();
        velocity.addMovement(event);
        int action = event.getActionMasked();
        float speed = 0;
        if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
            velocity.computeCurrentVelocity(1000);
            speed = velocity.getYVelocity();
            // Before anything else: closing the sheet takes it away under the finger, and Android sends this view a cancel in between.
            velocity.recycle();
            velocity = null;
        }
        switch (action) {
            case MotionEvent.ACTION_DOWN:
                scroll.animate().cancel();
                down = event.getRawY() - scroll.getTranslationY();
                view.getParent().requestDisallowInterceptTouchEvent(true);
                break;
            case MotionEvent.ACTION_MOVE:
                float move = event.getRawY()-down;
                if (Ui.motion()) scroll.setTranslationY(move < 0 ? move*.14f : move);
                break;
            case MotionEvent.ACTION_UP:
                float distance = event.getRawY() - down;
                if (distance > scroll.getHeight()*.32f || speed > ui.dp(550) || Math.abs(distance) < ui.dp(6)) {
                    view.performClick();
                    break;
                }
                // A short drag returns to rest.
            case MotionEvent.ACTION_CANCEL: settle(); break;
        }
        return true;
    }

    private void settle() {
        if (Ui.motion()) scroll.animate().translationY(0).setInterpolator(t -> {
            double time = t * .4;
            return (float)(1 - Math.exp(-16*time)*(Math.cos(9.165*time)+1.746*Math.sin(9.165*time)));
        }).setDuration(210).start();
        else scroll.setTranslationY(0);
    }

    public void present() {
        if (!Ui.motion()) return;
        setAlpha(0);
        animate().alpha(1).setDuration(180).setInterpolator(Ui.EASE).start();
        scroll.setTranslationY(ui.dp(96));
        scroll.animate().translationY(0).setInterpolator(Ui.EASE).setDuration(210).start();
    }
}
