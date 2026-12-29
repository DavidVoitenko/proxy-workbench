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
        boolean small = ui.compact() || ui.low() || app.getResources().getConfiguration().screenHeightDp < 730;
        int width = app.getResources().getConfiguration().screenWidthDp;
        boolean wide = width >= 600 && !ui.large();
        LinearLayout.LayoutParams art = new LinearLayout.LayoutParams(-1,ui.dp(small ? 148 : 204));
        if (wide) {
            page.setOrientation(LinearLayout.HORIZONTAL);
            page.setBaselineAligned(false);
            art = new LinearLayout.LayoutParams(ui.dp(width*43/100),ui.dp(248));
            art.topMargin = ui.top();
        } else {
            page.setPadding(0,ui.top(),0,0);
            ui.brand(page);
        }
        ImageView picture = Parts.picture(ui,"welcome");
        page.addView(picture,art);
        if (!wide) Parts.fit(page,picture,ui.dp(80)); // the button must be in sight, whatever the language and the font
        LinearLayout col = ui.column(page);
        // Beside the picture the margin is counted from what is left, or a wide screen would squeeze the words into a narrow strip.
        int edge = wide ? ui.edge(ui.room() - art.width) : ui.edge();
        col.setPadding(edge,wide ? ui.top() : 0,edge,ui.dp(24));
        col.setLayoutParams(new LinearLayout.LayoutParams(wide ? 0 : -1,-2,1));
        if (wide) ui.brand(col);
        TextView title = Face.title(ui,col,title());
        title.setGravity(Gravity.CENTER_HORIZONTAL);
        title.setTypeface(Ui.weight(850));
        TextView subtitle = ui.type(col,Face.word("free"),small ? 16 : 17,400);
        subtitle.setGravity(Gravity.CENTER_HORIZONTAL);
        subtitle.setTextColor(ui.ink());
        subtitle.setPadding(0,ui.dp(8),0,0);
        ui.space(col,small ? 8 : 12,.5f);
        ui.enter(line(col,"finger","tap"), 30, false);
        ui.enter(line(col,"flash","auto"), 60, false);
        ui.enter(line(col,"swap","switch"), 90, false);
        ui.space(col,small ? 12 : 16,1);
        Button start = ui.button(col,Face.word("start"),Ui.PRIMARY,() -> {
            app.getSharedPreferences("screen",MainActivity.MODE_PRIVATE).edit().putBoolean("welcome",true).apply();
            app.home("",Ui.IDLE);
        });
        start.setTextSize(18);
        start.setMinHeight(ui.dp(small ? 54 : 56));
        Glass.apply(ui,start,Glass.BUTTON,Ui.RADIUS_BUTTON);
        Button already = new Button(app);
        already.setText(Ui.tidy(t("move_already")));
        already.setAllCaps(false);
        already.setTextSize(16);
        already.setTextColor(ui.ink());
        already.setTypeface(Ui.weight(500));
        already.setGravity(Gravity.CENTER);
        already.setMinHeight(ui.dp(48));
        already.setMinimumHeight(ui.dp(48));
        already.setPadding(ui.dp(12), ui.dp(8), ui.dp(12), ui.dp(8));
        already.setBackground(null);
        already.setForeground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(ui.dark ? 0x2636F1B0 : 0x18059669), null, ui.box(android.graphics.Color.WHITE, 0, Ui.RADIUS_BUTTON)));
        already.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        already.setHyphenationFrequency(android.text.Layout.HYPHENATION_FREQUENCY_NONE);
        already.setFilterTouchesWhenObscured(true);
        already.setFocusable(true);
        already.setOnClickListener(v -> {
            Ui.haptic(v, false);
            app.open(new MoveScreen(true));
        });
        col.addView(already, Ui.wide(ui.dp(4)));
    }

    private LinearLayout line(LinearLayout col,String icon,String key) {
        LinearLayout row = ui.horizontal(col,ui.compact() || ui.low() || app.getResources().getConfiguration().screenHeightDp < 730 ? 8 : 12);
        ui.tile(row,icon,Parts.TILE,false);
        ui.type(Face.words(ui,row),Face.word(key),17,550);
        return row;
    }
}
