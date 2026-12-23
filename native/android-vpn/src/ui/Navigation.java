// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Shader;
import android.view.Gravity;
import android.view.View;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.screens.CountriesScreen;
import org.proxyworkbench.vpn.screens.HomeScreen;
import org.proxyworkbench.vpn.screens.MoreScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Lang;

/** The three permanent destinations. The light moves between tab centres, including in RTL. */
public final class Navigation extends LinearLayout {
    private final Ui ui;
    private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final int index;
    private android.animation.ValueAnimator slide;
    private float light;

    public static int tab(Screen screen) {
        return screen instanceof HomeScreen ? 0 : screen instanceof CountriesScreen ? 1 : screen instanceof MoreScreen ? 2 : -1;
    }

    public Navigation(MainActivity app, Ui ui, Screen screen, int previous) {
        super(app);
        this.ui = ui;
        index = tab(screen);
        setGravity(Gravity.CENTER_VERTICAL);
        setClipToOutline(true);
        setBaselineAligned(false);
        setPadding(ui.dp(4),ui.dp(ui.low() ? 4 : 5),ui.dp(4),ui.dp(ui.low() ? 4 : 5));
        Glass.apply(ui,this,Glass.CARD,26);
        String[] icons = {index == 0 ? "activehouse" : "house","globe","dots"};
        String[] names = {Face.word("home"), Face.word("countries"), Lang.t("more")};
        boolean shortBar = app.getResources().getConfiguration().screenHeightDp < 480 || ui.large();
        for (int i = 0; i < 3; i++) {
            boolean selected = index == i;
            int color = selected ? ui.accent() : ui.ink();
            LinearLayout item = ui.column(null);
            item.setGravity(Gravity.CENTER);
            int side = ui.dp(27);
            item.addView(ui.image(icons[i],27,color),new LayoutParams(side,side));
            if (!shortBar) {
                TextView label = ui.type(item,names[i],14,selected ? 700 : 500);
                float scale = app.getResources().getConfiguration().fontScale;
                label.setTextSize(14f / Math.max(1f, scale / 1.15f));
                label.setMaxLines(1);
                label.setEllipsize(android.text.TextUtils.TruncateAt.END);
                label.setPadding(0,ui.dp(4),0,0);
                label.setTextColor(color);
                label.setGravity(Gravity.CENTER);
            }
            item.setContentDescription(names[i]);
            item.setTooltipText(names[i]);
            item.setSelected(selected);
            int dest = i;
            ui.touch(item, () -> app.tab(dest));
            item.setMinimumHeight(ui.dp(shortBar ? 48 : ui.low() ? 52 : 56));
            item.setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_YES);
            item.setId(View.generateViewId());
            addView(item,Ui.share());
        }
        // The arrows go along the bar and stop at its ends.
        for (int i = 0; i < 3; i++) {
            View before = getChildAt(Math.max(0,i-1)), after = getChildAt(Math.min(2,i+1));
            getChildAt(i).setNextFocusLeftId((ui.rtl() ? after : before).getId());
            getChildAt(i).setNextFocusRightId((ui.rtl() ? before : after).getId());
        }
        light = index;
        if (previous >= 0 && previous != index && Ui.motion()) {
            slide = android.animation.ValueAnimator.ofFloat(previous,index);
            slide.setInterpolator(Ui.EASE);
            slide.setDuration(220);
            slide.addUpdateListener(a -> { light = (Float)a.getAnimatedValue(); invalidate(); });
            slide.start();
        }
    }

    @Override protected void onDetachedFromWindow() {
        if (slide != null) {
            slide.cancel();
            slide = null;
        }
        super.onDetachedFromWindow();
    }

    /** From the page the arrows lead here only downwards, and to the tab that is open. */
    @Override public void addFocusables(java.util.ArrayList<View> views, int direction, int mode) {
        if (hasFocus()) super.addFocusables(views,direction,mode);
        else if (direction != FOCUS_LEFT && direction != FOCUS_RIGHT) getChildAt(Math.max(0,index)).addFocusables(views,direction,mode);
    }

    @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
        paint.setShader(new RadialGradient(0,0,ui.dp(70),ui.dark ? 0x5900EBA2 : 0x5212E797,
            0x0000EBA2,Shader.TileMode.CLAMP));
    }

    @Override protected void onDraw(Canvas canvas) {
        float x = getPaddingLeft() + (getWidth()-2*getPaddingLeft()) * ((ui.rtl() ? 2-light : light)+.5f) / 3;
        canvas.save();
        clip.rewind();
        clip.addRoundRect(0,0,getWidth(),getHeight(),ui.dp(26),ui.dp(26),android.graphics.Path.Direction.CW);
        canvas.clipPath(clip);
        canvas.translate(x,0);
        canvas.drawCircle(0,0,ui.dp(70),paint);
        canvas.restore();
        float half = ui.dp(22);
        canvas.drawRoundRect(x-half,0,x+half,ui.dp(2),ui.dp(1),ui.dp(1),beam);
    }

    private final android.graphics.Path clip = new android.graphics.Path();
    private final Paint beam = new Paint(Paint.ANTI_ALIAS_FLAG);
    { beam.setColor(0xCC27ECB1); }
}
