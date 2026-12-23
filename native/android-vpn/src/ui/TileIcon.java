// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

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
    private final Paint paint = new Paint();
    private final int top, bottom;

    TileIcon(Ui ui,String icon,int size,boolean gold) {
        mask = ui.line(icon);
        mask.setBounds(0,0,ui.dp(size),ui.dp(size));
        top = gold ? (ui.dark ? 0xFFFFF4B2 : 0xFFB75000) : (ui.dark ? 0xFFAAFFEC : 0xFF058C62);
        bottom = gold ? (ui.dark ? 0xFFFFAA32 : 0xFF6A3000) : (ui.dark ? 0xFF00ED91 : 0xFF00593F);
        paint.setXfermode(new PorterDuffXfermode(PorterDuff.Mode.SRC_IN));
    }

    @Override protected void onBoundsChange(Rect bounds) {
        mask.setBounds(bounds);
        if (!bounds.isEmpty()) paint.setShader(new LinearGradient(0,bounds.top,0,bounds.bottom,top,bottom,Shader.TileMode.CLAMP));
    }

    @Override public int getIntrinsicWidth() { return mask.getBounds().width(); }
    @Override public int getIntrinsicHeight() { return mask.getBounds().height(); }
    @Override public void draw(Canvas canvas) {
        Rect r = getBounds();
        int layer = canvas.saveLayer(r.left,r.top,r.right,r.bottom,null);
        mask.draw(canvas);
        canvas.drawRect(r,paint);
        canvas.restoreToCount(layer);
    }
    @Override public void setAlpha(int alpha) { paint.setAlpha(alpha); invalidateSelf(); }
    @Override public void setColorFilter(ColorFilter filter) { paint.setColorFilter(filter); invalidateSelf(); }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
