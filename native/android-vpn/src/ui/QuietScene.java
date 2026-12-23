// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.view.View;
import org.proxyworkbench.vpn.state.Polish;

/** Quiet static decorative scene for empty lower halves of short pages. Silent for TalkBack, zero cost at rest. */
public final class QuietScene extends View {
    private final Ui ui;
    private final Drawable art;
    private final Paint wash = new Paint(Paint.ANTI_ALIAS_FLAG);
    private RadialGradient halo;
    private float haloX, haloY, haloR;
    private boolean suppressed;
    private boolean ready;
    private int artAlpha;

    public QuietScene(Ui ui, String artName) {
        super(ui.activity);
        this.ui = ui;
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        setFocusable(false);
        setClickable(false);
        artAlpha = ui.dark ? 78 : 64;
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
            haloX = w * 0.5f;
            haloY = top + drawH * 0.5f;
            haloR = Math.max(1f, Math.min(w * 0.45f, drawH * 0.9f));
            int center = ui.dark ? 0x1E2FD3AE : 0x1A059669;
            halo = new RadialGradient(haloX, haloY, haloR,
                new int[]{center, 0x00000000}, null, Shader.TileMode.CLAMP);
        } else {
            halo = null;
        }
        ready = art != null;
    }

    @Override protected void onDraw(Canvas canvas) {
        if (!ready || suppressed || getHeight() <= 0 || getWidth() <= 0) return;
        if (halo != null) {
            wash.setShader(halo);
            canvas.drawCircle(haloX, haloY, haloR, wash);
        }
        if (art != null) {
            art.setAlpha(artAlpha);
            art.draw(canvas);
        }
    }
}
