// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ValueAnimator;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.os.SystemClock;
import android.view.View;
import org.proxyworkbench.vpn.state.ServiceFace;

/** Original service sign with an optional status badge at the bottom corner. Zero allocations in onDraw. */
public final class ServiceBadgeView extends View {
    private final Ui ui;
    private final ServiceFace.Sign sign;
    private final boolean compact;
    private final boolean rtl;
    private final float unit;
    private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF tileRect = new RectF();
    private final RectF badgeRect = new RectF();
    private final Path markPath = new Path();
    private final Drawable brandDrawable;
    private final Drawable callDrawable;
    private final Runnable spinTick = this::invalidate;
    private ServiceFace.Badge badge;
    private ValueAnimator popAnim;
    private float popScale = 1f;

    public ServiceBadgeView(Ui ui, ServiceFace.Sign sign, ServiceFace.Badge badge, boolean compact) {
        super(ui.activity);
        this.ui = ui;
        this.sign = sign;
        this.badge = badge;
        this.compact = compact;
        this.rtl = ui.rtl();
        this.unit = ui.dp(100) / 100f;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);

        strokePaint.setStyle(Paint.Style.STROKE);
        strokePaint.setStrokeCap(Paint.Cap.ROUND);
        strokePaint.setStrokeJoin(Paint.Join.ROUND);

        textPaint.setColor(sign.fgColor);
        textPaint.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
        textPaint.setTextAlign(Paint.Align.CENTER);

        Drawable loadedBrand = null;
        if (sign.mark == ServiceFace.Mark.DRAWABLE && sign.drawable != null) {
            int resId = ui.activity.getResources().getIdentifier(sign.drawable, "drawable", ui.activity.getPackageName());
            if (resId != 0) loadedBrand = ui.activity.getDrawable(resId).mutate();
        }
        brandDrawable = loadedBrand;

