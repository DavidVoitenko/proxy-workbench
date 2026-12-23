// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ValueAnimator;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.state.Lang;

/** Four-step connecting progress card with animated marks, connecting rails, and smooth server counter. */
public final class StepTrack extends LinearLayout {
    private static final int COUNT = 4;
    private final Ui ui;
    private final StepMark[] marks = new StepMark[COUNT];
    private final TextView[] labels = new TextView[COUNT];
    private final TextView count;
    private final Paint railPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final float[] railFill = new float[COUNT - 1];
    private final ValueAnimator[] railAnim = new ValueAnimator[COUNT - 1];
    private ValueAnimator countAnim;
    private int current = -1, targetDone, shownDone, lastTotal;
    private boolean lastProving, active;
    private AutoWay.Way lastWay;

    public StepTrack(Ui ui, boolean compact) {
        super(ui.activity);
        this.ui = ui;
        setOrientation(VERTICAL);
        setWillNotDraw(false);
        Glass.apply(ui, this, Glass.CARD, Ui.RADIUS_CARD);
        int hPad = ui.dp(16);
        int vPad = ui.dp(12);
        setPadding(hPad, vPad, hPad, vPad);
        railPaint.setStrokeCap(Paint.Cap.ROUND);
        railPaint.setStrokeWidth(Math.max(1.5f, ui.dp(2)));

        String[] texts = {
            Lang.t("step_network"),
            Lang.t("ui_step_server"),
            Lang.t("ui_step_site"),
            Lang.t("ui_step_ready")
        };
        int markSize = ui.dp(compact ? 22 : 24);
        int rowHeight = ui.dp(compact ? 34 : 38);
        TextView counter = null;
        for (int i = 0; i < COUNT; i++) {
            LinearLayout row = new LinearLayout(ui.activity);
            row.setOrientation(HORIZONTAL);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setBaselineAligned(false);
            row.setMinimumHeight(rowHeight);
            StepMark mark = new StepMark(ui, i == 0 ? 0 : 1);
            marks[i] = mark;
            row.addView(mark, new LayoutParams(markSize, markSize));

            TextView label = ui.type(row, texts[i], compact ? 15 : 16, i == 0 ? 700 : 500);
            label.setTextColor(i == 0 ? ui.text() : ui.muted());
            LayoutParams lp = Ui.share();
            lp.setMarginStart(ui.dp(12));
            label.setLayoutParams(lp);
            labels[i] = label;

            if (i == 1) {
                counter = ui.type(row, "", compact ? 14 : 15, 600);
                counter.setTextColor(ui.ink());
                counter.setFontFeatureSettings("tnum");
                LayoutParams cp = new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
                cp.setMarginStart(ui.dp(8));
                counter.setLayoutParams(cp);
                counter.setVisibility(GONE);
            }
            addView(row, Ui.wide(0));
        }
        count = counter;
    }

