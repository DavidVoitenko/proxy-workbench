// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ValueAnimator;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.Rect;
import android.view.View;
import android.view.animation.LinearInterpolator;

/** Step indicator with animated completion checkmark and cleanly cancelled active spinner. */
public final class StepMark extends View {
    private final Ui ui;
    private int phase;
    private boolean active;
    private float checkProgress = 1f;
    private float spinAngle;
    private ValueAnimator checkAnim;
    private ValueAnimator spin;
    private final Paint stroke = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Rect visible = new Rect();

    public StepMark(Ui ui, int phase) {
        super(ui.activity);
        this.ui = ui;
        this.phase = phase;
        this.checkProgress = phase < 0 ? 1f : 0f;
        stroke.setStrokeCap(Paint.Cap.ROUND);
        stroke.setStrokeJoin(Paint.Join.ROUND);
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    public int phase() { return phase; }

    public void setPhase(int next) {
        int clamped = next < 0 ? -1 : next > 0 ? 1 : 0;
        if (clamped == phase) return;
        int prev = phase;
        phase = clamped;
        if (checkAnim != null) {
            checkAnim.cancel();
            checkAnim = null;
        }
        if (phase < 0) {
            if (prev >= 0 && Ui.motion() && isLaidOut() && isShown()) {
                checkProgress = 0f;
                checkAnim = ValueAnimator.ofFloat(0f, 1f);
                checkAnim.setDuration(220);
                checkAnim.setInterpolator(Ui.EASE);
                checkAnim.addUpdateListener(a -> {
                    checkProgress = (Float) a.getAnimatedValue();
                    invalidate();
                });
                checkAnim.start();
            } else {
                checkProgress = 1f;
            }
        } else {
            checkProgress = 0f;
        }
        syncSpin();
        invalidate();
    }

    public void active(boolean value) {
        active = value;
        syncSpin();
        if (active && phase == 0) invalidate();
    }

    private void syncSpin() {
        if (spin != null) {
            spin.cancel();
            spin = null;
        }
        if (phase != 0 || !active || !Ui.motion() || !isShown() || getWindowVisibility() != VISIBLE || !getLocalVisibleRect(visible)) {
            return;
        }
        spin = ValueAnimator.ofFloat(0f, 360f);
        spin.setDuration(900);
        spin.setInterpolator(new LinearInterpolator());
        spin.setRepeatCount(ValueAnimator.INFINITE);
        spin.addUpdateListener(a -> {
            spinAngle = (Float) a.getAnimatedValue();
            invalidate();
        });
        spin.start();
    }

    @Override protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        syncSpin();
    }

    @Override public void onVisibilityAggregated(boolean isVisible) {
        super.onVisibilityAggregated(isVisible);
        syncSpin();
        if (isVisible && active && phase == 0) invalidate();
    }

    @Override protected void onDetachedFromWindow() {
        if (spin != null) {
            spin.cancel();
            spin = null;
        }
        if (checkAnim != null) {
            checkAnim.cancel();
            checkAnim = null;
        }
        super.onDetachedFromWindow();
    }

    @Override protected void onDraw(Canvas c) {
        float r = Math.min(getWidth(), getHeight()) * .44f;
        float cx = getWidth() * .5f, cy = getHeight() * .5f;
        stroke.setStrokeWidth(Math.max(1.5f, ui.dp(2)));
        if (phase == 0) {
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setColor(ui.emerald());
            c.save();
            c.translate(cx, cy);
            if (spin != null) c.rotate(spinAngle);
            for (int i = 0; i < 9; i++) {
                stroke.setAlpha(255 - i * 24);
                c.drawLine(0, r * .62f, 0, r, stroke);
                c.rotate(-40);
            }
            stroke.setAlpha(255);
            c.restore();
        } else if (phase > 0) {
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setColor(ui.muted());
            stroke.setAlpha(140);
            c.drawCircle(cx, cy, r, stroke);
            stroke.setAlpha(255);
        } else {
            stroke.setStyle(Paint.Style.FILL);
            stroke.setColor(ui.emerald());
            stroke.setAlpha(255);
            c.drawCircle(cx, cy, r, stroke);
            stroke.setStyle(Paint.Style.STROKE);
            stroke.setColor(ui.dark ? 0xFF03150F : 0xFFFFFFFF);
            stroke.setStrokeWidth(Math.max(1.5f, r * .24f));
            float x0 = cx - r * .44f, y0 = cy + r * .02f;
            float x1 = cx - r * .10f, y1 = cy + r * .34f;
            float x2 = cx + r * .46f, y2 = cy - r * .32f;
            float t = checkProgress;
            if (t <= .42f) {
                float p = t / .42f;
                c.drawLine(x0, y0, x0 + (x1 - x0) * p, y0 + (y1 - y0) * p, stroke);
            } else {
                c.drawLine(x0, y0, x1, y1, stroke);
                float p = Math.min(1f, (t - .42f) / .58f);
                c.drawLine(x1, y1, x1 + (x2 - x1) * p, y1 + (y2 - y1) * p, stroke);
            }
        }
    }
}
