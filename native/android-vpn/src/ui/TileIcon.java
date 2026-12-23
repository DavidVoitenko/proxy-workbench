// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.PorterDuff;
import android.graphics.PorterDuffXfermode;
import android.graphics.Rect;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;

/** A warm or cool highlight on the upper strokes of a line_ icon, with the same silhouette in both themes. */
final class TileIcon extends Drawable {
    private final Drawable mask;
    private final Paint tint = new Paint();
    private final Paint drawPaint = new Paint(Paint.FILTER_BITMAP_FLAG);
    private final int top, bottom;
    private Bitmap cache;
    private int cacheW, cacheH;

    TileIcon(Ui ui, String icon, int size, boolean gold) {
        mask = ui.line(icon);
        mask.setBounds(0, 0, ui.dp(size), ui.dp(size));
        top = gold ? (ui.dark ? 0xFFFFF4B2 : 0xFFB75000) : (ui.dark ? 0xFFAAFFEC : 0xFF058C62);
        bottom = gold ? (ui.dark ? 0xFFFFAA32 : 0xFF6A3000) : (ui.dark ? 0xFF00ED91 : 0xFF00593F);
        tint.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.SRC_IN));
    }

    @Override protected void onBoundsChange(Rect bounds) {
        mask.setBounds(bounds);
        if (bounds.isEmpty()) {
            cache = null;
            cacheW = cacheH = 0;
            return;
        }
        int w = bounds.width(), h = bounds.height();
        if (cache == null || cacheW != w || cacheH != h) render(w, h);
    }

    private void render(int w, int h) {
        cacheW = w;
        cacheH = h;
        Bitmap image = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        Canvas off = new Canvas(image);
        Rect prev = new Rect(mask.getBounds());
        mask.setBounds(0, 0, w, h);
        mask.draw(off);
        mask.setBounds(prev);
        tint.setShader(new LinearGradient(0, 0, 0, h, top, bottom, Shader.TileMode.CLAMP));
        off.drawRect(0, 0, w, h, tint);
        cache = image;
    }

    @Override public int getIntrinsicWidth() { return mask.getBounds().width(); }
    @Override public int getIntrinsicHeight() { return mask.getBounds().height(); }

    @Override public void draw(Canvas canvas) {
        Rect r = getBounds();
        if (r.isEmpty()) return;
        if (cache == null || cacheW != r.width() || cacheH != r.height()) render(r.width(), r.height());
        canvas.drawBitmap(cache, r.left, r.top, drawPaint);
    }

    @Override public void setAlpha(int alpha) { drawPaint.setAlpha(alpha); invalidateSelf(); }
    @Override public void setColorFilter(ColorFilter filter) { drawPaint.setColorFilter(filter); invalidateSelf(); }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