    public void update(int step, boolean proving, int done, int total, AutoWay.Way way) {
        int clamped = Math.max(0, Math.min(COUNT - 1, step));
        boolean stepChanged = clamped != current;
        current = clamped;
        for (int i = 0; i < COUNT; i++) {
            int phase = i < current ? -1 : i == current ? 0 : 1;
            marks[i].setPhase(phase);
            marks[i].active(active && i == current);
            int color = i < current ? ui.good() : i == current ? ui.text() : ui.muted();
            labels[i].setTextColor(color);
            labels[i].setTypeface(android.graphics.Typeface.create(
                android.graphics.Typeface.DEFAULT, i == current ? 700 : 500, false));
            labels[i].setAccessibilityLiveRegion(i == current ? ACCESSIBILITY_LIVE_REGION_POLITE : ACCESSIBILITY_LIVE_REGION_NONE);
            if (i == current) {
                if (way == AutoWay.Way.RESERVE) labels[i].setTooltipText(Lang.t("home_reserve"));
                else if (way == AutoWay.Way.PUBLIC) labels[i].setTooltipText(Lang.t("home_public"));
                else if (way == AutoWay.Way.WITHOUT_SERVER) labels[i].setTooltipText(Lang.t("home_alone"));
                else labels[i].setTooltipText(null);
            } else {
                labels[i].setTooltipText(null);
            }
        }
        if (proving != lastProving || stepChanged) {
            lastProving = proving;
            Ui.put(labels[2], Lang.t(proving && current == 2 ? "home_proving" : "ui_step_site"));
        }
        for (int i = 0; i < COUNT - 1; i++) {
            float target = i < current ? 1f : 0f;
            if (railAnim[i] != null) {
                railAnim[i].cancel();
                railAnim[i] = null;
            }
            if (railFill[i] != target) {
                if (Ui.motion() && isLaidOut() && isShown() && active) {
                    int idx = i;
                    ValueAnimator anim = ValueAnimator.ofFloat(railFill[i], target);
                    anim.setDuration(220);
                    anim.setInterpolator(Ui.EASE);
                    anim.addUpdateListener(a -> {
                        railFill[idx] = (Float) a.getAnimatedValue();
                        invalidate();
                    });
                    railAnim[i] = anim;
                    anim.start();
                } else {
                    railFill[i] = target;
                    invalidate();
                }
            }
        }
        lastTotal = total;
        lastWay = way;
        boolean showCount = current == 1 && total > 0;
        count.setVisibility(showCount ? VISIBLE : GONE);
        if (showCount) {
            if (done != targetDone || !count.isShown()) {
                int from = targetDone > 0 && done > shownDone && shownDone <= done ? shownDone : done;
                targetDone = done;
                if (countAnim != null) {
                    countAnim.cancel();
                    countAnim = null;
                }
                if (Ui.motion() && active && isLaidOut() && isShown() && from != done) {
                    countAnim = ValueAnimator.ofInt(from, done);
                    countAnim.setDuration(200);
                    countAnim.setInterpolator(Ui.EASE);
                    countAnim.addUpdateListener(a -> {
                        shownDone = (Integer) a.getAnimatedValue();
                        writeCount(shownDone, lastTotal, lastWay);
                    });
                    countAnim.start();
                } else {
                    shownDone = done;
                    writeCount(done, total, way);
                }
            } else {
                writeCount(shownDone, total, way);
            }
        } else {
            targetDone = shownDone = 0;
            if (countAnim != null) {
                countAnim.cancel();
                countAnim = null;
            }
        }
    }

    private void writeCount(int done, int total, AutoWay.Way way) {
        boolean tor = way == AutoWay.Way.TOR;
        Ui.put(count, tor ? Lang.t("home_tor", "\u2066" + Lang.number(done) + "%\u2069") : Face.word("progress", done, total));
        boolean reserve = way == AutoWay.Way.RESERVE;
        count.setContentDescription(tor ? null : Lang.t(reserve ? "home_reserve_progress" : "home_progress", done, total));
    }

    public void active(boolean value) {
        active = value;
        for (int i = 0; i < COUNT; i++) marks[i].active(active && i == current);
        if (!active) cancelAnimations();
    }

    public void stop() {
        active = false;
        for (int i = 0; i < COUNT; i++) marks[i].active(false);
        cancelAnimations();
    }

    private void cancelAnimations() {
        for (int i = 0; i < railAnim.length; i++) {
            if (railAnim[i] != null) {
                railAnim[i].cancel();
                railAnim[i] = null;
            }
        }
        if (countAnim != null) {
            countAnim.cancel();
            countAnim = null;
        }
    }

    @Override protected void onDetachedFromWindow() {
        stop();
        super.onDetachedFromWindow();
    }

    @Override protected void onDraw(Canvas canvas) {
        super.onDraw(canvas);
        if (getChildCount() < COUNT) return;
        for (int i = 0; i < COUNT - 1; i++) {
            View topRow = getChildAt(i);
            View botRow = getChildAt(i + 1);
            StepMark topMark = marks[i];
            StepMark botMark = marks[i + 1];
            float x = topRow.getLeft() + topMark.getLeft() + topMark.getWidth() * .5f;
            float r = topMark.getHeight() * .44f;
            float y0 = topRow.getTop() + topMark.getTop() + topMark.getHeight() * .5f + r + ui.dp(2);
            float y1 = botRow.getTop() + botMark.getTop() + botMark.getHeight() * .5f - r - ui.dp(2);
            if (y1 <= y0) continue;
            railPaint.setColor(ui.muted());
            railPaint.setAlpha(68);
            canvas.drawLine(x, y0, x, y1, railPaint);
            float f = railFill[i];
            if (f > 0f) {
                railPaint.setColor(ui.emerald());
                railPaint.setAlpha(255);
                canvas.drawLine(x, y0, x, y0 + (y1 - y0) * f, railPaint);
            }
        }
        railPaint.setAlpha(255);
    }
}
