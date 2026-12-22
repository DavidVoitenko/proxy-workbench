// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.os.SystemClock;
import android.view.HapticFeedbackConstants;
import android.view.MotionEvent;
import android.view.View;
import android.widget.Button;
import org.proxyworkbench.vpn.AutoWay.Mark;
import org.proxyworkbench.vpn.AutoWay.Way;

/** Everything is painted in lens coordinates. A unit is one hundredth of the glass radius. */
final class ConnectView extends View {
    /** WEAK: a connection that worked is being brought back. Amber like a failure, but alive. */
    static final int OFF = 0, SEARCH = 1, ON = 2, TROUBLE = 3, WEAK = 4;
    private static final Way[] WAYS = Way.values();
    /** Every way has an orbit of its own, evenly turned. An ellipse looks the same after half a turn. */
    private static final float TILT = -32, TURN = 180f / WAYS.length;
    private static final Shader.TileMode CLAMP = Shader.TileMode.CLAMP;
    private final Ui ui;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Shader glass, lit, amber, rim, gleam, orbit, ambient, haze, sunset, spark, ribbon;
    private final Path curtain = new Path(), reveal = new Path();
    private final Mark[] marks = new Mark[WAYS.length];
    private final long[] failed = new long[WAYS.length];
    private final float[] from = new float[5], weight = new float[5];
    private boolean visible, active = true;
    private int state = -1;
    private long begin, pressedAt = -1000, releasedAt = -1000;
    private float pressDepth;
    private final Runnable frame = this::invalidate;

    ConnectView(Ui ui, Runnable press) {
        super(ui.activity);
        this.ui = ui;
        setFocusable(true);
        setFilterTouchesWhenObscured(true);
        setOnClickListener(v -> press.run());
        paint.setStrokeCap(Paint.Cap.ROUND);
        boolean dark = ui.dark;
        float[] depths = {0, .48f, .80f, .94f, 1};
        glass = new RadialGradient(0, 6, 98, dark
            ? new int[]{0xFF07121B, 0xFF091923, 0xFF102631, 0xFF264B57, 0xFF427784}
            : new int[]{0xFF115441, 0xFF115E46, 0xFF216E56, 0xFF41876C, 0xFF82C2A6}, depths, CLAMP);
        lit = new RadialGradient(0, 4, 96, dark
            ? new int[]{0xFF006542, 0xFF007C50, 0xFF00B37A, 0xFF00E8A0, 0xFF7DFFDC}
            : new int[]{0xFF03BE7B, 0xFF00AF6B, 0xFF00CE7C, 0xFF03E797, 0xFFA2FFDB}, depths, CLAMP);
        amber = new RadialGradient(0, 6, 98, dark
            ? new int[]{0xFF2D211F, 0xFF382821, 0xFF573823, 0xFF995D28, 0xFFF8B052}
            : new int[]{0xFF673915, 0xFF864815, 0xFFA3601B, 0xFFBD7833, 0xFFF1C485}, depths, CLAMP);
        rim = new SweepGradient(0, 0, new int[]{0x305BAAAB, 0xEEFFFFFF, 0x8068FFE0, 0x205B7587,
            0x4084D0D9, 0xDCEDFFFF, 0x357EA6BE, 0x305BAAAB}, new float[]{0,.16f,.24f,.36f,.5f,.67f,.8f,1});
        gleam = new RadialGradient(-33, -105, 105, new int[]{0xE9FFFFFF, 0x58D7F4FF, 0x13CAEEFF, 0},
            new float[]{0,.34f,.67f,1}, CLAMP);
        orbit = new SweepGradient(0, 0, new int[]{0x5873CABA, 0xEE8BEBD2, 0x5661C6BD, 0x8FA3D7F9,
            0xFFE0FFF7, 0x6095DFD0, 0x5873CABA}, null);
        ambient = glow(dark ? 0xBE276272 : 0xBF388967);
        haze = glow(dark ? 0xEE00E996 : 0xF400DE85);
        sunset = glow(0xCFF59E0B);
        spark = new RadialGradient(0, 0, 25, new int[]{0xFFFFFFFF, 0xFF28FFB1, 0x6045FBC4, 0x0000C888},
            new float[]{0,.2f,.44f,1}, CLAMP);
        ribbon = new LinearGradient(-240, 0, 225, 0, new int[]{0x0000AA92, 0xAA00FFBC, 0x440980D8,
            0xAA20FBCB, 0xFF00ED92, 0x001BE7B0}, null, CLAMP);
        curtain.moveTo(-252, 55);
        curtain.cubicTo(-182, -58, -91, 43, -11, 1);
        curtain.cubicTo(74, -44, 146, 36, 236, -75);
    }