        Drawable loadedCall = null;
        if (sign.mark == ServiceFace.Mark.CALL) {
            int resId = ui.activity.getResources().getIdentifier("line_call", "drawable", ui.activity.getPackageName());
            if (resId != 0) {
                loadedCall = ui.activity.getDrawable(resId).mutate();
                loadedCall.setTint(sign.fgColor);
            }
        }
        callDrawable = loadedCall;
    }

    /** Lightweight Drawable wrapper for chips or field icons (sign with optional corner badge). */
    public static Drawable drawable(Ui ui, ServiceFace.Sign sign, ServiceFace.Badge badge, int sizeDp) {
        return new SignDrawable(ui, sign, badge, ui.dp(sizeDp));
    }

    public ServiceFace.Badge badge() { return badge; }

    public void setBadge(ServiceFace.Badge next) {
        if (next == badge) return;
        ServiceFace.Badge prev = badge;
        badge = next;
        removeCallbacks(spinTick);
        if (popAnim != null) {
            popAnim.cancel();
            popAnim = null;
        }
        boolean settled = (prev == ServiceFace.Badge.CHECKING || prev == ServiceFace.Badge.NOT_CHECKED)
            && (next == ServiceFace.Badge.OPENED || next == ServiceFace.Badge.SLOW || next == ServiceFace.Badge.CLOSED);
        if (settled && Ui.motion() && isLaidOut() && isShown()) {
            popScale = .72f;
            popAnim = ValueAnimator.ofFloat(.72f, 1f);
            popAnim.setDuration(180);
            popAnim.setInterpolator(Ui.EASE);
            popAnim.addUpdateListener(a -> {
                popScale = (Float) a.getAnimatedValue();
                invalidate();
            });
            popAnim.start();
        } else {
            popScale = 1f;
        }
        invalidate();
    }

    @Override protected void onMeasure(int widthSpec, int heightSpec) {
        int def = ui.dp(compact ? 24 : (ui.large() ? 36 : Parts.TILE));
        int w = resolveSize(def, widthSpec);
        int h = resolveSize(def, heightSpec);
        setMeasuredDimension(w, h);
    }

    @Override public void onVisibilityAggregated(boolean isVisible) {
        super.onVisibilityAggregated(isVisible);
        if (!isVisible) removeCallbacks(spinTick);
        else if (badge == ServiceFace.Badge.CHECKING) invalidate();
    }

    @Override protected void onDetachedFromWindow() {
        removeCallbacks(spinTick);
        if (popAnim != null) {
            popAnim.cancel();
            popAnim = null;
        }
        super.onDetachedFromWindow();
    }

    @Override protected void onDraw(Canvas c) {
        int w = getWidth(), h = getHeight();
        if (w <= 0 || h <= 0) return;
        float side = Math.min(w, h);
        float ox = (w - side) * .5f;
        float oy = (h - side) * .5f;
        boolean hasBadge = badge != null;
        float inset = hasBadge ? side * .10f : 0f;
        float tLeft = ox + (rtl && hasBadge ? inset : 0f);
        float tRight = ox + side - (!rtl && hasBadge ? inset : 0f);
        float tTop = oy;
        float tBottom = oy + side - (hasBadge ? inset : 0f);
        tileRect.set(tLeft, tTop, tRight, tBottom);

        drawSign(c, ui, sign, tileRect, brandDrawable, callDrawable, fillPaint, strokePaint, textPaint, markPath, unit);

        if (!hasBadge) return;
        float r = Math.max(4.5f * unit, side * (compact ? .24f : .21f));
        float cx = rtl ? ox + r : ox + side - r;
        float cy = oy + side - r;
        c.save();
        if (popScale != 1f) c.scale(popScale, popScale, cx, cy);
        boolean animateSpin = badge == ServiceFace.Badge.CHECKING && Ui.motion() && isShown() && getWindowVisibility() == VISIBLE;
        float angle = animateSpin ? (SystemClock.uptimeMillis() % 900L) * .4f : 0f;
        drawBadge(c, ui, badge, cx, cy, r, angle, badgeRect, fillPaint, strokePaint, markPath, unit);
        c.restore();
        if (animateSpin) {
            removeCallbacks(spinTick);
            postDelayed(spinTick, 34);
        }
    }

    static void drawSign(
            Canvas c, Ui ui, ServiceFace.Sign sign, RectF rect,
            Drawable brandDrawable, Drawable callDrawable,
            Paint fillPaint, Paint strokePaint, Paint textPaint, Path markPath, float unit) {
        float w = rect.width(), h = rect.height();
        float radius = w * .28f;
        if (sign.mark == ServiceFace.Mark.DRAWABLE && brandDrawable != null) {
            brandDrawable.setBounds(Math.round(rect.left), Math.round(rect.top), Math.round(rect.right), Math.round(rect.bottom));
            brandDrawable.draw(c);
            return;
        }
        fillPaint.setStyle(Paint.Style.FILL);
        fillPaint.setColor(ui.dark ? sign.fillDark : sign.fillLight);
        c.drawRoundRect(rect, radius, radius, fillPaint);

        // Subtle crisp top sheen and hairline edge
        fillPaint.setColor(0x1EFFFFFF);
        float sheenBottom = rect.top + h * .44f;
        c.save();
        c.clipRect(rect.left, rect.top, rect.right, sheenBottom);
        c.drawRoundRect(rect, radius, radius, fillPaint);
        c.restore();

        strokePaint.setColor(ui.dark ? 0x38FFFFFF : 0x24000000);
        strokePaint.setStrokeWidth(Math.max(1f, unit * .75f));
        c.drawRoundRect(rect, radius, radius, strokePaint);

        float cx = rect.centerX(), cy = rect.centerY();
        if (sign.mark == ServiceFace.Mark.CALL && callDrawable != null) {
            int pad = Math.round(w * .22f);
            callDrawable.setBounds(Math.round(rect.left) + pad, Math.round(rect.top) + pad,
                Math.round(rect.right) - pad, Math.round(rect.bottom) - pad);
            callDrawable.draw(c);
        } else if (sign.mark == ServiceFace.Mark.DIAMOND) {
            float d = w * .28f;
            float inner = d * .30f;
            markPath.rewind();
            markPath.moveTo(cx, cy - d);
            markPath.quadTo(cx + inner * .4f, cy - inner * .4f, cx + d, cy);
            markPath.quadTo(cx + inner * .4f, cy + inner * .4f, cx, cy + d);
            markPath.quadTo(cx - inner * .4f, cy + inner * .4f, cx - d, cy);
            markPath.quadTo(cx - inner * .4f, cy - inner * .4f, cx, cy - d);
            markPath.close();
            fillPaint.setColor(sign.fgColor);
            c.drawPath(markPath, fillPaint);
        } else if (sign.mark == ServiceFace.Mark.PLANE) {
            markPath.rewind();
            markPath.moveTo(cx + w * .26f, cy - h * .20f);
            markPath.lineTo(cx - w * .28f, cy + h * .02f);
            markPath.lineTo(cx - w * .04f, cy + h * .09f);
            markPath.lineTo(cx + w * .09f, cy + h * .26f);
            markPath.close();
            fillPaint.setColor(sign.fgColor);
            c.drawPath(markPath, fillPaint);
            strokePaint.setColor(ui.dark ? sign.fillDark : sign.fillLight);
            strokePaint.setStrokeWidth(Math.max(1f, w * .05f));
            c.drawLine(cx - w * .04f, cy + h * .09f, cx + w * .17f, cy - h * .10f, strokePaint);
        } else if (sign.mark == ServiceFace.Mark.NOTE) {
            float sw = Math.max(1.4f, w * .09f);
            strokePaint.setStrokeWidth(sw);
            // Offset cyan & white echo for crisp original note mark
            strokePaint.setColor(0xFF25F4EE);
            drawNote(c, cx - w * .03f, cy - h * .02f, w, h, strokePaint, fillPaint);
            strokePaint.setColor(sign.fgColor);
            drawNote(c, cx + w * .01f, cy + h * .01f, w, h, strokePaint, fillPaint);
        } else {
            String glyph = sign.glyph;
            float size = glyph.length() <= 1 ? w * .54f : w * .40f;
            textPaint.setTextSize(size);
            textPaint.setColor(sign.fgColor);
            float baseline = cy - (textPaint.descent() + textPaint.ascent()) * .5f;
            c.drawText(glyph, cx, baseline, textPaint);
        }
    }

    private static void drawNote(Canvas c, float cx, float cy, float w, float h, Paint strokePaint, Paint fillPaint) {
        float stemX = cx + w * .06f;
        float topY = cy - h * .22f;
        float botY = cy + h * .14f;
        c.drawLine(stemX, topY, stemX, botY, strokePaint);
        c.drawLine(stemX, topY, stemX + w * .15f, topY + h * .07f, strokePaint);
        fillPaint.setColor(strokePaint.getColor());
        c.drawCircle(stemX - w * .10f, botY, w * .105f, fillPaint);
    }

    static void drawBadge(
            Canvas c, Ui ui, ServiceFace.Badge badge, float cx, float cy, float r, float spinAngle,
            RectF badgeRect, Paint fillPaint, Paint strokePaint, Path markPath, float unit) {
        float ring = Math.max(1.2f * unit, r * .22f);
        fillPaint.setStyle(Paint.Style.FILL);
        fillPaint.setColor(ui.dark ? 0xFF0E1A1A : 0xFFFFFFFF);
        c.drawCircle(cx, cy, r + ring, fillPaint);

        int bg;
        switch (badge) {
            case OPENED: bg = ui.dark ? 0xFF10B981 : 0xFF059669; break;
            case SLOW: bg = ui.dark ? 0xFFF59E0B : 0xFFB45309; break;
            case CLOSED: bg = ui.dark ? 0xFFEF4444 : 0xFFDC2626; break;
            case CHECKING: bg = ui.dark ? 0xFF123029 : 0xFFD9F7EC; break;
            default: bg = ui.dark ? 0xFF38556B : 0xFF64748B; break;
        }
        fillPaint.setColor(bg);
        c.drawCircle(cx, cy, r, fillPaint);

        float sw = Math.max(1.1f, r * .26f);
        strokePaint.setStrokeWidth(sw);
        if (badge == ServiceFace.Badge.OPENED) {
            strokePaint.setColor(0xFFFFFFFF);
            markPath.rewind();
            markPath.moveTo(cx - r * .44f, cy + r * .02f);
            markPath.lineTo(cx - r * .10f, cy + r * .36f);
            markPath.lineTo(cx + r * .46f, cy - r * .30f);
            c.drawPath(markPath, strokePaint);
        } else if (badge == ServiceFace.Badge.SLOW) {
            strokePaint.setColor(ui.dark ? 0xFF1F1300 : 0xFFFFFFFF);
            c.drawLine(cx - r * .38f, cy, cx + r * .38f, cy, strokePaint);
        } else if (badge == ServiceFace.Badge.CLOSED) {
            strokePaint.setColor(0xFFFFFFFF);
            float d = r * .34f;
            c.drawLine(cx - d, cy - d, cx + d, cy + d, strokePaint);
            c.drawLine(cx + d, cy - d, cx - d, cy + d, strokePaint);
        } else if (badge == ServiceFace.Badge.CHECKING) {
            strokePaint.setColor(ui.dark ? 0xFF36F1B0 : 0xFF047552);
            float ar = r * .58f;
            badgeRect.set(cx - ar, cy - ar, cx + ar, cy + ar);
            c.save();
            c.rotate(spinAngle, cx, cy);
            c.drawArc(badgeRect, 0, 210, false, strokePaint);
            c.restore();
        } else {
            strokePaint.setColor(0xFFFFFFFF);
            c.drawLine(cx, cy - r * .34f, cx, cy + r * .06f, strokePaint);
            c.drawLine(cx, cy + r * .06f, cx + r * .26f, cy + r * .22f, strokePaint);
        }
    }

    private static final class SignDrawable extends Drawable {
        private final Ui ui;
        private final ServiceFace.Sign sign;
        private final ServiceFace.Badge badge;
        private final int size;
        private final float unit;
        private final Paint fillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint strokePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Paint textPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF tileRect = new RectF();
        private final RectF badgeRect = new RectF();
        private final Path markPath = new Path();
        private final Drawable brandDrawable;
        private final Drawable callDrawable;

        SignDrawable(Ui ui, ServiceFace.Sign sign, ServiceFace.Badge badge, int size) {
            this.ui = ui;
            this.sign = sign;
            this.badge = badge;
            this.size = size;
            this.unit = ui.dp(100) / 100f;
            strokePaint.setStyle(Paint.Style.STROKE);
            strokePaint.setStrokeCap(Paint.Cap.ROUND);
            strokePaint.setStrokeJoin(Paint.Join.ROUND);
            textPaint.setColor(sign.fgColor);
            textPaint.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
            textPaint.setTextAlign(Paint.Align.CENTER);
            Drawable b = null;
            if (sign.mark == ServiceFace.Mark.DRAWABLE && sign.drawable != null) {
                int resId = ui.activity.getResources().getIdentifier(sign.drawable, "drawable", ui.activity.getPackageName());
                if (resId != 0) b = ui.activity.getDrawable(resId).mutate();
            }
            brandDrawable = b;
            Drawable cl = null;
            if (sign.mark == ServiceFace.Mark.CALL) {
                int resId = ui.activity.getResources().getIdentifier("line_call", "drawable", ui.activity.getPackageName());
                if (resId != 0) {
                    cl = ui.activity.getDrawable(resId).mutate();
                    cl.setTint(sign.fgColor);
                }
            }
            callDrawable = cl;
        }

        @Override public void draw(Canvas c) {
            Rect b = getBounds();
            if (b.isEmpty()) return;
            float side = Math.min(b.width(), b.height());
            float ox = b.left + (b.width() - side) * .5f;
            float oy = b.top + (b.height() - side) * .5f;
            boolean hasBadge = badge != null;
            boolean rtl = ui.rtl();
            float inset = hasBadge ? side * .12f : 0f;
            tileRect.set(ox + (rtl && hasBadge ? inset : 0f), oy, ox + side - (!rtl && hasBadge ? inset : 0f), oy + side - (hasBadge ? inset : 0f));
            drawSign(c, ui, sign, tileRect, brandDrawable, callDrawable, fillPaint, strokePaint, textPaint, markPath, unit);
            if (!hasBadge) return;
            float r = Math.max(4f * unit, side * .23f);
            float cx = rtl ? ox + r : ox + side - r;
            float cy = oy + side - r;
            drawBadge(c, ui, badge, cx, cy, r, 0f, badgeRect, fillPaint, strokePaint, markPath, unit);
        }

        @Override public int getIntrinsicWidth() { return size; }
        @Override public int getIntrinsicHeight() { return size; }
        @Override public void setAlpha(int alpha) { }
        @Override public void setColorFilter(ColorFilter colorFilter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }
}
