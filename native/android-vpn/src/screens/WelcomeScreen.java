// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Glass;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Never store permission choices as part of onboarding. */
public final class WelcomeScreen extends Screen {
    @Override public String title() { return Face.word("welcome"); }
    @Override public String saved() { return null; }
    @Override public void turned() { redraw(); }

    @Override public boolean back() {
        app.finish();
        return true;
    }

    @Override public void build() {
        boolean small = ui.compact() || app.getResources().getConfiguration().screenHeightDp < 730;
        int width = app.getResources().getConfiguration().screenWidthDp;
        boolean wide = width >= 600 && !ui.large();
        int edge = ui.dp(wide ? 14 : Math.max(small ? 19 : 25,(width-480)/2));
        LinearLayout.LayoutParams art = new LinearLayout.LayoutParams(-1,ui.dp(small ? 255 : 318));
        if (wide) {
            page.setOrientation(LinearLayout.HORIZONTAL);
            page.setBaselineAligned(false);
            art = new LinearLayout.LayoutParams(ui.dp(width*43/100),ui.dp(322));
        }
        ImageView picture = Parts.picture(ui,"welcome");
        page.addView(picture,art);
        if (!wide) Parts.fit(page,picture,ui.dp(96)); // the button must be in sight, whatever the language and the font
        LinearLayout col = ui.column(page);
        col.setPadding(edge,0,edge,ui.dp(22));
        col.setLayoutParams(new LinearLayout.LayoutParams(wide ? 0 : -1,-2,1));
        TextView title = Face.title(ui,col,title());
        title.setGravity(Gravity.START);
        title.setTypeface(android.graphics.Typeface.create(android.graphics.Typeface.DEFAULT,850,false));
        TextView subtitle = ui.type(col,Face.word("free"),small ? 18 : 20,400);
        subtitle.setTextColor(ui.ink());
        subtitle.setPadding(0,ui.dp(10),0,0);
        ui.space(col,small ? 6 : 12,.5f);
        line(col,"finger","tap");
        line(col,"flash","auto");
        line(col,"swap","switch");
        ui.space(col,small ? 11 : 17,1);
        Button start = ui.button(col,Face.word("start"),Ui.PRIMARY,() -> {
            app.getSharedPreferences("screen",MainActivity.MODE_PRIVATE).edit().putBoolean("welcome",true).apply();
            app.home("",Ui.IDLE);
        });
        start.setTextSize(27);
        start.setMinHeight(ui.dp(small ? 64 : 72));
        Glass.apply(ui,start,Glass.BUTTON,38);
    }

    private void line(LinearLayout col,String icon,String key) {
        LinearLayout row = ui.horizontal(col,ui.compact() || app.getResources().getConfiguration().screenHeightDp < 730 ? 8 : 11);
        ui.tile(row,icon,ui.compact() ? 42 : 49,false);
        ui.type(Face.words(ui,row),Face.word(key),19,550);
    }
}
