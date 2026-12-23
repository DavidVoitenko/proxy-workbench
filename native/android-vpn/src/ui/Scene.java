// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.view.View;

/** The sky behind the big button. Its horizon stays behind the button in both orientations. */
public final class Scene extends View {
    private final Ui ui;
    private final Drawable picture;
    private final String name;
    private final Paint wash = new Paint();
    private LinearGradient vertical, sides;

    public Scene(Ui ui, String name) {
        super(ui.activity);
        this.ui = ui;
        this.name = name;
        picture = ui.activity.getDrawable(getResources().getIdentifier(name,"drawable",ui.activity.getPackageName()));
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        if (w == 0 || h == 0) return;
        float ratio = picture.getIntrinsicWidth() / (float) picture.getIntrinsicHeight();
        int width = Math.max(w, ui.dp(name.equals("night") ? 434 : 545)), height = Math.round(width / ratio);
        picture.setBounds((w-width)/2, 1, (w+width)/2, height + 1); // its first line never shines through the wash
        int bg = ui.background(), clear = bg & 0xFFFFFF;
        int veil = ui.dark ? 0xA8080C12 : clear | 0x4D000000; // the morning sky is light enough for dark words
        vertical = new LinearGradient(0,0,0,Math.min(h,height),
            new int[]{ui.dark ? bg : clear | 0xB3000000,veil,clear,clear,bg},ui.dark ? new float[]{0,.16f,.29f,.46f,.78f} : new float[]{0,.14f,.28f,.47f,.76f},Shader.TileMode.CLAMP);
        // On a television the page has margins, and the sky must not end there with a line.
        float soft = Math.min(.2f,ui.dp(72)/(float) w);
        sides = getRootView().getWidth() - w < ui.dp(48) ? null
            : new LinearGradient(0,0,w,0,new int[]{bg,clear,clear,bg},new float[]{0,soft,1-soft,1},Shader.TileMode.CLAMP);
    }

    @Override protected void onDraw(Canvas canvas) {
        canvas.clipRect(0,0,getWidth(),getHeight());
        picture.draw(canvas);
        wash.setShader(vertical);
        canvas.drawRect(-2,-2,getWidth()+2,getHeight()+2,wash);
        if (sides == null) return;
        wash.setShader(sides);
        canvas.drawRect(-2,-2,getWidth()+2,getHeight()+2,wash);
    }
}
