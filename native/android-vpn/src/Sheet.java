// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.graphics.drawable.GradientDrawable;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.animation.OvershootInterpolator;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.ScrollView;

/** Inside the secure activity window, above a paused page. Only the grip steals vertical drags. */
final class Sheet extends FrameLayout {
    final ScrollView scroll;
    private final Ui ui;
    private final MainActivity app;
    private float down;

    Sheet(MainActivity app, Ui ui, LinearLayout page) {
        super(app);
        this.app = app;
        this.ui = ui;
        setBackgroundColor(ui.dark ? 0x9102070D : 0x55102220);
        setFilterTouchesWhenObscured(true);
        setOnClickListener(v -> app.onBackPressed());
        setContentDescription(Lang.t("close"));

        scroll = new ScrollView(app);
        scroll.setOverScrollMode(OVER_SCROLL_IF_CONTENT_SCROLLS);
        int width = Math.min(ui.dp(560), app.getResources().getDisplayMetrics().widthPixels);
        addView(scroll, new LayoutParams(width, LayoutParams.WRAP_CONTENT, Gravity.BOTTOM | Gravity.CENTER_HORIZONTAL));
        GradientDrawable glass = new GradientDrawable(GradientDrawable.Orientation.TOP_BOTTOM,
            ui.dark ? new int[]{0xFF172735, 0xFF101B27, 0xFF0D1520} : new int[]{0xFFFFFFFF, 0xFFF1FAF6});
        int r = ui.dp(32);
        glass.setCornerRadii(new float[]{r,r,r,r,0,0,0,0});
        glass.setStroke(Math.max(1, ui.dp(1)), ui.dark ? 0xFF354A5E : 0xFFD5E5DD);
        scroll.setBackground(glass);
        scroll.setClipToOutline(true);
        scroll.addView(page);
        page.setClickable(true);
        page.setFilterTouchesWhenObscured(true);
        page.setPadding(ui.dp(18), 0, ui.dp(18), ui.dp(28));
        FrameLayout handle = new FrameLayout(app);
        View stripe = new View(app);
        stripe.setBackground(ui.box(ui.muted(), 0, 3));
        handle.addView(stripe, new LayoutParams(ui.dp(40), ui.dp(4), Gravity.CENTER));
        handle.setContentDescription(Lang.t("close"));
        ui.touch(handle, app::onBackPressed);
        handle.setOnTouchListener(this::drag);
        page.addView(handle, Ui.wide(0));
    }

    private boolean drag(View view, MotionEvent event) {
        switch (event.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
                scroll.animate().cancel();
                down = event.getRawY() - scroll.getTranslationY();
                view.getParent().requestDisallowInterceptTouchEvent(true);
                break;
            case MotionEvent.ACTION_MOVE:
                if (Ui.motion()) scroll.setTranslationY(Math.max(0, event.getRawY() - down));
                break;
            case MotionEvent.ACTION_UP:
                float distance = event.getRawY() - down;
                if (distance > ui.dp(64) || Math.abs(distance) < ui.dp(6)) {
                    view.performClick();
                    break;
                }
                // A short drag returns to rest.
            case MotionEvent.ACTION_CANCEL: settle(); break;
        }
        return true;
    }

    private void settle() {
        if (Ui.motion()) scroll.animate().translationY(0).setInterpolator(new OvershootInterpolator(.45f)).setDuration(400).start();
        else scroll.setTranslationY(0);
    }

    void present() {
        if (!Ui.motion()) return;
        setAlpha(0);
        animate().alpha(1).setDuration(220).setInterpolator(Ui.EASE).start();
        scroll.setTranslationY(ui.dp(96));
        settle();
    }
}
