// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.List;
import java.util.Locale;

/** Only the tab is restored by the shell. Search text and server names never go into a Bundle. */
final class CountriesScreen extends Screen {
    private LinearLayout rows;
    private EditText search;
    private String query = "", snapshot;
    private boolean opened, appeared;

    @Override String title() { return Face.word("countries"); }
    @Override String saved() { return null; }
    @Override void turned() { redraw(); }

    @Override void build() {
        int width = app.getResources().getConfiguration().screenWidthDp;
        int edge = ui.dp(Math.max(16,(width-530)/2));
        page.setPadding(edge,ui.top(),edge,ui.dp(14));
        ui.brand(page);
        TextView title = Face.title(ui,page,title());
        title.setGravity(Gravity.START);
        title.setPadding(ui.dp(4),ui.dp(18),ui.dp(4),ui.dp(10));
        search = ui.field(page,"",Face.word("find"),1);
        search.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.setCompoundDrawablesRelative(ui.icon("find",23,ui.ink()),null,null,null);
        search.setCompoundDrawablePadding(ui.dp(12));
        search.setTextSize(18);
        search.setMinHeight(ui.dp(52));
        search.setPadding(ui.dp(16),ui.dp(12),ui.dp(16),ui.dp(12));
        Glass.apply(ui,search,Glass.CARD,24);
        search.setText(query);
        rows = ui.column(page);
        rows.setClipChildren(false);
        snapshot = null;
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence value,int a,int b,int c) { }
            @Override public void onTextChanged(CharSequence value,int a,int b,int c) { }
            @Override public void afterTextChanged(Editable text) { query = text.toString(); refresh(); }
        });
        if (!opened) {
            opened = true;
            Model.openCountries(app);
        }
    }

    @Override void refresh() {
        if (rows == null) return;
        List<Countries.Country> list = Model.countries(app);
        String selected = Model.country(app);
        OpenNodes saved = app.state();
        int own = Model.ownServers(app);
        StringBuilder version = new StringBuilder(query).append(':').append(own).append(':').append(saved.picked).append(':').append(selected).append(':').append(Model.loading());
        for (Countries.Country item : list) version.append(':').append(item.code).append(item.ms).append(item.own);
        if (version.toString().equals(snapshot)) return;
        snapshot = version.toString();
        rows.removeAllViews();
        boolean empty = list.isEmpty() && own==0;
        search.setVisibility(empty ? View.GONE : View.VISIBLE);
        if (empty) {
            if (Model.loading()) {
                ui.note(rows,Face.word("home_connecting")).setGravity(Gravity.CENTER);
                return;
            }
            android.widget.ImageView picture = Parts.picture(ui,"empty");
            rows.addView(picture,new LinearLayout.LayoutParams(-1,ui.dp(ui.compact() ? 232 : 300)));
            Parts.fit(page,picture,ui.dp(96)); // the button below it must be in sight
            TextView info = ui.type(rows,Face.word("empty"),19,500);
            info.setTextColor(ui.ink());
            info.setGravity(Gravity.CENTER);
            info.setPadding(0,0,0,ui.dp(20));
            ui.button(rows,Face.word("discover"),Ui.PRIMARY,() -> {
                if (!Model.asked(app)) app.open(new FirstScreen());
                else if (Model.others(app)) {
                    Model.openCountries(app);
                    refresh();
                } else app.open(new AddScreen());
            });
            return;
        }
        option(null,Face.word("fastest"),Countries.Speed.UNKNOWN,selected==null);
        String filter = query.trim().toLowerCase(Locale.ROOT);
        for (OpenNodes.Node node : saved.nodes) {
            if (saved.strangers.contains(node.key)) continue;
            String code = Known.place(app,node);
            String plain = Flag.plain(node.name);
            if (plain.equals(Flag.of(plain))) plain = code == null ? Face.word("home_own") : Countries.name(code);
            if (!plain.toLowerCase(Locale.ROOT).contains(filter)
                && (code == null || !Countries.name(code).toLowerCase(Locale.ROOT).contains(filter))) continue;
            Integer delay = KeysScreen.delay(node.key);
            Countries.Speed speed = Countries.Speed.of(delay == null ? Known.speed(node.key) : delay);
            String label = Lang.quoted(plain);
            LinearLayout row = ui.pane(rows,9,67,() -> app.open(new KeyScreen(node.key)));
            Flags.add(row,ui,code,ui.large() ? 33 : 44);
            LinearLayout words = Face.words(ui,row);
            ui.type(words,label,19,600);
            String place = code == null ? Face.word("home_own") : Countries.name(code), pace = speed.word();
            String detail = pace.isEmpty() ? place : place + " · " + pace;
            ui.type(words,detail,16,400).setTextColor(ui.muted());
            ui.arrow(row);
            row.setContentDescription(Lang.join(label,detail));
        }
        for (Countries.Country item : list) {
            String name = item.name();
            if (name.toLowerCase(Locale.ROOT).contains(filter) || item.code.toLowerCase(Locale.ROOT).contains(filter))
                option(item.code,name,item.speed(),item.chosen);
        }
        if (rows.getChildCount()==1 && !filter.isEmpty()) ui.note(rows,Face.word("nothing")).setGravity(Gravity.CENTER);
        appeared = true;
    }

    private void option(String code,String name,Countries.Speed speed,boolean selected) {
        boolean auto = code == null;
        boolean small = ui.compact();
        LinearLayout row = ui.pane(rows,auto ? 14 : 9,auto ? 63 : small ? 62 : 68,() -> {
            Model.choose(app,code);
            if (app.top()==this) app.home("",Ui.IDLE);
        });
        if (!appeared && rows.getChildCount()<=8) ui.enter(row,(rows.getChildCount()-1)*25,false);
        if (selected) Glass.apply(ui,row,Glass.SELECTED,24);
        row.setSelected(selected);
        int size = ui.dp(ui.large() ? 33 : 44);
        if (auto) row.addView(ui.image("flash",34,selected ? ui.text() : ui.emerald()),new LinearLayout.LayoutParams(size,ui.dp(32)));
        else Flags.add(row,ui,code,ui.large() ? 33 : 44);
        LinearLayout text = Face.words(ui,row);
        ui.type(text,name,auto && !small ? 21 : 19,auto ? 700 : 600);
        if (speed != Countries.Speed.UNKNOWN) ui.type(text,speed.word(),16,400).setTextColor(selected ? ui.text() : ui.muted());
        row.setContentDescription(Lang.join(name,speed.word()));
        if (selected) {
            View check = ui.image("complete",23,ui.dark ? 0xFF006442 : ui.good());
            check.setBackground(ui.box(0xFFFFFFFF,0,18));
            int pad = ui.dp(5);
            check.setPadding(pad,pad,pad,pad);
            row.addView(check,new LinearLayout.LayoutParams(ui.dp(28),ui.dp(28)));
        } else if (!auto) row.addView(new Signal(ui,speed),new LinearLayout.LayoutParams(ui.dp(32),ui.dp(25)));
    }

    private static final class Signal extends View {
        private final Ui ui;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int bars;
        Signal(Ui ui,Countries.Speed speed) {
            super(ui.activity);
            this.ui = ui;
            bars = speed == Countries.Speed.FAST ? 4 : speed == Countries.Speed.NORMAL ? 2 :
                speed == Countries.Speed.SLOW ? 1 : 0;
        }
        @Override protected void onDraw(Canvas c) {
            for (int i=0;i<4;i++) {
                paint.setColor(i<bars ? ui.emerald() : ui.dark ? 0xFF42565B : 0xFFB3D4CC);
                c.drawRoundRect(ui.dp(i*9),ui.dp(18-6*i),ui.dp(i*9+5),getHeight(),ui.dp(2),ui.dp(2),paint);
            }
        }
    }
}