    private static Shader glow(int color) {
        return new RadialGradient(0, 0, 1, new int[]{color, color & 0xFFFFFF | 0x83000000,
            color & 0xFFFFFF | 0x28000000, color & 0xFFFFFF}, new float[]{0,.43f,.71f,1}, CLAMP);
    }

    @Override public CharSequence getAccessibilityClassName() { return Button.class.getName(); }

    void active(boolean value) {
        active = value;
        removeCallbacks(frame);
        if (active) invalidate();
    }

    @Override public void onVisibilityAggregated(boolean shown) {
        super.onVisibilityAggregated(shown);
        visible = shown;
        removeCallbacks(frame);
        if (shown) invalidate();
    }

    @Override protected void onDetachedFromWindow() {
        removeCallbacks(frame);
        super.onDetachedFromWindow();
    }

    void show(int next, AutoWay search) {
        long now = SystemClock.uptimeMillis();
        if (state != next) {
            System.arraycopy(weight, 0, from, 0, weight.length);
            begin = state < 0 || !isLaidOut() || !Ui.motion() ? now - 400 : now;
            state = next;
        }
        for (Way way : WAYS) {
            int i = way.ordinal();
            Mark mark = search.mark(way);
            if (mark == Mark.FAILED && marks[i] != mark) failed[i] = now;
            marks[i] = mark;
        }
        invalidate();
    }

    private float scale() {
        return Math.min(ui.dp(100) / 100f, Math.min(getWidth() / 316f, getHeight() / 332f));
    }

    @Override public boolean onTouchEvent(MotionEvent event) {
        if (event.getActionMasked() == MotionEvent.ACTION_DOWN) {
            if (Math.hypot(event.getX() - getWidth() / 2f, event.getY() - getHeight() / 2f) > 129 * scale()) return false;
            performHapticFeedback(HapticFeedbackConstants.CLOCK_TICK);
            pressedAt = SystemClock.uptimeMillis();
            invalidate();
        } else if (event.getActionMasked() == MotionEvent.ACTION_UP || event.getActionMasked() == MotionEvent.ACTION_CANCEL) {
            releasedAt = SystemClock.uptimeMillis();
            pressDepth = Math.min(1, (releasedAt - pressedAt) / 120f);
            invalidate();
        }
        return super.onTouchEvent(event);
    }

    private static float fraction(long ms, int duration) { return Math.min(1, Math.max(0, ms / (float) duration)); }

    private void brush(Shader shader, int color, float alpha, float width) {
        paint.setShader(shader);
        paint.setColor(color);
        paint.setAlpha(Math.round(Math.max(0, Math.min(1, alpha)) * Color.alpha(color)));
        paint.setStyle(width > 0 ? Paint.Style.STROKE : Paint.Style.FILL);
        paint.setStrokeWidth(width);
    }

    private void disk(Canvas c, float radius, Shader shader, float alpha) {
        if (alpha <= 0) return;
        brush(shader, Color.WHITE, alpha, 0);
        c.drawCircle(0, 0, radius, paint);
    }

    private void halo(Canvas c, Shader shader, float x, float y, float w, float h, float alpha) {
        if (alpha <= 0) return;
        c.save();
        c.translate(x, y);
        c.scale(w, h);
        disk(c, 1, shader, alpha);
        c.restore();
    }

