// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.graphics.Canvas;
import android.graphics.Paint;
import android.text.Editable;
import android.text.InputType;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.keys.KeyScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AwayStore;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.servers.Flag;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Polish;
import org.proxyworkbench.vpn.state.Television;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Face;
import org.proxyworkbench.vpn.ui.Flags;
import org.proxyworkbench.vpn.ui.Glass;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Remote;
import org.proxyworkbench.vpn.ui.Ui;

/** Only the tab is restored by the shell. Search text and server names never go into a Bundle. */
public final class CountriesScreen extends Screen {
    /** Rows of the first frame, and of every frame behind it: a hundred at once would hold the page for too long. */
    private static final int AT_ONCE = 7, LATER = 6;
    private static boolean staggeredOnce;
    private Parts p;
    private LinearLayout rows, sorts;
    private TextView status;
    private Runnable rest = () -> { };
    private final Runnable filterTick = this::refresh;
    private EditText search;
    private String query = "", snapshot;
    private boolean opened, appeared, touching, pendingRefresh;
    private final Set<String> seenCodes = new HashSet<>();
    private String told;        // what decides the rows besides the news of a check
    private int kept;           // where the person was before a country was opened

    @Override public String title() { return Face.word("countries"); }
    @Override public String saved() { return null; }
    @Override public void turned() { redraw(); }
    @Override public void resumed() { kept = 0; }

    @Override public void paused() {
        if (rows != null) {
            rows.removeCallbacks(rest);
            rows.removeCallbacks(filterTick);
        }
        rest = () -> { };
        super.paused();
    }

    @Override public void leave() {
        if (rows != null) {
            rows.removeCallbacks(rest);
            rows.removeCallbacks(filterTick);
        }
        rest = () -> { };
        super.leave();
        kept = app.place();
    }

