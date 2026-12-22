// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.graphics.Canvas;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Outline;
import android.graphics.Paint;
import android.graphics.PixelFormat;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.view.View;

/** A rounded pane. The two reflections cling to the top edge even on a multi-line row. */
final class Glass extends Drawable {
    static final int CARD = 0, BUTTON = 1, SELECTED = 2, TILE = 3, GOLD = 4;
    private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF box = new RectF();
    private final int radius, kind;
    private final boolean dark;
    private final float line;
    private Shader base, reflection, edge, sheen;
    private int alpha = 255;

    Glass(Ui ui, int kind, int radius) {
        this.radius = ui.dp(radius);
        this.kind = kind;
        dark = ui.dark;
        line = Math.max(1, ui.dp(10) * .072f);
    }

    static void apply(Ui ui, View view, int kind, int radius) {
        view.setBackground(new Glass(ui, kind, radius));
        boolean bright = kind == BUTTON || kind == SELECTED;
        view.setElevation(ui.dp(bright ? 9 : 4));
        int shadow = bright ? 0xFF00D886 : ui.dark ? 0xFF000000 : 0xAA179270;
        view.setOutlineSpotShadowColor(shadow);
        view.setOutlineAmbientShadowColor(shadow);
    }

    @Override protected void onBoundsChange(Rect b) {
        box.set(b);
        box.inset(line / 2, line / 2);
        if (b.isEmpty()) return;
        boolean button = kind == BUTTON, green = kind == SELECTED;
        int top = dark ? 0xFA14221F : 0xFDFFFFFF, bottom = dark ? 0xFC0C1518 : 0xFAE7F8F1;
        if (button) { top = 0xFF4BF0AE; bottom = 0xFF12C97E; }
        if (green) { top = dark ? 0xFF009863 : 0xFFA1F8D4; bottom = dark ? 0xFF005739 : 0xFF69EBB4; }
        if (kind == TILE) { top = dark ? 0xFF14463D : 0xFFA9F9D7; bottom = dark ? 0xFF05211F : 0xFFDEFFF0; }
        if (kind == GOLD) { top = dark ? 0xFF61472A : 0xFFFFE6A7; bottom = dark ? 0xFF261F17 : 0xFFFFF2D5; }
        Shader.TileMode clamp = Shader.TileMode.CLAMP;
        base = new LinearGradient(0,b.top,0,b.bottom,top,bottom,clamp);
        reflection = new RadialGradient(b.left + b.width() * .19f, b.top - b.height() * .15f, b.width() * .78f,
            new int[]{dark ? 0x393CE5C6 : 0x55FFFFFF, dark ? 0x0D60CABE : 0x1AFDFFFF, 0}, null, clamp);
        sheen = new LinearGradient(0,b.top,0,b.bottom,new int[]{
            button ? 0x70FFFFFF : dark ? 0x32C7F9F4 : 0xC5FFFFFF,
            0x00C9F9F3,0x00C9F9F3,button ? 0x5900FFD1 : dark ? 0x1626F8CE : 0x214AF3CA},
            new float[]{0,.18f,.74f,1},clamp);
        edge = new LinearGradient(0,b.top,0,b.bottom, new int[]{
            button || green ? 0xE3E3FFF6 : dark ? 0xB6CAF7F6 : 0x91A1E8CF,
            dark ? 0x35AAE2DC : 0x4449C997, dark ? 0x17FFFFFF : 0x4549C997,
            button || green ? 0xB215FFC1 : dark ? 0x696EBAB3 : 0x994BDFAF},
            new float[]{0,.14f,.63f,1},clamp);
    }

    @Override public void draw(Canvas canvas) {
        if (box.isEmpty()) return;
        brush.setStyle(Paint.Style.FILL);
        brush.setAlpha(alpha);
        if (kind==BUTTON || kind==SELECTED)
            brush.setShadowLayer(line*14,0,line*5,dark ? 0x5900E699 : 0x6100C87B);
        brush.setShader(base);
        canvas.drawRoundRect(box, radius, radius, brush);
        brush.clearShadowLayer();
        brush.setShader(reflection);
        canvas.drawRoundRect(box, radius, radius, brush);
        brush.setShader(sheen);
        canvas.drawRoundRect(box, radius, radius, brush);
        brush.setStyle(Paint.Style.STROKE);
        brush.setStrokeWidth(line);
        brush.setShader(edge);
        canvas.drawRoundRect(box, radius, radius, brush);
    }

    @Override public void getOutline(Outline outline) { outline.setRoundRect(getBounds(), radius); }
    @Override public void setAlpha(int value) { alpha = value; invalidateSelf(); }
    @Override public void setColorFilter(ColorFilter filter) { brush.setColorFilter(filter); invalidateSelf(); }
    @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
}