    @Override protected void onDraw(Canvas c) {
        if (state < 0) return;
        long now = SystemClock.uptimeMillis();
        boolean motion = Ui.motion();
        float progress = motion ? fraction(now - begin, 400) : 1;
        float blend = Ui.EASE.getInterpolation(progress);
        for (int i = 0; i < weight.length; i++) weight[i] = from[i] * (1 - blend) + (i == state ? blend : 0);
        float on = weight[ON], warm = weight[TROUBLE] + weight[WEAK], search = weight[SEARCH];
        float time = motion ? now % 120000L * .001f : 0;
        float pulse = (float) Math.sin(time * Math.PI / (state == WEAK ? 1.2 : 4)) * (1 - weight[TROUBLE]);
        float ripple = motion ? fraction(now - pressedAt, 400) : 1;
        float release = motion ? fraction(now - releasedAt, 220) : 1;
        float depth = pressedAt > releasedAt ? fraction(now - pressedAt, 120)
            : pressDepth * (1 - release) * (float) Math.cos(4 * release);

        c.save();
        c.translate(getWidth() / 2f, getHeight() / 2f);
        float scale = scale();
        c.scale(scale, scale);
        halo(c, ambient, 0, ui.dark ? 0 : 22, 162, 140, (ui.dark ? .48f : .69f) * (1 - warm));
        halo(c, sunset, 0, 3, 183, 157, warm * (.63f + .17f * pulse * weight[WEAK]));
        halo(c, haze, 0, 4, 172, 150, search * .37f);
        if (on > 0) aurora(c, on, pulse, state == ON ? progress : 1);
        for (int i = 0; i < WAYS.length; i++) {
            c.save();
            c.rotate(TILT + TURN * i + pulse * 4);
            float a = 142 + pulse * 3, b = 115 - pulse * 2;
            if (ui.dark && warm < 1) {
                brush(orbit, Color.WHITE, (.38f + .17f * search + .46f * on) * (1 - warm), .83f);
                c.drawOval(-a, -b, a, b, paint);
            } else if (!ui.dark) {
                brush(null, 0xFF007454, (.21f + .21f * on) * (1 - warm), 1);
                c.drawOval(-a, -b, a, b, paint);
            }
            if (warm > 0) {
                brush(null, ui.amber(), .42f * warm, .9f);
                c.drawOval(-a, -b, a, b, paint);
            }
            c.restore();
        }
        if (ripple < 1) {
            brush(null, ui.emerald(), 1 - ripple, 2);
            c.drawCircle(0, 0, 97 + 64 * Ui.EASE.getInterpolation(ripple), paint);
        }
        c.save();
        float sink = motion ? 1 - .048f * depth : 1;
        c.scale(sink, sink);
        glass(c, warm, search, on, progress, pulse);
        c.restore();
        if (search > 0 || state == ON && progress < 1) nodes(c, time, pulse, now, search, progress, motion);
        c.restore();
        removeCallbacks(frame);
        if (active && visible && motion && (state != TROUBLE || progress < 1 || ripple < 1 || release < 1))
            postDelayed(frame, 33);
    }

    private void glass(Canvas c, float warm, float search, float on, float progress, float pulse) {
        brush(null, ui.dark ? 0xFF08121A : 0xE5FFFFFF, 1, 0);
        c.drawCircle(0, 0, 100, paint);
        disk(c, 96, glass, 1);
        disk(c, 96, amber, warm);
        if (on > 0) {
            c.save();
            if (state == ON && progress < 1) {
                reveal.rewind();
                reveal.addCircle(0, 0, 100 * Ui.EASE.getInterpolation(progress), Path.Direction.CW);
                c.clipPath(reveal);
            }
            disk(c, 96, lit, Math.min(1, on * 1.5f));
            halo(c, haze, 2, 9, 84, 76, (.35f + .13f * pulse) * on);
            c.restore();
        }
        disk(c, 95, gleam, ui.dark ? .84f : .55f);
        brush(null, ui.dark ? 0xFF669BA8 : 0xFF519880, .58f * (1 - warm), 1.2f);
        c.drawCircle(0, 0, 99, paint);
        brush(rim, Color.WHITE, .95f, 1.45f);
        c.drawCircle(0, 0, 99, paint);
        brush(rim, Color.WHITE, .94f, 1.25f);
        c.drawCircle(0, 0, 95, paint);
        brush(null, ui.dark ? 0xFF29FFBA : 0xFF12A674, .53f * search + .96f * on, 2.3f);
        c.drawCircle(0, 0, 97, paint);
        brush(null, ui.amber(), warm, 2.1f);
        c.drawCircle(0, 0, 97, paint);
        c.save();
        c.rotate(-29);
        halo(c, haze, 0, 91, 62, 11, .18f * (1 - warm) + .35f * search + .47f * on);
        halo(c, sunset, 0, 91, 62, 11, .43f * warm);
        brush(null, Color.WHITE, .3f + .55f * on + .4f * warm, 1.4f);
        c.drawArc(-95, -95, 95, 95, 72, 33, false, paint);
        c.restore();
        int face = ui.dark ? 0xFFAAC8D2 : Color.WHITE;
        if (ui.dark) face = Color.rgb(Math.round(170 + 85 * (warm + on)),
            Math.round(200 + 27 * warm + 55 * on), Math.round(210 - 33 * warm + 45 * on));
        brush(null, face, 1, 5.3f);
        c.drawArc(-25, -22, 25, 28, -53, 286, false, paint);
        c.drawLine(0, -28, 0, -5, paint);
    }

