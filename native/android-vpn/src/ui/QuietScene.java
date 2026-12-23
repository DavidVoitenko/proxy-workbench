// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.view.View;
import org.proxyworkbench.vpn.state.Polish;

/** Quiet static decorative scene for empty lower halves of short pages. Silent for TalkBack, zero cost at rest. */
public final class QuietScene extends View {
    private final Ui ui;
    private final Drawable sky;
    private final Drawable art;
    private final Paint wash = new Paint();
    private LinearGradient topFade;
    private LinearGradient sideFade;
    private boolean suppressed;
    private boolean ready;
    private int skyAlpha;
    private int artAlpha;

    public QuietScene(Ui ui, String artName) {
        super(ui.activity);
        this.ui = ui;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        setFocusable(false);
        setClickable(false);
        skyAlpha = ui.dark ? 62 : 52;
        artAlpha = ui.dark ? 68 : 56;
        String skyName = ui.dark ? "night" : "aurora";
        int skyId = getResources().getIdentifier(skyName, "drawable", ui.activity.getPackageName());
        sky = skyId != 0 ? ui.activity.getDrawable(skyId).mutate() : null;
        int artId = getResources().getIdentifier("art_" + artName, "drawable", ui.activity.getPackageName());
        art = artId != 0 ? ui.activity.getDrawable(artId).mutate() : null;
    }

    public void setSuppressed(boolean value) {
        if (suppressed == value) return;
        suppressed = value;
        if (suppressed) ready = false;
        else updateBounds(getWidth(), getHeight());
        invalidate();
    }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        super.onSizeChanged(w, h, oldW, oldH);
        updateBounds(w, h);
    }

    private void updateBounds(int w, int h) {
        if (w <= 0 || h <= 0 || suppressed) {
            ready = false;
            return;
        }
        Configuration cfg = ui.activity.getResources().getConfiguration();
        float density = Math.max(0.5f, ui.activity.getResources().getDisplayMetrics().density);
        int availDp = Math.round(h / density);
        if (!Polish.showQuietScene(availDp, cfg.screenHeightDp, cfg.fontScale, Remote.tv(ui.activity), suppressed)) {
            ready = false;
            return;
        }
        if (sky != null) {
            int sw = sky.getIntrinsicWidth(), sh = sky.getIntrinsicHeight();
            float ratio = sh > 0 ? sw / (float) sh : 1.0f;
            int drawW = Math.max(w, ui.dp(420));
            int drawH = Math.round(drawW / ratio);
            int top = Math.max(ui.dp(16), h - Math.min(h, ui.dp(220)));
            sky.setBounds((w - drawW) / 2, top, (w + drawW) / 2, top + drawH);
        }
        if (art != null) {
            int maxSide = Math.min(ui.dp(136), Math.round(h * 0.54f));
            int aw = art.getIntrinsicWidth(), ah = art.getIntrinsicHeight();
            int drawW = maxSide, drawH = maxSide;
            if (aw > 0 && ah > 0) {
                if (aw >= ah) drawH = Math.round(maxSide * (ah / (float) aw));
                else drawW = Math.round(maxSide * (aw / (float) ah));
            }
            int bottom = h - ui.dp(12);
            int top = Math.max(ui.dp(32), bottom - drawH);
            int left = (w - drawW) / 2;
            art.setBounds(left, top, left + drawW, top + drawH);
        }
        int bg = ui.background();
        int clear = bg & 0x00FFFFFF;
        int veil = (ui.dark ? 0x66000000 : 0x73000000) | clear;
        topFade = new LinearGradient(0, 0, 0, h,
            new int[]{bg, clear, clear, veil},
            new float[]{0f, 0.34f, 0.78f, 1f}, Shader.TileMode.CLAMP);
        float edge = Math.min(0.22f, ui.dp(48) / (float) w);
        sideFade = new LinearGradient(0, 0, w, 0,
            new int[]{bg, clear, clear, bg},
            new float[]{0f, edge, 1f - edge, 1f}, Shader.TileMode.CLAMP);
        ready = (sky != null || art != null);
    }

    @Override protected void onDraw(Canvas canvas) {
        if (!ready || suppressed || getHeight() <= 0 || getWidth() <= 0) return;
        int w = getWidth(), h = getHeight();
        canvas.save();
        canvas.clipRect(0, 0, w, h);
        if (sky != null) {
            sky.setAlpha(skyAlpha);
            sky.draw(canvas);
        }
        if (art != null) {
            art.setAlpha(artAlpha);
            art.draw(canvas);
        }
        if (topFade != null) {
            wash.setShader(topFade);
            canvas.drawRect(0, 0, w, h, wash);
        }
        if (sideFade != null) {
            wash.setShader(sideFade);
            canvas.drawRect(0, 0, w, h, wash);
        }
        canvas.restore();
    }
}
