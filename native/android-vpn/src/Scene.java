// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import android.view.View;

/** Full bleed art with feathered edges. Scene horizons stay behind the button in both orientations. */
final class Scene extends View {
    private final Ui ui;
    private final Drawable picture;
    private final String name;
    private final Paint wash = new Paint();
    private LinearGradient vertical, sides;

    Scene(Ui ui, String name) {
        super(ui.activity);
        this.ui = ui;
        this.name = name;
        picture = ui.activity.getDrawable(getResources().getIdentifier(name,"drawable",ui.activity.getPackageName()));
        setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
    }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        if (w == 0 || h == 0) return;
        boolean sky = name.equals("night") || name.equals("aurora");
        float ratio = picture.getIntrinsicWidth() / (float) picture.getIntrinsicHeight();
        int width = sky ? Math.max(w, ui.dp(name.equals("night") ? 434 : 545)) :
            Math.max(Math.round(h * ratio), Math.min(w, Math.round(h * ratio * (name.equals("gift") ? 1.56f : 1.15f))));
        int height = Math.round(width / ratio);
        int y = sky ? 0 : (h - height) / 2;
        picture.setBounds((w-width)/2, y, (w+width)/2, y+height);
        int bg = ui.background(), clear = bg & 0xFFFFFF;
        if (sky) {
            int veil = ui.dark ? 0xA8080C12 : 0xD9F3FAF6;
            vertical = new LinearGradient(0,0,0,Math.min(h,height),
                new int[]{bg,veil,clear,clear,bg},ui.dark ? new float[]{0,.16f,.29f,.46f,.78f} : new float[]{0,.26f,.39f,.49f,.78f},Shader.TileMode.CLAMP);
            sides = null;
        } else {
            vertical = new LinearGradient(0,0,0,h,new int[]{bg,clear,clear,bg},
                new float[]{0,.135f,.865f,1},Shader.TileMode.CLAMP);
            sides = new LinearGradient(Math.max(0,(w-width)/2f),0,Math.min(w,(w+width)/2f),0,new int[]{bg,clear,clear,bg},
                new float[]{0,.095f,.905f,1},Shader.TileMode.CLAMP);
        }
    }

    @Override protected void onDraw(Canvas canvas) {
        canvas.clipRect(0,0,getWidth(),getHeight());
        picture.draw(canvas);
        wash.setShader(vertical);
        canvas.drawRect(0,0,getWidth(),getHeight(),wash);
        if (sides != null) {
            wash.setShader(sides);
            canvas.drawRect(0,0,getWidth(),getHeight(),wash);
        }
    }
}