    private void aurora(Canvas c, float on, float pulse, float progress) {
        float expand = Ui.EASE.getInterpolation(progress);
        halo(c, haze, 0, 6, 136 + expand * 122, 154, on * (.91f + pulse * .08f));
        c.save();
        c.rotate(-14 + pulse * 3);
        c.scale(.45f + expand * .64f, .94f);
        // Each veil has a thin lower edge and trails off into the sky above it.
        for (int band = 0; band < 2; band++) {
            c.save();
            c.translate(0, band == 0 ? -32 : 44);
            if (band == 1) c.scale(1.12f, .49f);
            for (int layer = 12; layer > 0; layer--) {
                float density = (13 - layer) / 12f;
                brush(ribbon, Color.WHITE, on * (ui.dark ? .088f : .032f) * (band == 0 ? 1 : .6f)
                    * density, 4 + layer * layer * .49f);
                c.drawPath(curtain, paint);
                c.translate(0, 2);
            }
            c.restore();
        }
        if (ui.dark) {
            halo(c, haze, 160, -48, 43, 75, on * .2f);
            halo(c, haze, 181, -66, 16, 66, on * .18f);
            halo(c, haze, -138, -16, 66, 33, on * .17f);
            for (int i = 0; i < 22; i++) {
                float x = 78 + i * 41 % 120, y = i * 73 % 169 - 95;
                brush(null, 0xFF65FFD0, on * (.16f + .06f * (i % 5) + .1f * pulse), 0);
                c.drawCircle(i % 2 == 0 ? x : -x, y, i % 3 == 0 ? .82f : .48f, paint);
            }
        }
        c.restore();
    }

    private void nodes(Canvas c, float time, float pulse, long now, float search, float progress, boolean motion) {
        for (int i = 0; i < WAYS.length; i++) {
            boolean winner = marks[i] == Mark.CHOSEN;
            float fall = marks[i] != Mark.FAILED ? 0 : motion ? fraction(now - failed[i], 400) : 1;
            if (fall == 1 || marks[i] == Mark.SKIPPED && state != ON) continue;
            float fly = winner ? progress * progress * (3 - 2 * progress) : 0;
            float alpha = (winner ? 1 - fly * fly : search) * (1 - fall);
            // One speed for all keeps the ways evenly apart, each on its own orbit.
            double angle = (time / 10 + i / (2.0 * WAYS.length) + .04) * 2 * Math.PI;
            c.save();
            c.translate(0, fall * fall * 45);
            c.rotate(TILT + TURN * i + pulse * 4);
            float a = (142 + pulse * 3) * (1 - fly), b = (115 - pulse * 2) * (1 - fly);
            if (fall == 0 && !winner) {
                for (int n = 0; n < 14; n++) {
                    brush(null, ui.emerald(), alpha * (14 - n) / 16, 2.4f - n * .13f);
                    c.drawArc(-a, -b, a, b, (float) Math.toDegrees(angle) - (n + 1) * 2, 2, false, paint);
                }
            }
            c.translate(a * (float) Math.cos(angle), b * (float) Math.sin(angle));
            disk(c, 25, spark, alpha * (1 - fall));
            brush(null, fall == 0 ? Color.WHITE : 0xFF8B9BB4, alpha, 0);
            c.drawCircle(0, 0, 5.1f, paint);
            c.restore();
        }
    }
}
