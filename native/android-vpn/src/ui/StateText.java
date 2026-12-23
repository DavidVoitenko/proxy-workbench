// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.Typeface;
import android.view.Gravity;
import android.view.View;
import android.widget.FrameLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.state.Lang;

/** A stable live region with two lines of type that take turns being visible. */
public final class StateText extends FrameLayout {
    private final Ui ui;
    private TextView current, old;

    public StateText(Ui ui, int size, int weight, int color, boolean live) {
        super(ui.activity);
        this.ui = ui;
        current = line(size, weight, color);
        old = line(size, weight, color);
        old.setVisibility(GONE);
        if (live) setAccessibilityLiveRegion(ACCESSIBILITY_LIVE_REGION_POLITE);
    }

    private TextView line(int size, int weight, int color) {
        TextView text = new TextView(getContext());
        text.setGravity(Gravity.CENTER);
        text.setTextSize(size);
        text.setTextColor(color);
        text.setTypeface(Typeface.create(Typeface.DEFAULT, weight, false));
        text.setFontFeatureSettings("tnum");
        text.setIncludeFontPadding(false);
        text.setLineSpacing(0, 1.06f);
        text.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        if (size == 34 || size == 30) {
            text.setLetterSpacing(Lang.spacing(-.025f));
            text.setAccessibilityHeading(true);
        }
        addView(text, new LayoutParams(LayoutParams.MATCH_PARENT, LayoutParams.WRAP_CONTENT, Gravity.CENTER));
        return text;
    }

    public void show(String value, int color) {
        value = Ui.tidy(value);
        if (value.contentEquals(current.getText())) {
            current.setTextColor(color);
            return;
        }
        boolean animate = Ui.motion() && isLaidOut() && isShown() && current.length() != 0;
        old.animate().cancel();
        current.animate().cancel();
        TextView swap = old;
        old = current;
        current = swap;
        old.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        current.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
        current.setTextColor(color);
        current.setText(value);
        current.setVisibility(VISIBLE);
        if (animate) {
            TextView outgoing = old;
            outgoing.animate().alpha(0).translationY(-ui.dp(8)).setInterpolator(Ui.EASE).setDuration(158)
                .withEndAction(() -> outgoing.setVisibility(View.GONE)).start();
            ui.enter(current, 42, false);
        } else {
            old.setVisibility(GONE);
            current.setAlpha(1);
            current.setTranslationY(0);
        }
    }

    @Override protected void onDetachedFromWindow() {
        old.animate().cancel();
        current.animate().cancel();
        super.onDetachedFromWindow();
    }
}
