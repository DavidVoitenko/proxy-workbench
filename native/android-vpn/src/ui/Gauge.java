// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ValueAnimator;
import android.graphics.BlurMaskFilter;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.graphics.Typeface;
import android.view.Gravity;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.check.SpeedTest;

/** A round scale of light around the speed of this moment. It is made of the glass of the big button. */
public final class Gauge extends FrameLayout {
    private static final float FROM = 135, WHOLE = 270;
    private final Ui ui;
    private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG), shine = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF box = new RectF();
    private final TextView number, unit, stage;
    private final int side;
    private final LinearLayout words;
    private Shader face, arc, halo;
    private ValueAnimator move, countAnim;
    private float shown, wanted, shownNumber;
    private boolean hasNumber;

    public Gauge(Ui ui, int side) {
        super(ui.activity);
        this.ui = ui;
        this.side = ui.dp(side);
        setWillNotDraw(false);
        setClipChildren(false);
        words = ui.column(null);
        words.setGravity(Gravity.CENTER_HORIZONTAL);
        number = ui.type(words, "", ui.large() ? 34 : side < 200 ? 42 : 50, 750);
        number.setFontFeatureSettings("tnum");
        unit = ui.type(words, "", 17, 500);
        stage = ui.type(words, "", 15, 500);
        for (TextView view : new TextView[]{number, unit, stage}) view.setGravity(Gravity.CENTER);
        number.setMaxLines(1);
        unit.setTextColor(ui.ink());
        unit.setPadding(0, ui.dp(3), 0, 0);
        stage.setTextColor(ui.accent());
        stage.setPadding(0, ui.dp(7), 0, 0);
        addView(words, new LayoutParams(Math.round(this.side * .62f), -2, Gravity.CENTER));
        // The cards below say the same in words, once and not five times a second.
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        shine.setMaskFilter(new BlurMaskFilter(ui.dp(9), BlurMaskFilter.Blur.NORMAL));
    }

    @Override protected void onMeasure(int width, int height) {
        super.onMeasure(width, MeasureSpec.makeMeasureSpec(side, MeasureSpec.EXACTLY));
        words.measure(MeasureSpec.makeMeasureSpec(Math.round(side * .62f), MeasureSpec.EXACTLY), MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED));
        float fits = Math.min(1, side * .62f / Math.max(1, words.getMeasuredHeight())); // some scripts have taller lines
        words.setScaleX(fits);
        words.setScaleY(fits);
    }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        float r = side / 2f;
        face = new RadialGradient(0, -r * .25f, r * 1.05f, ui.dark ? new int[]{0xFF17302F, 0xFF0B191C, 0xFF081215} : new int[]{0xFFFFFFFF, 0xFFEFFCF6, 0xFFD5F4E7},
            null, Shader.TileMode.CLAMP);
        // The picture is turned so that the scale begins at its first colour.
        arc = new SweepGradient(0, 0, ui.dark ? new int[]{0xFF0FA874, 0xFF36F1B0, 0xFFB4FFE4, 0xFF0FA874} : new int[]{0xFF0FB57B, 0xFF07A26B, 0xFF047552, 0xFF0FB57B},
            new float[]{0, .5f, .75f, 1});
        halo = new RadialGradient(0, 0, r, new int[]{0x0000FFA2, ui.dark ? 0x3300FFA2 : 0x2200C87B, 0x0000FFA2}, new float[]{.55f, .8f, 1}, Shader.TileMode.CLAMP);
    }

    /** `part` of the scale, and the words inside. Without a number there is a line, never a zero that nobody has measured. */
    public void show(float part, String digits, String below, String now) {
        updateDigits(digits);
        Ui.put(unit, below);
        Ui.put(stage, now);
        stage.setVisibility(now.isEmpty() ? GONE : VISIBLE);
        if (part == wanted) return;
        wanted = part;
        if (move != null) move.cancel();
        if (!Ui.motion() || !isLaidOut()) {
            shown = part;
            invalidate();
            return;
        }
        move = ValueAnimator.ofFloat(shown, part);
        move.setDuration(300);
        move.setInterpolator(Ui.EASE);
        move.addUpdateListener(a -> {
            shown = (Float) a.getAnimatedValue();
            invalidate();
        });
        move.start();
    }

    private void updateDigits(String digits) {
        if (digits.isEmpty()) {
            if (countAnim != null) countAnim.cancel();
            hasNumber = false;
            Ui.put(number, "\u2014");
            return;
        }
        Float parsed = parseNumber(digits);
        if (parsed == null || !Ui.motion() || !isLaidOut()) {
            if (countAnim != null) countAnim.cancel();
            hasNumber = parsed != null;
            if (parsed != null) shownNumber = parsed;
            Ui.put(number, digits);
            return;
        }
        if (hasNumber && Math.abs(parsed - shownNumber) < .05f) {
            Ui.put(number, digits);
            return;
        }
        float from = hasNumber ? shownNumber : 0f;
        hasNumber = true;
        if (countAnim != null) countAnim.cancel();
        countAnim = ValueAnimator.ofFloat(from, parsed);
        countAnim.setDuration(240);
        countAnim.setInterpolator(Ui.EASE);
        boolean decimal = digits.indexOf('.') >= 0 || digits.indexOf(',') >= 0;
        countAnim.addUpdateListener(a -> {
            shownNumber = (Float) a.getAnimatedValue();
            Ui.put(number, SpeedTest.digits(decimal ? shownNumber : Math.round(shownNumber)));
        });
        countAnim.start();
    }

    private static Float parseNumber(String text) {
        try {
            return Float.parseFloat(org.proxyworkbench.vpn.state.Lang.latin(text).replace(',', '.').trim());
        } catch (NumberFormatException ignored) {
            return null;
        }
    }

    @Override protected void onDetachedFromWindow() {
        if (move != null) {
            move.cancel();
            move = null;
        }
        if (countAnim != null) {
            countAnim.cancel();
            countAnim = null;
        }
        super.onDetachedFromWindow();
    }

    @Override protected void onDraw(Canvas canvas) {
        float r = side / 2f, ring = r * .8f, wide = r * .1f;
        canvas.save();
        canvas.translate(getWidth() / 2f, getHeight() / 2f);
        brush.setStyle(Paint.Style.FILL);
        brush.setShader(halo);
        canvas.drawCircle(0, 0, r, brush);
        brush.setShader(face);
        canvas.drawCircle(0, 0, ring - wide * 1.3f, brush);
        brush.setShader(null);
        brush.setStyle(Paint.Style.STROKE);
        brush.setStrokeWidth(Math.max(1, ui.dp(1)));
        brush.setColor(ui.dark ? 0x4DBFEFE3 : 0x66199A6E);
        canvas.drawCircle(0, 0, ring - wide * 1.3f, brush);
        box.set(-ring, -ring, ring, ring);
        brush.setStrokeCap(Paint.Cap.ROUND);
        brush.setStrokeWidth(wide);
        brush.setColor(ui.dark ? 0xFF14272A : 0xFFCFE9DF);
        canvas.drawArc(box, FROM, WHOLE, false, brush);
        // The marks stand where the words below change: sites, HD, 4K.
        brush.setStrokeWidth(Math.max(1, ui.dp(2)));
        brush.setColor(ui.dark ? 0x99BFEFE3 : 0x99047552);
        for (SpeedTest.Level level : SpeedTest.Level.values()) {
            if (level.from == 0) continue;
            double angle = Math.toRadians(FROM + WHOLE * SpeedTest.part(level.from));
            float x = (float) Math.cos(angle), y = (float) Math.sin(angle);
            canvas.drawLine(x * (ring + wide * .95f), y * (ring + wide * .95f), x * (ring + wide * 1.45f), y * (ring + wide * 1.45f), brush);
        }
        if (shown > .004f) {
            canvas.rotate(FROM);
            shine.setStyle(Paint.Style.STROKE);
            shine.setStrokeCap(Paint.Cap.ROUND);
            shine.setStrokeWidth(wide);
            shine.setColor(ui.dark ? 0x8036F1B0 : 0x5910B981);
            canvas.drawArc(box, 0, WHOLE * shown, false, shine);
            brush.setStrokeWidth(wide);
            brush.setColor(0xFFFFFFFF);
            brush.setShader(arc);
            // The round end of a line would take the colour of the other end of the picture.
            canvas.drawArc(box, 3, Math.max(.1f, WHOLE * shown - 3), false, brush);
            brush.setShader(null);
            double tip = Math.toRadians(WHOLE * shown);
            brush.setStyle(Paint.Style.FILL);
            canvas.drawCircle((float) Math.cos(tip) * ring, (float) Math.sin(tip) * ring, wide * .34f, brush);
        }
        canvas.restore();
    }
}