    @Override public void build() {
        p = new Parts(this, false);
        edges(ui.room());
        page.addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) -> {
            if (oldR > oldL && r - l != oldR - oldL) page.post(() -> edges(r - l));
        });
        TextView title = Face.title(ui,page,title());
        title.setGravity(Gravity.START);
        title.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        title.setPadding(0,ui.dp(8),0,ui.dp(12));
        search = ui.field(page,"",Face.word("find"),1);
        search.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        search.setTextDirection(View.TEXT_DIRECTION_LOCALE);
        search.setCompoundDrawablesRelative(ui.icon("find",22,ui.ink()),null,null,null);
        search.setCompoundDrawablePadding(ui.dp(12));
        search.setTextSize(17);
        search.setMinHeight(ui.dp(56));
        search.setPadding(ui.dp(16),ui.dp(12),ui.dp(16),ui.dp(12));
        Glass.apply(ui,search,Glass.CARD,Ui.RADIUS_CARD);
        search.setText(query);
        status = ui.note(page, "");
        status.setPadding(0, ui.dp(8), 0, ui.dp(4));
        status.setMinLines(2);
        status.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        sorts = ui.column(page);
        sorts.setClipChildren(false);
        sorts.setClipToPadding(false);
        page.setClipChildren(false);
        page.setClipToPadding(false);
        sorts();
        if (rows != null) {
            rows.removeCallbacks(rest);
            rows.removeCallbacks(filterTick);
        }
        rows = ui.column(page);
        rows.setClipChildren(false);
        snapshot = null;
        search.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence value,int a,int b,int c) { }
            @Override public void onTextChanged(CharSequence value,int a,int b,int c) { }
            @Override public void afterTextChanged(Editable text) {
                query = text.toString();
                if (rows != null) {
                    rows.removeCallbacks(filterTick);
                    rows.postDelayed(filterTick, 120);
                }
            }
        });
        // News that waited while the person was reading further down or touching the list.
        View scroller = (View) page.getParent();
        scroller.setOnScrollChangeListener((view,x,y,oldX,oldY) -> { if (y==0 && oldY!=0) refresh(); });
        scroller.setOnTouchListener((view, event) -> {
            int action = event.getActionMasked();
            if (action == MotionEvent.ACTION_DOWN || action == MotionEvent.ACTION_MOVE) {
                touching = true;
            } else if (action == MotionEvent.ACTION_UP || action == MotionEvent.ACTION_CANCEL) {
                touching = false;
                if (pendingRefresh) {
                    pendingRefresh = false;
                    page.post(this::refresh);
                }
            }
            return false;
        });
        if (!opened) {
            opened = true;
            Model.openCountries(app);
        }
    }

    private void edges(int widthPx) {
        int edge = ui.edge(widthPx);
        int bottom = ui.dp(28);
        if (edge != page.getPaddingLeft() || edge != page.getPaddingRight() || page.getPaddingBottom() != bottom)
            page.setPadding(edge, ui.top(), edge, bottom);
    }

    @Override public void refresh() {
        if (rows == null) return;
        List<Countries.Country> list = Model.countries(app);
        news(list);
        Model.Now now = Model.now(app);
        boolean connectedNow = now.state == Model.State.CONNECTED && now.country != null;
        String selected = Model.country(app);
        String inUse = connectedNow ? now.country : selected;
        OpenNodes saved = app.state();
        int own = Model.ownServers(app);
        String asked = query + ':' + own + ':' + saved.picked + ':' + selected + ':' + (connectedNow ? now.country : "") + ':' + Model.loading() + Model.others(app) + Model.order(app) + AwayStore.version(app);
        StringBuilder version = new StringBuilder(asked);
        for (Countries.Country item : list) version.append(':').append(item.code).append(item.own).append(detail(item)).append(item.speed());
        if (version.toString().equals(snapshot)) return;
        int prevY = app.place();
        boolean reading = snapshot!=null && prevY>0;
        // A check tells something new every second. Nobody wants the rows to move under a finger.
        if ((reading || touching) && asked.equals(told)) {
            pendingRefresh = true;
            return;
        }
        pendingRefresh = false;
        snapshot = version.toString();
        told = asked;
        rows.removeCallbacks(rest);
        rows.removeCallbacks(filterTick);
        rows.removeAllViews();
        boolean empty = list.isEmpty() && own==0;
        search.setVisibility(empty ? View.GONE : View.VISIBLE);
        status.setVisibility(empty ? View.GONE : status.getText().length() == 0 ? View.INVISIBLE : View.VISIBLE);
        sorts.setVisibility(empty ? View.GONE : View.VISIBLE);
        if (empty) {
            if (Model.loading()) {
                ui.space(rows, 24, 1f);
                Parts.Ring ring = new Parts.Ring(p);
                LinearLayout.LayoutParams rp = new LinearLayout.LayoutParams(p.dp(64), p.dp(64));
                rp.gravity = Gravity.CENTER_HORIZONTAL;
                rows.addView(ring, rp);
                TextView readingText = ui.note(rows, Face.word("reading"));
                readingText.setGravity(Gravity.CENTER);
                readingText.setPadding(0, ui.dp(12), 0, 0);
                TextView nextNote = ui.note(rows, Lang.t("polish_loading_next"));
                nextNote.setGravity(Gravity.CENTER);
                nextNote.setPadding(0, ui.dp(4), 0, 0);
                ui.space(rows, 24, 2f);
                return;
            }
            ui.space(rows, 12, 1f);
            android.widget.ImageView picture = Parts.picture(ui,"empty");
            rows.addView(picture,new LinearLayout.LayoutParams(-1,ui.dp(ui.compact() || ui.low() ? 160 : 216)));
            Parts.fit(page,picture,ui.dp(96)); // the button below it must be in sight
            boolean alone = Model.asked(app) && !Model.others(app); // nothing can appear here by itself
            TextView info = ui.type(rows,alone ? t("countries_alone") : Face.word("empty"),18,500);
            info.setTextColor(ui.ink());
            info.setGravity(Gravity.CENTER);
            info.setPadding(0,0,0,ui.dp(16));
            ui.button(rows,alone ? t("add_key") : Face.word("discover"),Ui.PRIMARY,() -> {
                if (!Model.asked(app)) app.open(new FirstScreen());
                else if (Model.others(app)) {
                    Model.openCountries(app);
                    refresh();
                } else app.open(new AddScreen());
            });
            if (alone) ui.button(rows,Trouble.Help.ALLOW_OTHERS.text(),Ui.SECONDARY,this::allow);
            ui.space(rows, 16, 2f);
            return;
        }
        String filter = query.trim().toLowerCase(Locale.ROOT);
        if (filter.isEmpty()) {
            option(null,Face.word("fastest"),null,"",selected==null,false);
            away();
        }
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
            LinearLayout row = ui.pane(rows,12,Parts.ROW_MIN,() -> app.open(new KeyScreen(node.key)));
            Remote.mark(row,"own " + node.key);
            Flags.add(row,ui,code,ui.large() ? 36 : Parts.TILE);
            LinearLayout words = Face.words(ui,row);
            ui.type(words,label,18,600);
            String place = code == null ? Face.word("home_own") : Countries.name(code), pace = speed.word();
            String detail = !ui.large() || pace.isEmpty() ? place : place + " · " + pace;
            ui.type(words,detail,15,400).setTextColor(ui.muted());
            if (!ui.large() && speed != Countries.Speed.UNKNOWN) {
                LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-2, -2);
                sp.setMarginStart(ui.dp(10));
                row.addView(signalWithWord(ui, speed, false), sp);
            }
            ui.arrow(row);
            row.setContentDescription(Lang.join(label, pace.isEmpty() ? place : place + " · " + pace));
        }
        List<Countries.Country> found = Polish.orderCountries(Countries.filter(list,query), inUse);
        if (found.isEmpty() && !filter.isEmpty() && rows.getChildCount()==0) {
            String known = Countries.known(query);
            ui.note(rows,known == null ? Face.word("nothing") : Face.word("none_there",Countries.name(known))).setGravity(Gravity.CENTER);
        }
        int target = Math.max(prevY, kept);
        int initial = target > 0 ? Math.min(found.size(), Math.max(AT_ONCE, target / Math.max(1, ui.dp(Parts.ROW_MIN)) + AT_ONCE)) : AT_ONCE;
        add(found,0,initial,connectedNow ? now.country : null); // restore scroll without building 200 rows in one frame
        if (kept>0) app.place(kept);
        else if (prevY>0) app.place(prevY);
        kept = 0;
        appeared = true;
        staggeredOnce = true;
    }

    /** One line below the name: how many servers have worked there on this phone, and how many the lists promise. The bars beside it show the speed. */
    static String detail(Countries.Country item) {
        return !item.checked() ? Face.word("try",item.claimed) : item.claimed > 0 ? Face.word("counts",item.servers,item.claimed) : Face.word("found",item.servers);
    }

    /** What happens with the lists just now, so that a country which comes later is no riddle. */
    private void news(List<Countries.Country> list) {
        String text = "";
        if (Model.others(app) && Model.loading()) text = Face.word("updating",list.size());
        else if (Model.others(app) && Model.listed()>0) {
            long at = Model.listed();
            int parts = android.text.format.DateUtils.FORMAT_SHOW_TIME | (android.text.format.DateUtils.isToday(at) ? 0
                : android.text.format.DateUtils.FORMAT_SHOW_DATE | android.text.format.DateUtils.FORMAT_NO_YEAR | android.text.format.DateUtils.FORMAT_ABBREV_MONTH);
            text = Face.word("updated",android.text.format.DateUtils.formatDateTime(app,at,parts),list.size());
        }
        Ui.put(status,text);
        if (search.getVisibility() == View.VISIBLE)
            status.setVisibility(text.isEmpty() ? View.INVISIBLE : View.VISIBLE);
    }

    private void sorts() {
        sorts.removeAllViews();
        // One line that is moved sideways: edge-to-edge scrolling without clipping seams beside chips.
        int edge = ui.edge();
        android.widget.HorizontalScrollView line = new android.widget.HorizontalScrollView(app);
        line.setHorizontalScrollBarEnabled(false);
        line.setHorizontalFadingEdgeEnabled(true); // the last word fades out instead of ending in the middle: there is more
        line.setFadingEdgeLength(ui.dp(28));
        line.setClipChildren(true);
        line.setClipToPadding(false);
        line.setPadding(edge,ui.dp(6),edge,ui.dp(6));
        LinearLayout.LayoutParams lp = Ui.wide(0);
        lp.leftMargin = -edge;
        lp.rightMargin = -edge;
        sorts.addView(line,lp);
        LinearLayout inside = new LinearLayout(app);
        inside.setClipChildren(false);
        inside.setClipToPadding(false);
        line.addView(inside,new android.widget.FrameLayout.LayoutParams(-2,-2));
        Parts.Flow flow = p.chips(inside);
        flow.setLayoutParams(new LinearLayout.LayoutParams(-2,-2));
        Countries.Order now = Model.order(app);
        for (Countries.Order order : Countries.Order.values()) p.chip(flow,null,Face.word("order_" + order.name().toLowerCase(Locale.ROOT)),order==now,() -> {
            if (order==Model.order(app)) return;
            Model.order(app,order);
            snapshot = null;
            sorts();
            refresh();
        });
        View chosen = flow.getChildAt(now.ordinal());
        line.post(() -> line.requestChildRectangleOnScreen(flow,new android.graphics.Rect(chosen.getLeft(),0,chosen.getRight(),chosen.getHeight()),true));
    }

    /** These rows now and the others with the next frames. */
    private void add(List<Countries.Country> list,int from,int count,String connectedCode) {
        int end = Math.min(list.size(),from+count);
        for (int i=from;i<end;i++) {
            Countries.Country item = list.get(i);
            boolean isConnected = connectedCode != null && connectedCode.equals(item.code);
            boolean pinnedFirst = i == 0 && (isConnected || item.chosen);
            Countries.Order order = Model.order(app);
            if (!pinnedFirst && order==Countries.Order.REGION && (i==0 || (i==1 && (list.get(0).chosen || (connectedCode != null && connectedCode.equals(list.get(0).code))))
                    || Countries.Region.of(list.get(i-1).code)!=Countries.Region.of(item.code) || list.get(i-1).own && !item.own)) {
                TextView part = ui.type(rows,Face.word("region_" + Countries.Region.of(item.code).name().toLowerCase(Locale.ROOT)),17,700);
                part.setPadding(0,ui.dp(24),0,ui.dp(8));
                Ui.heading(part);
            }
            if (!pinnedFirst && order==Countries.Order.SPEED && !item.checked() && (i==0 || list.get(i-1).checked()
                    || (i==1 && (list.get(0).chosen || (connectedCode != null && connectedCode.equals(list.get(0).code)))))) {
                TextView part = ui.type(rows,Face.word("unchecked"),17,700);
                part.setPadding(0,ui.dp(24),0,ui.dp(8));
                Ui.heading(part);
                ui.note(rows,Face.word("unchecked_hint")).setPadding(0,0,0,ui.dp(8));
            }
            option(item, isConnected);
        }
        if (end<list.size()) rows.postOnAnimation(rest = () -> add(list,end,LATER,connectedCode));
        else {
            if (Model.asked(app) && !Model.others(app)) ui.button(rows,Trouble.Help.ALLOW_OTHERS.text(),Ui.SECONDARY,this::allow);
            LinearLayout foot = p.column(rows);
            int bans = org.proxyworkbench.vpn.search.Known.bans(app);
            if (bans>0) p.quiet(foot,Face.word("pardon",bans),() -> {
                org.proxyworkbench.vpn.search.Known.pardon(app);
                snapshot = null;
                refresh();
            });
            p.quiet(foot,Face.word("how_title"),() -> app.open(new HowScreen()));
        }
    }

    /** Only own servers are used, so most countries are missing here. */
    private void allow() {
        app.consent(t("way_risk"),t("allow_public"),() -> {
            AutoRun.strangers(app,true);
            Model.openCountries(app);
            refresh();
        });
    }

    /** The way to the countries that are left out, and which they are. */
    private void away() {
        List<String> names = new ArrayList<>();
        for (String code : AwayStore.of(app)) names.add(Countries.name(code));
        LinearLayout row = ui.pane(rows,12,Parts.ROW_MIN,() -> app.open(new AwayScreen()));
        Remote.mark(row,"away");
        p.tile(row,"direct",Parts.AZURE,ui.large() ? 36 : Parts.TILE);
        LinearLayout words = Face.words(ui,row);
        ui.type(words,t("daily_away_title"),18,600);
        if (!names.isEmpty()) ui.type(words,String.join(", ",names),15,400).setTextColor(ui.muted());
        ui.arrow(row);
        row.setContentDescription(Lang.join(t("daily_away_title"),String.join(", ",names)));
    }

    private void option(Countries.Country item, boolean connected) {
        String sub = connected ? Lang.t("health_connected") : AwayStore.closed(app,item.code) ? t("daily_away_row") : detail(item);
        boolean highlight = item.chosen || (connected && Model.country(app) != null);
        option(item.code,item.name(),item.checked() ? item.speed() : null,sub,highlight,connected);
    }

    private void option(String code,String name,Countries.Speed speed,String detail,boolean selected,boolean connected) {
        boolean auto = code == null;
        boolean small = ui.compact();
        LinearLayout row = ui.pane(rows,12,Parts.ROW_MIN,() -> {
            if (code != null) {
                CountryScreen.open(app,code);
                return;
            }
            Model.choose(app,null);
            if (app.top()==this) app.home("",Ui.IDLE);
        });
        boolean newlyFound = code != null && appeared && !seenCodes.contains(code);
        if (code != null) seenCodes.add(code);
        if (!staggeredOnce && !appeared && rows.getChildCount()<=6) ui.enter(row,(rows.getChildCount()-1)*18,false);
        else if (newlyFound && Ui.motion()) {
            row.setAlpha(0f);
            row.animate().alpha(1f).setDuration(180).setInterpolator(Ui.EASE).start();
        }
        if (selected) Glass.apply(ui,row,Glass.SELECTED,Ui.RADIUS_CARD);
        row.setSelected(selected);
        // For a remote control: the page begins at the choice of now, and the light stays on a country whose numbers change.
        row.setFocusedByDefault(selected);
        Remote.mark(row,"country " + code);
        int size = ui.dp(ui.large() ? 36 : Parts.TILE);
        if (auto) row.addView(ui.image("flash",30,selected ? ui.text() : ui.emerald()),new LinearLayout.LayoutParams(size,ui.dp(30)));
        else Flags.add(row,ui,code,ui.large() ? 36 : Parts.TILE);
        LinearLayout text = Face.words(ui,row);
        ui.type(text,name,auto && !small ? 20 : 18,auto ? 700 : 600);
        String line = ui.large() && speed != null && speed != Countries.Speed.UNKNOWN
            ? (detail.isEmpty() ? speed.word() : detail + " · " + speed.word()) : detail;
        if (!line.isEmpty()) ui.type(text,line,15,400).setTextColor(selected ? ui.text() : connected ? ui.good() : ui.muted());
        row.setContentDescription(auto ? Lang.join(name,detail)
            : speed != null ? Lang.join(name + ".",connected ? Lang.t("health_connected") + "." : "",speed.word() + ".",detail)
            : Lang.join(name + ".",detail + ".",Face.word("unchecked")));
        if (speed != null && speed != Countries.Speed.UNKNOWN && !ui.large()) {
            LinearLayout.LayoutParams sp = new LinearLayout.LayoutParams(-2,-2);
            sp.setMarginStart(ui.dp(10));
            row.addView(signalWithWord(ui,speed,selected),sp);
        }
        if (selected) {
            View check = ui.image("complete",20,ui.dark ? 0xFF006442 : ui.good());
            check.setBackground(ui.box(0xFFFFFFFF,0,Parts.MARK / 2));
            int pad = ui.dp(4);
            check.setPadding(pad,pad,pad,pad);
            LinearLayout.LayoutParams cp = new LinearLayout.LayoutParams(ui.dp(Parts.MARK),ui.dp(Parts.MARK));
            cp.setMarginStart(ui.dp(10));
            row.addView(check,cp);
        } else if (!auto && (speed == null || speed == Countries.Speed.UNKNOWN)) ui.arrow(row);
    }

    static LinearLayout signalWithWord(Ui ui, Countries.Speed speed, boolean onSelected) {
        LinearLayout col = new LinearLayout(ui.activity);
        col.setOrientation(LinearLayout.VERTICAL);
        col.setGravity(Gravity.CENTER_HORIZONTAL);
        col.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO_HIDE_DESCENDANTS);
        col.addView(new Signal(ui, speed, onSelected), new LinearLayout.LayoutParams(ui.dp(32), ui.dp(20)));
        String word = speed.word();
        if (!word.isEmpty()) {
            TextView label = new TextView(ui.activity);
            label.setText(word);
            label.setTextSize(Television.letters(12, ui.tv));
            label.setSingleLine(true);
            label.setIncludeFontPadding(false);
            label.setPadding(0, ui.dp(2), 0, 0);
            label.setTextColor(onSelected ? ui.text() : ui.muted());
            col.addView(label, new LinearLayout.LayoutParams(-2, -2));
        }
        return col;
    }

    static final class Signal extends View {
        private final Ui ui;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int bars;
        private final boolean onSelected;
        Signal(Ui ui,Countries.Speed speed) { this(ui,speed,false); }
        Signal(Ui ui,Countries.Speed speed,boolean onSelected) {
            super(ui.activity);
            this.ui = ui;
            this.onSelected = onSelected;
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
            bars = Polish.signalBars(speed);
        }
        @Override protected void onDraw(Canvas c) {
            int active = onSelected ? (ui.dark ? 0xFFFFFFFF : 0xFF04694A) : ui.emerald();
            int inactive = onSelected ? active : (ui.dark ? 0xFF5D767A : 0xFF6F8F87);
            float stroke = Math.max(1f,ui.dp(1));
            float h = getHeight();
            float step = h / 4f;
            float r = ui.dp(2);
            for (int i=0;i<4;i++) {
                float left = ui.dp(i*9), top = Math.max(0f, h - step * (i + 1)), right = ui.dp(i*9+5), bottom = h;
                if (onSelected && i>=bars) {
                    paint.setStyle(Paint.Style.STROKE);
                    paint.setStrokeWidth(stroke);
                    paint.setColor(inactive);
                    c.drawRoundRect(left+stroke*.5f,top+stroke*.5f,right-stroke*.5f,bottom-stroke*.5f,r,r,paint);
                } else {
                    paint.setStyle(Paint.Style.FILL);
                    paint.setColor(i<bars ? active : inactive);
                    c.drawRoundRect(left,top,right,bottom,r,r,paint);
                }
            }
        }
    }
}
