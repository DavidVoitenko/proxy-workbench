// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ObjectAnimator;
import android.animation.PropertyValuesHolder;
import android.animation.StateListAnimator;
import android.animation.ValueAnimator;
import android.content.Context;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.ColorFilter;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.PixelFormat;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.SweepGradient;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.RippleDrawable;
import android.text.InputType;
import android.text.Layout;
import android.text.TextWatcher;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.animation.LinearInterpolator;
import android.view.animation.PathInterpolator;
import android.widget.Button;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.qr.Qr;
import org.proxyworkbench.vpn.screens.RiskScreen;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Television;

/**
 * What every page outside of the main one is made of: the sign of the app, one headline, a picture, panes of
 * smoked glass with coloured icons, one bright button. A page says what it shows, and this class how it looks.
 */
public final class Parts {
    public static final int GREEN = 0, BLUE = 1, PURPLE = 2, PINK = 3, AZURE = 4, AMBER = 5, RED = 6;
    public static final int TILE = 40, MARK = 24, ROW_MIN = 58;
    private static final Object SECTION = new Object(), CARD = new Object();
    /** Top and bottom of a tile and its icon, on the dark page and on the light one. */
    private static final int[][] DARK = {{0xFF12594A, 0xFF072A26, 0xFF4BF0AE}, {0xFF174A66, 0xFF0B2435, 0xFF8FDCFF},
        {0xFF44305F, 0xFF20162F, 0xFFD5B8FF}, {0xFF5E2B50, 0xFF2C1428, 0xFFFFB3E6}, {0xFF1C4F8C, 0xFF0D2647, 0xFFA5D2FF},
        {0xFF66481C, 0xFF2E210E, 0xFFFFCB6B}, {0xFF66302E, 0xFF2E1514, 0xFFFFA59A}};
    private static final int[][] LIGHT = {{0xFFDFF3EA, 0xFFEAF7F1, 0xFF06694A}, {0xFFDDEFFA, 0xFFEAF5FC, 0xFF0A6595},
        {0xFFECE3FB, 0xFFF4EEFD, 0xFF6A33BD}, {0xFFFAE3F1, 0xFFFDF0F8, 0xFFA02A7C}, {0xFFE0EAFC, 0xFFECF2FD, 0xFF1C57AE},
        {0xFFFBECD0, 0xFFFDF5E6, 0xFF7D4B05}, {0xFFFBE2DF, 0xFFFDEFED, 0xFFA82D2D}};
    static final PathInterpolator EASE = new PathInterpolator(.22f, 1, .36f, 1);
    private static final java.util.Set<String> SHOWN = new java.util.HashSet<>();
    private static int lastScreenId; // the page that has already come in

    public final Screen screen;
    public final MainActivity app;
    final Ui ui;
    public final LinearLayout page;
    public final boolean dark, first;
    private final boolean firstVisit;
    private final float scale;
    private final boolean tab;
    private boolean stagger = true;
    private int order, headEnd;

    /** Called at the start of build(). */
    public Parts(Screen screen) { this(screen, true); }

    /** Not `whole`: a few parts on a page that keeps its own edges. */
    public Parts(Screen screen, boolean whole) {
        this.screen = screen;
        app = screen.app;
        ui = screen.ui;
        page = screen.page;
        dark = ui.dark;
        tab = Navigation.tab(screen) >= 0;
        scale = app.getResources().getConfiguration().fontScale;
        first = lastScreenId != System.identityHashCode(screen);
        lastScreenId = System.identityHashCode(screen);
        firstVisit = SHOWN.add(screen.getClass().getName());
        if (!whole) return;
        page.setClipChildren(false);
        page.setClipToPadding(false);
        edges(ui.room());
        // The phone is turned without a new page, and what was typed stays.
        page.addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) -> { if (oldR > oldL && r - l != oldR - oldL) page.post(() -> edges(r - l)); });
    }

    /** Exact edge (16 dp under 400 dp, 20 dp above) and generous bottom room on tabs. */
    private void edges(int width) {
        int edge = ui.edge(width);
        int top = page.getPaddingTop() == 0 ? ui.top() : page.getPaddingTop();
        int bottom = Math.max(page.getPaddingBottom(), dp(tab ? 28 : 24));
        if (edge != page.getPaddingLeft() || edge != page.getPaddingRight() || top != page.getPaddingTop() || bottom != page.getPaddingBottom())
            page.setPadding(edge, top, edge, bottom);
    }

    public int dp(float value) { return Math.round(value * app.getResources().getDisplayMetrics().density); }

    /** Disables card stagger animation on tab roots so switching tabs never looks dim or empty. */
    public Parts steady() {
        stagger = false;
        return this;
    }

    public boolean large() { return scale > 1.35f; }
    public boolean narrow() { return app.getResources().getConfiguration().screenWidthDp < 350; }
    public boolean shortScreen() { return app.getResources().getConfiguration().screenHeightDp < 700; }
    public boolean flat() { return app.getResources().getConfiguration().screenHeightDp < 520; }

    private View lastVisible(LinearLayout parent) {
        for (int i = parent.getChildCount() - 1; i >= 0; i--) {
            View child = parent.getChildAt(i);
            if (child.getVisibility() != View.GONE) return child;
        }
        return null;
    }

    private View lastVisibleBefore(LinearLayout parent, View before) {
        boolean found = false;
        for (int i = parent.getChildCount() - 1; i >= 0; i--) {
            View child = parent.getChildAt(i);
            if (child == before) { found = true; continue; }
            if (found && child.getVisibility() != View.GONE) return child;
        }
        return null;
    }

    private boolean isHead(View view) {
        return view != null && page.indexOfChild(view) >= 0 && page.indexOfChild(view) < headEnd;
    }

    private int gap(LinearLayout parent, int normalDp) {
        View prev = lastVisible(parent);
        if (prev == null) return parent.getTag() == CARD ? 0 : dp(normalDp == 24 ? 16 : 12);
        if (prev.getTag() == SECTION) return dp(8);
        if (isHead(prev)) return dp(normalDp == 24 ? 16 : 12);
        return dp(normalDp);
    }

    // ---- The top of a page ----

    /** One unified head: back bar with title beside it on child pages, big left title on tabs. No Workbench sign here. */
    public TextView head(String title, boolean centred, boolean back) {
        View window = (View) page.getParent();
        boolean sheet = window != null && window.getParent() instanceof Sheet;
        int from = sheet ? 1 : 0;       // the grip of a sheet
        while (page.getChildCount() > from + 1) page.removeViewAt(from);

        if (back) {
            LinearLayout bar = new LinearLayout(app);
            bar.setGravity(Gravity.CENTER_VERTICAL);
            bar.setMinimumHeight(dp(48));
            bar.setClipChildren(false);
            View side = square(bar, "back", Lang.t("back"), 48, app::onBackPressed);
            side.setId(android.R.id.home);

            float size = (narrow() ? 20 : 22) / Math.max(1f, scale / 1.2f);
            TextView head = plain(title, size, 700, ui.text());
            float room = Math.max(dp(120), app.getResources().getDisplayMetrics().widthPixels - dp(96));
            float widest = 0;
            for (String word : head.getText().toString().split("[ \\u00A0\\n]")) widest = Math.max(widest, head.getPaint().measureText(word));
            if (widest > room) head.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, head.getTextSize() * room / widest);
            head.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
            head.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            head.setLetterSpacing(Lang.spacing(-.015f));
            head.setLineSpacing(0, 1.08f);
            head.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
            head.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
            Ui.heading(head);
            LinearLayout.LayoutParams lp = Ui.share();
            lp.setMarginStart(dp(12));
            bar.addView(head, lp);

            LinearLayout.LayoutParams bp = Ui.wide(0);
            bp.bottomMargin = dp(4);
            page.addView(bar, from, bp);
            headEnd = from + 2;
            return head;
        }

        TextView head = headline(title, narrow() ? 28 : 30);
        head.setGravity(Gravity.START);
        head.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        head.setPadding(0, dp(8), 0, dp(8));
        page.addView(head, from, Ui.wide(0));
        headEnd = from + 2;
        return head;
    }

    /** Whole words only: where the longest one is too wide for a small phone or a large font, the headline gets smaller. */
    private TextView headline(String text, float size) {
        TextView view = plain(text, size / Math.max(1, scale / 1.35f), 800, ui.text());
        float wide = app.getResources().getDisplayMetrics().widthPixels - dp(48), widest = 0;
        for (String word : view.getText().toString().split("[ \\u00A0\\n]")) widest = Math.max(widest, view.getPaint().measureText(word));
        if (widest > wide) view.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, view.getTextSize() * wide / widest);
        view.setLetterSpacing(Lang.spacing(-.025f));
        view.setLineSpacing(0, 1.04f);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        view.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        Ui.heading(view);
        return view;
    }

    /**
     * The same for a text beside a picture, whose place only the layout knows. Many phones have no rules to divide the words of
     * a language, and then they cut a long one anywhere.
     */
    public static void whole(TextView view) {
        view.addOnLayoutChangeListener((v, l, t, r, b, oldL, oldT, oldR, oldB) -> {
            float room = r - l - view.getCompoundPaddingLeft() - view.getCompoundPaddingRight(), widest = 0;
            if (room <= 0 || r - l == oldR - oldL) return;
            for (String word : view.getText().toString().split("[ \\u00A0\\n]")) widest = Math.max(widest, view.getPaint().measureText(word));
            float fits = view.getTextSize() * Math.max(.7f, room / Math.max(1, widest) * .985f);
            boolean divided = widest * .7f > room; // a word that is too long even then
            if (widest > room) view.post(() -> {
                view.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, fits);
                if (divided) view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NORMAL);
            });
        });
    }

    /** A headline further down, such as the one of a result. */
    public TextView headline(LinearLayout parent, String text, float size) {
        TextView view = headline(text, narrow() ? size - 2 : size);
        view.setGravity(Gravity.START);
        view.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        view.setPadding(0, 0, 0, 0);
        parent.addView(view, Ui.wide(gap(parent, 12)));
        return view;
    }

    /** A short empty-state page: what is left of the height goes above and below, so nothing hangs at the top. */
    public void calm() {
        int at = Math.max(0, Math.min(page.getChildCount(), headEnd));
        page.addView(new View(app), at, new LinearLayout.LayoutParams(1, 0, 1));
        page.addView(new View(app), new LinearLayout.LayoutParams(1, 0, 2));
    }

    /** A picture made of light. It has no edge, so it lies on any pane, and settles gently when shown. */
    public ImageView art(LinearLayout parent, String name, int height) {
        ImageView view = picture(ui, name);
        int h = flat() ? Math.min(height, 96) : shortScreen() ? Math.min(height, 124) : height;
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-1, dp(h));
        place.topMargin = dp(6);
        place.bottomMargin = dp(6);
        parent.addView(view, place);
        return view;
    }

    /** The same for a page that is not made of Parts. */
    public static ImageView picture(Ui ui, String name) {
        ImageView view = new Floating(ui.activity, ui.dp(3));
        view.setImageDrawable(ui.activity.getDrawable(ui.activity.getResources().getIdentifier("art_" + name, "drawable", ui.activity.getPackageName())));
        view.setScaleType(ImageView.ScaleType.FIT_CENTER);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return view;
    }

    /** The pictures of a page, which say nothing that the words do not say. */
    public static void pictures(ViewGroup page, boolean shown) {
        for (int i = 0; i < page.getChildCount(); i++) {
            View child = page.getChildAt(i);
            if (child instanceof Floating) child.setVisibility(shown ? View.VISIBLE : View.GONE);
            else if (child instanceof QuietScene) {
                ((QuietScene) child).setSuppressed(!shown);
                child.setVisibility(shown ? View.VISIBLE : View.GONE);
            }
        }
    }

    /** Before the page is drawn for the first time, the picture gives up what the rest of the page lacks. */
    public static void fit(LinearLayout page, ImageView picture, int least) {
        picture.getViewTreeObserver().addOnPreDrawListener(new android.view.ViewTreeObserver.OnPreDrawListener() {
            @Override public boolean onPreDraw() {
                int over = page.getParent() == null ? 0 : page.getHeight() - ((View) page.getParent()).getHeight(), now = picture.getHeight();
                if (over > 0 && now > least) {
                    picture.getLayoutParams().height = Math.max(least, now - over);
                    picture.requestLayout();
                    return false;
                }
                picture.getViewTreeObserver().removeOnPreDrawListener(this);
                return true;
            }
        });
    }

    /** A large sign in a ball of glass, for a page without a picture of its own. */
    public View emblem(LinearLayout parent, String icon, int tint) {
        int side = flat() ? 96 : shortScreen() ? 112 : 128;
        ImageView view = new Floating(app, dp(3));
        view.setImageDrawable(new Orb(this, line(icon, Math.round(side * .34f), tints()[tint][2]), tints()[tint], side));
        view.setScaleType(ImageView.ScaleType.CENTER);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-1, dp(side));
        place.topMargin = dp(4);
        place.bottomMargin = dp(4);
        parent.addView(view, place);
        return view;
    }

    /** A code for a camera on lit glass, dark on white: many readers miss an inverted one. The words are inside the pane. */
    public LinearLayout code(LinearLayout parent, String text, String description, String words, boolean love) {
        android.widget.FrameLayout frame = new android.widget.FrameLayout(app);
        frame.setClipChildren(false);
        LinearLayout box = new LinearLayout(app);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setClipChildren(false);
        box.setPadding(dp(16), dp(16), dp(16), dp(16));
        box.setBackground(new Pane(this, Pane.LIT, Ui.RADIUS_CARD, null));
        box.setTag(CARD);
        android.util.DisplayMetrics screen = app.getResources().getDisplayMetrics();
        int side = ui.tv ? Math.min(dp(Television.CODE), screen.heightPixels - dp(240)) : flat() ? Math.min(dp(160), screen.heightPixels - dp(180))
            : shortScreen() ? Math.min(dp(188), screen.widthPixels - dp(96))
            : Math.min(dp(240), screen.widthPixels - dp(96));
        QrView code = new QrView(this, Qr.draw(text));
        code.setContentDescription(description);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(side, side);
        place.gravity = Gravity.CENTER_HORIZONTAL;
        box.addView(code, place);
        TextView line = words(box, words, 17, 600, ui.text());
        line.setGravity(Gravity.CENTER_HORIZONTAL);
        line.setLineSpacing(0, 1.12f);
        line.setPadding(0, dp(12), 0, 0);
        line.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        if (words.indexOf(' ') < 0) { // an address that somebody types from the screen
            line.setTextDirection(View.TEXT_DIRECTION_LTR);
            line.setMaxLines(2);
            line.setMinHeight(dp(40));
            line.setLayoutParams(new LinearLayout.LayoutParams(-1, -2));
            line.setAutoSizeTextTypeUniformWithConfiguration(10, 17, 1, android.util.TypedValue.COMPLEX_UNIT_SP);
        }
        frame.addView(box, new android.widget.FrameLayout.LayoutParams(-1, -2));
        parent.addView(frame, Ui.wide(gap(parent, 12)));
        appear(frame);
        if (!love || narrow() || shortScreen()) return box;
        ImageView heart = new Floating(app, dp(2));
        heart.setImageDrawable(app.getDrawable(id("art_heart")));
        heart.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        android.widget.FrameLayout.LayoutParams end = new android.widget.FrameLayout.LayoutParams(dp(56), dp(56), Gravity.TOP | Gravity.END);
        end.topMargin = -dp(16);
        end.setMarginEnd(-dp(8));
        frame.addView(heart, end);
        return box;
    }

    /** At most two short sentences under the headline or the picture. */
    public TextView lead(LinearLayout parent, String text, boolean centred) {
        TextView view = words(parent, text, 17, 400, dark ? 0xFFC9D8D5 : 0xFF3B544D);
        view.setLineSpacing(0, 1.18f);
        view.setBreakStrategy(centred || text.length() <= 60 ? Layout.BREAK_STRATEGY_BALANCED : Layout.BREAK_STRATEGY_HIGH_QUALITY);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        view.setGravity(centred ? Gravity.CENTER_HORIZONTAL : Gravity.START);
        if (!centred) view.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        view.setPadding(0, 0, 0, dp(4));
        view.setLayoutParams(Ui.wide(gap(parent, 8)));
        return view;
    }

    // ---- Words ----

    private TextView plain(String text, float size, int weight, int color) {
        TextView view = new TextView(app);
        view.setText(Ui.tidy(text));
        view.setTextSize(Television.letters(size, ui.tv));
        view.setTextColor(color);
        view.setIncludeFontPadding(false);
        view.setTypeface(Ui.weight(weight));
        return view;
    }

    public TextView words(LinearLayout parent, String text, float size, int weight, int color) {
        TextView view = plain(text, size, weight, color);
        view.setLineSpacing(0, 1.08f);
        parent.addView(view, Ui.wide(0));
        return view;
    }

    /** Quiet text, for what is behind "more". */
    public TextView note(LinearLayout parent, String text) {
        TextView view = words(parent, text, 15, 400, ui.muted());
        view.setLineSpacing(0, 1.2f);
        view.setGravity(Gravity.START);
        view.setBreakStrategy(text != null && text.length() <= 60 ? Layout.BREAK_STRATEGY_BALANCED : Layout.BREAK_STRATEGY_HIGH_QUALITY);
        view.setPadding(0, 0, 0, 0);
        view.setLayoutParams(Ui.wide(gap(parent, 8)));
        return view;
    }

    public TextView section(LinearLayout parent, String text) {
        TextView view = words(parent, text, 17, 700, dark ? 0xFFD9E6E3 : 0xFF23443A);
        view.setGravity(Gravity.START);
        view.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        view.setPadding(0, 0, 0, 0);
        View prev = lastVisibleBefore(parent, view);
        int top = prev == null || isHead(prev) ? dp(16) : dp(24);
        view.setLayoutParams(Ui.wide(top));
        view.setTag(SECTION);
        Ui.heading(view);
        return view;
    }

    /** What strangers can see, in one sentence. The card leads to the page about safety. */
    public void risk(LinearLayout parent, String text) {
        String clean = Ui.tidy(text);
        TextView words = hint(parent, "lock", clean, AMBER);
        android.text.SpannableStringBuilder line = new android.text.SpannableStringBuilder(clean).append("\n").append(Lang.t("risk_title"));
        line.setSpan(new android.text.style.UnderlineSpan(), clean.length() + 1, line.length(), android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        line.setSpan(new android.text.style.ForegroundColorSpan(tints()[AMBER][2]), clean.length() + 1, line.length(), android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
        words.setText(line);
        words.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_NONE);
        LinearLayout row = (LinearLayout) words.getParent();
        press(row, Ui.RADIUS_CARD, () -> app.open(new RiskScreen()));
        button(row);
    }

    /** One sentence that matters. Inside a card it has no frame or fill of its own — only its icon and colour. */
    public TextView hint(LinearLayout parent, String icon, String text, int tint) {
        boolean inside = parent.getTag() == CARD;
        LinearLayout row = new LinearLayout(app);
        row.setGravity(Gravity.CENTER_VERTICAL);
        int[] colours = tints()[tint];
        if (inside) {
            row.setPadding(0, dp(4), 0, dp(4));
            parent.addView(row, Ui.wide(gap(parent, 8)));
        } else {
            row.setPadding(dp(16), dp(12), dp(16), dp(12));
            row.setBackground(new Pane(this, Pane.TINTED, Ui.RADIUS_CARD, dark ? new int[]{colours[1], blend(colours[1], 0xFF0A1014, .5f), colours[2]}
                : new int[]{colours[1], 0xFFFFFFFF, colours[2]}));
            parent.addView(row, Ui.wide(gap(parent, 12)));
        }
        ImageView sign = image(icon, 24, colours[2]);
        row.addView(sign, new LinearLayout.LayoutParams(dp(24), dp(24)));
        TextView view = words(row, text, 16, inside ? 600 : 500, inside ? colours[2] : ui.text());
        view.setLineSpacing(0, 1.15f);
        view.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        view.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        view.setPaddingRelative(dp(12), 0, 0, 0);
        view.setLayoutParams(Ui.share());
        view.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        return view;
    }

    // ---- Glass ----

    /** A pane that holds other parts. */
    public LinearLayout card(LinearLayout parent) {
        LinearLayout box = new LinearLayout(app);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setClipChildren(false);
        box.setClipToPadding(false);
        box.setPadding(dp(16), dp(16), dp(16), dp(16));
        box.setBackground(new Pane(this, Pane.CARD, Ui.RADIUS_CARD, null));
        box.setTag(CARD);
        parent.addView(box, Ui.wide(gap(parent, 12)));
        appear(box);
        return box;
    }

    /** A pane for rows that belong together. */
    public LinearLayout group(LinearLayout parent) {
        LinearLayout box = card(parent);
        box.setPadding(0, dp(4), 0, dp(4));
        return box;
    }

    public ImageView tile(LinearLayout row, String icon, int tint, int size) {
        ImageView view = image(icon, size * 3 / 5, tints()[tint][2]);
        view.setScaleType(ImageView.ScaleType.CENTER);
        view.setBackground(new Pane(this, Pane.TILE, size <= 46 ? Ui.RADIUS_TILE : size * .3f, tints()[tint]));
        row.addView(view, new LinearLayout.LayoutParams(dp(size), dp(size)));
        return view;
    }

    public int[][] tints() { return tints(dark); }

    public static int[][] tints(boolean dark) { return dark ? DARK : LIGHT; }

    ImageView image(String icon, int size, int color) {
        ImageView view = new ImageView(app);
        view.setImageDrawable(line(icon, size, color));
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return view;
    }

    private int id(String name) { return app.getResources().getIdentifier(name, "drawable", app.getPackageName()); }

    public Drawable line(String name, int size, int color) {
        Drawable image = app.getDrawable(id("line_" + name)).mutate();
        image.setTint(color);
        image.setBounds(0, 0, dp(size), dp(size));
        if (name.equals("back") || name.equals("next") || name.equals("direct") || name.equals("list")) image.setAutoMirrored(true);
        return new Sized(image, dp(size));
    }

    /** The sign of a well-known site in its own colours. */
    public Drawable brand(String name, int size) { return new Sized(app.getDrawable(id("site_" + name)), dp(size)); }

    // ---- Rows ----

    /** The country of a server as a round flag, or a round globe while nobody knows it. */
    public void flag(LinearLayout row, String code, int size) {
        if (code != null) {
            Flags.add(row, ui, code, size);
            return;
        }
        ImageView view = image("globe", size * 3 / 5, tints()[GREEN][2]);
        view.setScaleType(ImageView.ScaleType.CENTER);
        view.setBackground(new Pane(this, Pane.TILE, size / 2f, tints()[GREEN]));
        row.addView(view, new LinearLayout.LayoutParams(dp(size), dp(size)));
    }

    /** An empty row of a card or of the page, with the place, the touch and the light of all others. */
    public LinearLayout bare(LinearLayout parent, Runnable action) {
        LinearLayout row = new LinearLayout(app);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBaselineAligned(false);
        row.setClipChildren(false);
        row.setClipToPadding(false);
        boolean own = parent == page || parent.getTag() == page;
        row.setMinimumHeight(dp(ROW_MIN));
        row.setPadding(dp(16), dp(12), dp(16), dp(12));
        if (own) row.setBackground(new Pane(this, Pane.CARD, Ui.RADIUS_CARD, null));
        else if (parent.getChildCount() > 0) {
            View line = new View(app);
            line.setBackgroundColor(dark ? 0x1AD6FFF2 : 0x1A0B5A41);
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-1, Math.max(1, dp(.8f)));
            place.setMarginStart(dp(16));
            place.setMarginEnd(dp(16));
            parent.addView(line, place);
        }
        if (action != null) press(row, Ui.RADIUS_CARD, action);
        parent.addView(row, Ui.wide(own ? gap(parent, 12) : 0));
        if (own) appear(row);
        return row;
    }

    /** A column of rows that are cards of their own, for lists that grow. */
    public LinearLayout column(LinearLayout parent) {
        LinearLayout box = new LinearLayout(app);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setClipChildren(false);
        box.setTag(page);
        parent.addView(box, Ui.wide(0));
        return box;
    }

    /** Title and a quiet line below it, beside the icon. */
    public LinearLayout text(LinearLayout row, String title, String hint) {
        LinearLayout text = new LinearLayout(app);
        text.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams place = Ui.share();
        place.setMarginStart(row.getChildCount() == 0 ? 0 : dp(12));
        place.setMarginEnd(0);
        row.addView(text, place);
        TextView head = words(text, title, narrow() ? 17 : 18, 600, ui.text());
        head.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        whole(head);
        head.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        head.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START); // a foreign name stands where the others stand
        if (hint.isEmpty()) return text;
        TextView more = words(text, hint, 15, 400, ui.muted());
        more.setPadding(0, dp(4), 0, 0);
        more.setBreakStrategy(hint.length() <= 40 ? Layout.BREAK_STRATEGY_BALANCED : Layout.BREAK_STRATEGY_HIGH_QUALITY);
        more.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        return text;
    }

    public LinearLayout row(LinearLayout parent, String icon, int tint, String title, String hint, String value, Runnable action) {
        LinearLayout row = bare(parent, action);
        tile(row, icon, tint, large() ? 36 : TILE);
        // With larger letters the value would leave the words of the hint too little room, and a long one would break in its middle.
        boolean below = large() || scale > 1.15f && !hint.isEmpty();
        LinearLayout text = text(row, title, value.isEmpty() || !below ? hint : hint.isEmpty() ? value : hint + " · " + value);
        if (!value.isEmpty() && !below) {
            TextView now = words(row, value, 16, 400, ui.muted());
            now.setSingleLine(true);
            now.setEllipsize(android.text.TextUtils.TruncateAt.END);
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-2, -2);
            place.setMarginStart(dp(8));
            place.setMarginEnd(0);
            now.setLayoutParams(place);
            now.setMaxWidth(dp(120));
        }
        arrow(row);
        text.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        button(row);
        return row;
    }

    /** Consistent vertical air for a row with several lines. */
    public LinearLayout tall(LinearLayout row) {
        row.setPadding(dp(16), dp(12), dp(16), dp(12));
        return row;
    }

    public LinearLayout row(LinearLayout parent, String icon, int tint, String title, Runnable action) { return row(parent, icon, tint, title, "", "", action); }

    /** A row that does something here. An arrow would promise another page. */
    public LinearLayout deed(LinearLayout parent, String icon, int tint, String title, Runnable action) {
        LinearLayout row = row(parent, icon, tint, title, action);
        row.removeViewAt(row.getChildCount() - 1);
        return row;
    }

    public void arrow(LinearLayout row) {
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(20), dp(20));
        place.setMarginStart(dp(12));
        row.addView(image("next", 20, ui.ink()), place);
    }

    /** Lightweight icon button inside a row card (ripple only, no card-in-card border or fill). */
    public ImageView iconButton(LinearLayout row, String icon, String title, Runnable action) {
        ImageView view = image(icon, 22, ui.text());
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        view.setContentDescription(title);
        view.setTooltipText(title);
        view.setScaleType(ImageView.ScaleType.CENTER);
        view.setBackground(null);
        press(view, Ui.RADIUS_SMALL, action);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(48), dp(48));
        place.setMarginStart(dp(4));
        row.addView(view, place);
        return view;
    }

    /** TalkBack reads the whole row once and calls it a button. */
    private static void button(View row) { Ui.asButton(row); }

    public interface Turn { /** False when the choice could not be saved, and the switch goes back. */ boolean to(boolean on); }

    /** A row with a switch. The whole row turns it. */
    public Toggle toggle(LinearLayout row, boolean on, Turn turn) {
        Toggle toggle = new Toggle(this, on);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(52), dp(32));
        place.setMarginStart(dp(12));
        row.addView(toggle, place);
        press(row, Ui.RADIUS_CARD, () -> {
            boolean wanted = !toggle.on;
            if (turn.to(wanted)) {
                Ui.haptic(row, true);
                toggle.set(wanted);
            }
        });
        row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(android.widget.Switch.class.getName());
                info.setCheckable(true);
                info.setChecked(toggle.on);
            }
        });
        return toggle;
    }

    /** One of a few answers with a standard tile icon (never oversized pictures inside rows). */
    public LinearLayout answer(LinearLayout parent, String icon, String picture, String title, String hint, boolean chosen, Runnable action) {
        return answer(parent, icon, picture, title, hint, "", chosen, false, action);
    }

    /** One of a few answers with an optional short tag ("for whom") and optional self-drawing checkmark. */
    public LinearLayout answer(LinearLayout parent, String icon, String picture, String title, String hint, String tag, boolean chosen, boolean animateMark, Runnable action) {
        LinearLayout row = bare(parent, action);
        if (chosen) row.setBackground(new Pane(this, Pane.SELECTED, Ui.RADIUS_CARD, null));
        tile(row, icon, chosen ? GREEN : AZURE, large() ? 36 : TILE);
        LinearLayout words = text(row, title, hint);
        if (tag != null && !tag.isEmpty()) {
            TextView tagView = plain(tag, 14, 600, chosen ? (dark ? 0xFFA7FFE0 : 0xFF04694A) : tints()[GREEN][2]);
            tagView.setPadding(0, dp(3), 0, 0);
            tagView.setLineSpacing(0, 1.1f);
            tagView.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            words.addView(tagView, Math.min(1, words.getChildCount()), Ui.wide(0));
        }
        if (chosen) bright(words);
        Mark mark = chosen ? new Mark(this, true) : null;
        View place = new View(app);
        if (mark != null) place.setBackground(mark);
        else place.setBackground(ui.box(0, dark ? 0x999DB5AF : 0xC4527168, MARK / 2));
        LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(dp(MARK), dp(MARK));
        mp.setMarginStart(dp(12));
        row.addView(place, mp);
        if (mark != null && animateMark) mark.play(place);
        radio(row, chosen);
        return row;
    }

    public static void radio(View row, boolean chosen) {
        row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(android.widget.RadioButton.class.getName());
                info.setCheckable(true);
                info.setChecked(chosen);
            }
        });
    }

    /** One line of a list from which one is chosen, with the tick at its end. */
    public void choice(LinearLayout list, String name, boolean chosen, Runnable action) {
        LinearLayout row = bare(list, action);
        text(row, name, "");
        View mark = new View(app);
        if (chosen) mark.setBackground(new Mark(this));
        LinearLayout.LayoutParams mp = new LinearLayout.LayoutParams(dp(MARK), dp(MARK));
        mp.setMarginStart(dp(12));
        row.addView(mark, mp);
        radio(row, chosen);
    }

    /** The quiet line on the bright glass of a chosen row. */
    public void bright(LinearLayout words) {
        if (words.getChildCount() > 1) ((TextView) words.getChildAt(1)).setTextColor(dark ? 0xFFDDFBEF : 0xFF1D4537);
    }

    /** A step that the person does, with its number in the place of an icon. */
    public void step(LinearLayout parent, int number, String text) {
        LinearLayout row = bare(parent, null);
        TextView sign = plain(Lang.number(number), 18, 700, tints()[GREEN][2]);
        sign.setGravity(Gravity.CENTER);
        int sideDp = large() ? 36 : TILE;
        sign.setBackground(new Pane(this, Pane.TILE, sideDp / 2f, tints()[GREEN]));
        int side = dp(sideDp);
        row.addView(sign, new LinearLayout.LayoutParams(side, side));
        TextView words = words(row, text, 16, 500, ui.text());
        words.setLineSpacing(0, 1.15f);
        words.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        words.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        words.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        LinearLayout.LayoutParams place = Ui.share();
        place.setMarginStart(dp(12));
        words.setLayoutParams(place);
    }

    // ---- Buttons ----

    /** The bright one. A page has exactly one. */
    public Button main(LinearLayout parent, String text, Runnable action) {
        Button button = make(parent, text, action);
        button.setTextSize(narrow() ? 17 : 18);
        int h = dp(shortScreen() || narrow() ? 54 : 56);
        button.setMinHeight(h);
        button.setMinimumHeight(h);
        button.setTextColor(ui.onAccent());
        button.setFocusedByDefault(true);
        button.setBackground(new Pane(this, Pane.MAIN, Ui.RADIUS_BUTTON, null));
        button.setLayoutParams(Ui.wide(gap(parent, 12)));
        return button;
    }

    /** A second way: flat inside a card to avoid nested glass frames, glass on the page. */
    public Button second(LinearLayout parent, String text, Runnable action) {
        Button button = make(parent, text, action);
        button.setTextSize(16);
        button.setMinHeight(dp(48));
        button.setMinimumHeight(dp(48));
        if (parent.getTag() == CARD) button.setBackground(insideButton());
        else button.setBackground(new Pane(this, Pane.CARD, Ui.RADIUS_BUTTON, null));
        button.setLayoutParams(Ui.wide(gap(parent, 12)));
        return button;
    }

    private Drawable insideButton() {
        return ui.box(dark ? 0x14FFFFFF : 0x0C047552, dark ? 0x4592DFC8 : 0x4D047552, Ui.RADIUS_BUTTON);
    }

    public Button danger(LinearLayout parent, String text, Runnable action) {
        Button button = second(parent, text, action);
        button.setTextColor(ui.bad());
        return button;
    }

    /** Only words, for what few people need. */
    public Button quiet(LinearLayout parent, String text, Runnable action) {
        Button button = make(parent, text, action);
        button.setTextSize(16);
        button.setMinHeight(dp(48));
        button.setMinimumHeight(dp(48));
        button.setTypeface(Ui.weight(500));
        button.setTextColor(dark ? 0xFFB9CBC7 : 0xFF3F5B53);
        button.setBackground(null);
        button.setLayoutParams(Ui.wide(gap(parent, 8)));
        return button;
    }

    private Button make(LinearLayout parent, String text, Runnable action) {
        Button button = new Button(app);
        button.setText(Ui.tidy(text));
        button.setAllCaps(false);
        button.setTextSize(17);
        button.setTextColor(ui.text());
        button.setTypeface(Ui.weight(700));
        button.setLetterSpacing(0);
        button.setLineSpacing(0, 1.08f);
        button.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        button.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        button.setGravity(Gravity.CENTER);
        button.setMinHeight(dp(48));
        button.setMinimumHeight(dp(48));
        button.setPadding(dp(16), dp(10), dp(16), dp(10));
        press(button, Ui.RADIUS_BUTTON, action);
        parent.addView(button);
        return button;
    }

    /** For a page whose buttons change their weight with its state: one of the styles of Ui, and dim while it does not work. */
    public void style(Button button, int style) {
        boolean on = button.isEnabled();
        int now = style * 2 + (on ? 1 : 0);
        if (Integer.valueOf(now).equals(button.getTag())) return;
        button.setTag(now);
        boolean bright = style == Ui.PRIMARY && on;
        int h = dp(style == Ui.PRIMARY ? (shortScreen() || narrow() ? 54 : 56) : 48);
        button.setMinHeight(h);
        button.setMinimumHeight(h);
        button.setFocusedByDefault(bright);
        button.setAlpha(on ? 1 : .5f);
        button.setTextColor(bright ? ui.onAccent() : style == Ui.DANGER || style == Ui.DANGER_OUTLINED ? ui.bad() : style == Ui.WARNING ? tints()[AMBER][2]
            : style == Ui.TONAL ? ui.accent() : ui.text());
        boolean insideCard = button.getParent() instanceof View && ((View) button.getParent()).getTag() == CARD;
        button.setBackground(style == Ui.WARNING ? new Pane(this, Pane.TINTED, Ui.RADIUS_BUTTON, tints()[AMBER])
            : bright ? new Pane(this, Pane.MAIN, Ui.RADIUS_BUTTON, null)
            : insideCard && style == Ui.SECONDARY ? insideButton()
            : new Pane(this, Pane.CARD, Ui.RADIUS_BUTTON, null));
    }

    public ImageView square(LinearLayout row, String icon, String title, int size, Runnable action) {
        int radius = size > 50 ? Ui.RADIUS_BUTTON : Ui.RADIUS_SMALL;
        ImageView view = image(icon, size > 50 ? 26 : 24, ui.text());
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        view.setContentDescription(title);
        view.setTooltipText(title);
        view.setScaleType(ImageView.ScaleType.CENTER);
        view.setBackground(new Pane(this, Pane.CARD, radius, null));
        press(view, radius, action);
        row.addView(view, new LinearLayout.LayoutParams(dp(size), dp(size)));
        return view;
    }

    /** The bright button with a square one beside it. */
    public LinearLayout pair(LinearLayout parent, String text, Runnable action, String icon, String title, Runnable other) {
        LinearLayout row = new LinearLayout(app);
        row.setClipChildren(false);
        row.setBaselineAligned(false);
        parent.addView(row, Ui.wide(gap(parent, 12)));
        Button main = main(row, text, action);
        LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(0, -1, 1);
        main.setLayoutParams(wide);
        ImageView side = square(row, icon, title, 56, other);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(56), -1);
        place.setMarginStart(dp(12));
        side.setMinimumHeight(dp(54));
        side.setLayoutParams(place);
        return row;
    }

    /** Touch, focus and the light of a finger. A pane sinks below it and springs back. */
    public void press(View view, int radius, Runnable action) {
        view.setFilterTouchesWhenObscured(true);
        view.setMinimumHeight(Math.max(view.getMinimumHeight(), dp(48)));
        view.setMinimumWidth(Math.max(view.getMinimumWidth(), dp(48)));
        view.setFocusable(true);
        if (!(view instanceof Button) && !(view instanceof android.widget.CompoundButton)) Ui.asButton(view);
        view.setOnClickListener(v -> {
            Ui.haptic(v, false);
            action.run();
        });
        view.setForeground(new RippleDrawable(ColorStateList.valueOf(dark ? 0x2636F1B0 : 0x18059669), null, ui.box(Color.WHITE, 0, radius)));
        if (!Ui.motion()) {
            view.setStateListAnimator(null);
            return;
        }
        StateListAnimator states = new StateListAnimator();
        for (boolean down : new boolean[]{true, false}) {
            float value = down ? .965f : 1;
            ObjectAnimator move = ObjectAnimator.ofPropertyValuesHolder(view,
                PropertyValuesHolder.ofFloat(View.SCALE_X, value), PropertyValuesHolder.ofFloat(View.SCALE_Y, value));
            move.setInterpolator(down ? EASE : new android.view.animation.OvershootInterpolator(1.15f));
            move.setDuration(down ? 70 : 165);
            states.addState(down ? new int[]{android.R.attr.state_pressed} : new int[0], move);
        }
        view.setStateListAnimator(states);
    }

    /** Rows come in one after another, only at the first opening of a page. */
    public void appear(View view) {
        if (!stagger || !firstVisit || !Ui.motion() || order > 4) return;
        view.setAlpha(.4f);
        view.setTranslationY(dp(6));
        view.animate().alpha(1).translationY(0).setInterpolator(EASE).setDuration(170).setStartDelay(18L * order++).start();
    }

    // ---- More, only for those who ask ----

    /** A small "more" and the place below it. */
    public LinearLayout details(LinearLayout parent, boolean open) {
        return details(parent, open, Lang.t("details"), Lang.t("details_hide"));
    }

    public LinearLayout details(LinearLayout parent, boolean open, String showText, String hideText) {
        LinearLayout more = new LinearLayout(app);
        more.setOrientation(LinearLayout.VERTICAL);
        more.setClipChildren(false);
        more.setTag(parent == page ? page : null);
        Button[] button = new Button[1];
        button[0] = quiet(parent, showText, () -> {
            boolean show = more.getVisibility() != View.VISIBLE;
            more.setVisibility(show ? View.VISIBLE : View.GONE);
            turn(button[0], show, showText, hideText);
            if (!show || !Ui.motion()) return;
            more.setAlpha(0);
            more.setTranslationY(-dp(8));
            more.animate().alpha(1).translationY(0).setInterpolator(EASE).setDuration(190).start();
        });
        turn(button[0], open, showText, hideText);
        more.setVisibility(open ? View.VISIBLE : View.GONE);
        parent.addView(more, Ui.wide(0));
        return more;
    }

    private void turn(Button button, boolean open, String showText, String hideText) {
        String label = open ? hideText : showText;
        button.setText(label);
        Drawable arrow = line("down", 18, ui.muted());
        if (open) arrow = new Turned(arrow, dp(18));
        arrow.setBounds(0, 0, dp(18), dp(18));
        button.setCompoundDrawablePadding(dp(6));
        // Beside the words and not at the far edge of the button.
        android.text.SpannableStringBuilder text = new android.text.SpannableStringBuilder(label).append("  ");
        int at = text.length();
        text.append("\u2009");
        text.setSpan(new android.text.style.ImageSpan(arrow, android.text.style.ImageSpan.ALIGN_BASELINE), at, at + 1, 0);
        button.setText(text);
        button.setContentDescription(label);
    }

    // ---- Fields ----

    /** A field in glass with a sign before it and a cross after it. Nothing typed is saved or learned by the system. */
    public final class Field {
        public final EditText edit = new EditText(app);
        public final ImageView icon, clear;
        final LinearLayout row = new LinearLayout(app);

        public Field(LinearLayout parent, String sign, String name, String example, boolean lines) {
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(16), dp(8), dp(8), dp(8));
            row.setMinimumHeight(dp(lines ? 68 : 56));
            row.setBackground(new Pane(Parts.this, Pane.FIELD, Ui.RADIUS_CARD, null));
            parent.addView(row, Ui.wide(gap(parent, 12)));
            icon = image(sign, 24, tints()[GREEN][2]);
            row.addView(icon, new LinearLayout.LayoutParams(dp(24), dp(24)));
            edit.setBackground(null);
            edit.setHint(example);
            edit.setContentDescription(name);
            edit.setTextSize(17);
            edit.setTextColor(ui.text());
            edit.setHintTextColor(dark ? 0xFF8FA39F : 0xFF5B736B);
            edit.setPadding(dp(12), dp(8), dp(8), dp(8));
            edit.setMinimumHeight(dp(48));
            edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | (lines
                ? InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD : InputType.TYPE_TEXT_VARIATION_URI));
            // A link or an address runs from left to right also in a language that does not, and stands where a text begins.
            edit.setTextDirection(View.TEXT_DIRECTION_LTR);
            edit.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            if (lines) {
                edit.setMaxLines(6);
                edit.setTextSize(17);
                // One letter alone in a second line looks like a mistake in the example, so it gets a little smaller first.
                edit.addOnLayoutChangeListener((view, l, t, r, b, oldL, oldT, oldR, oldB) -> {
                    float room = r - l - edit.getPaddingLeft() - edit.getPaddingRight(), need = edit.getPaint().measureText(example), full = 17 * app.getResources().getDisplayMetrics().scaledDensity;
                    if (r - l != oldR - oldL && need > room && room / need > .8f)
                        edit.post(() -> edit.setTextSize(android.util.TypedValue.COMPLEX_UNIT_PX, Math.max(full * .8f, edit.getTextSize() * room / need * .99f)));
                });
                edit.setTypeface(Typeface.DEFAULT); // the kind of the field above brings a wide one
            } else {
                edit.setSingleLine(true);
            }
            Ui.guard(edit);
            if (!lines) ui.done(edit);
            row.addView(edit, Ui.share());
            clear = image("close", 16, ui.text());
            clear.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
            clear.setContentDescription(Lang.t("field_clear"));
            clear.setScaleType(ImageView.ScaleType.CENTER);
            clear.setBackground(new Inset(dark ? 0x40A9C6C0 : 0x260B5A41, dp(9)));
            press(clear, 24, () -> edit.setText(""));
            row.addView(clear, new LinearLayout.LayoutParams(dp(48), dp(48)));
            clear.setVisibility(View.INVISIBLE);
            edit.addTextChangedListener(new TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
                @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                    clear.setVisibility(s.length() == 0 ? View.INVISIBLE : View.VISIBLE);
                }
                @Override public void afterTextChanged(android.text.Editable text) { }
            });
        }

        public String text() { return Lang.latin(edit.getText().toString().trim()); }

        /** While the field is empty, the place of the cross has a sign that takes what was copied. */
        public void paste(Runnable action) {
            ImageView sign = image("paste", 24, tints()[GREEN][2]);
            sign.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
            sign.setContentDescription(Lang.t("tile_paste"));
            sign.setTooltipText(Lang.t("tile_paste"));
            sign.setScaleType(ImageView.ScaleType.CENTER);
            press(sign, 24, action);
            row.addView(sign, new LinearLayout.LayoutParams(dp(48), dp(48)));
            Runnable turn = () -> {
                boolean empty = edit.length() == 0;
                sign.setVisibility(empty ? View.VISIBLE : View.GONE);
                clear.setVisibility(empty ? View.GONE : View.VISIBLE);
            };
            turn.run();
            edit.addTextChangedListener(new TextWatcher() {
                @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
                @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
                @Override public void afterTextChanged(android.text.Editable text) { turn.run(); }
            });
        }

        /** The lower form above a list. */
        public void search() {
            edit.setTextDirection(View.TEXT_DIRECTION_LOCALE); // names in the language of the person
            row.setMinimumHeight(dp(52));
            row.setPadding(dp(16), dp(4), dp(8), dp(4));
            edit.setTextSize(17);
        }

        public void password() {
            edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
            edit.setTypeface(Typeface.DEFAULT);
        }
    }

    /** Small answers that flow into as many lines as they need. */
    public Flow chips(LinearLayout parent) {
        Flow flow = new Flow(app, dp(8));
        parent.addView(flow, Ui.wide(gap(parent, 12)));
        return flow;
    }

    public TextView chip(Flow flow, Drawable sign, String text, boolean chosen, Runnable action) {
        TextView chip = plain(text, 16, 500, ui.text());
        chip.setGravity(Gravity.CENTER_VERTICAL);
        chip.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        chip.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        chip.setPaddingRelative(dp(sign == null ? 16 : 12), dp(8), dp(16), dp(8));
        chip.setMinHeight(dp(48));
        if (sign != null) {
            sign.setBounds(0, 0, dp(24), dp(24));
            chip.setCompoundDrawablesRelative(sign, null, null, null);
            chip.setCompoundDrawablePadding(dp(8));
        }
        chip.setBackground(new Pane(this, chosen ? Pane.CHOSEN : Pane.CARD, Ui.RADIUS_BUTTON, null));
        chip.setSelected(chosen);
        press(chip, Ui.RADIUS_BUTTON, action);
        button(chip);
        flow.addView(chip);
        return chip;
    }

    // ---- Work and its end ----

    /** Work in progress: inside a card it is flat with no nested frame; standalone it sits in its own card. */
    public TextView busy(LinearLayout parent, String text, Runnable cancel) {
        if (parent.getTag() == CARD) {
            LinearLayout row = new LinearLayout(app);
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setMinimumHeight(dp(54));
            row.setPadding(0, dp(8), 0, dp(4));
            Ring ring = new Ring(this);
            row.addView(ring, new LinearLayout.LayoutParams(dp(44), dp(44)));
            TextView words = words(row, text, 16, 600, ui.text());
            words.setLineSpacing(0, 1.15f);
            words.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
            words.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
            words.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            LinearLayout.LayoutParams place = Ui.share();
            place.setMarginStart(dp(12));
            words.setLayoutParams(place);
            words.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            if (cancel != null) iconButton(row, "close", Lang.t("cancel"), cancel);
            parent.addView(row, Ui.wide(gap(parent, 8)));
            return words;
        }
        LinearLayout box = card(parent);
        box.setPadding(dp(16), dp(16), dp(16), dp(cancel != null ? 8 : 16));
        Ring ring = new Ring(this);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(72), dp(72));
        place.gravity = Gravity.CENTER_HORIZONTAL;
        box.addView(ring, place);
        TextView words = words(box, text, 17, 600, ui.text());
        words.setGravity(Gravity.CENTER_HORIZONTAL);
        words.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        words.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        words.setLineSpacing(0, 1.15f);
        words.setPadding(0, dp(12), 0, dp(4));
        words.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (cancel != null) quiet(box, Lang.t("cancel"), cancel);
        return words;
    }

    /** What came out: a compact tinted card with an icon tile, title and sentence (no large decorative picture). */
    public LinearLayout result(LinearLayout parent, String picture, String title, String text) {
        LinearLayout box = card(parent);
        boolean warm = picture.equals("blocked");
        box.setBackground(new Pane(this, warm ? Pane.WARM : Pane.FRESH, Ui.RADIUS_CARD, null));
        LinearLayout headRow = new LinearLayout(app);
        headRow.setGravity(Gravity.CENTER_VERTICAL);
        tile(headRow, warm ? "warned" : "check", warm ? AMBER : GREEN, large() ? 36 : TILE);
        TextView head = plain(title, 20, 700, ui.text());
        head.setGravity(Gravity.START);
        head.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        head.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        head.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        head.setLineSpacing(0, 1.1f);
        Ui.heading(head);
        head.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        LinearLayout.LayoutParams lp = Ui.share();
        lp.setMarginStart(dp(12));
        headRow.addView(head, lp);
        box.addView(headRow, Ui.wide(0));
        if (!text.isEmpty()) lead(box, text, false);
        return box;
    }

    static int blend(int a, int b, float part) {
        int result = 0;
        for (int shift = 0; shift < 32; shift += 8)
            result |= Math.round((a >>> shift & 255) * (1 - part) + (b >>> shift & 255) * part) << shift;
        return result;
    }

    // ---- How it is drawn ----

    /** The glass, the bright button and the tiles. The light always comes from the top. */
    public static final class Pane extends Drawable {
        public static final int CARD = 0, MAIN = 1, PROMO = 2, TILE = 3, CHOSEN = 4, FIELD = 5, TINTED = 6, WARM = 7, FRESH = 8, LIT = 9, SELECTED = 10;
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG), glow = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF box = new RectF();
        private final Path wave = new Path(), shape = new Path();
        private final int kind;
        private final boolean dark;
        private final float radius, line, unit;
        private final int[] colours;
        private Shader base, light, gloss, edge, tide;
        private boolean pressed;

        public Pane(Parts parts, int kind, float radius, int[] colours) { this(parts.ui, kind, radius, colours); }

        Pane(Ui ui, int kind, float radius, int[] colours) {
            this.kind = kind;
            this.colours = colours;
            dark = ui.dark;
            unit = ui.dp(100) / 100f;
            this.radius = radius * unit;
            line = Math.max(1, unit * .9f);
        }

        @Override public boolean isStateful() { return true; }
        @Override protected boolean onStateChange(int[] state) {
            boolean now = false;
            for (int s : state) now |= s == android.R.attr.state_pressed;
            if (now == pressed) return false;
            pressed = now;
            invalidateSelf();
            return true;
        }

        @Override protected void onBoundsChange(Rect b) {
            box.set(b);
            box.inset(line / 2, line / 2);
            if (b.isEmpty()) return;
            Shader.TileMode clamp = Shader.TileMode.CLAMP;
            float w = b.width(), h = b.height();
            int top, bottom, rim, foot, shadow;
            float blur = 15 * unit, fall = 7 * unit;
            switch (kind) {
                case MAIN:
                    top = dark ? 0xFF4BF0AE : 0xFF0C8D63; bottom = dark ? 0xFF12C97E : 0xFF06704E; rim = dark ? 0xE6E9FFF7 : 0x59FFFFFF; foot = dark ? 0x9917E79A : 0x40044F37;
                    shadow = dark ? 0xA60FD08A : 0x6606704E; blur = 22 * unit; fall = 6 * unit; break;
                case PROMO:
                    top = 0xFF076345; bottom = 0xFF05422E; rim = 0xD97BFFD0; foot = 0xE636F1B0;
                    shadow = dark ? 0x8010B981 : 0x5906704E; blur = 20 * unit; break;
                case CHOSEN:
                    top = dark ? 0xFF0E5F46 : 0xFFDFF3EA; bottom = dark ? 0xFF07382B : 0xFFF0F9F5; rim = dark ? 0xE67BFFD0 : 0xFF08805A;
                    foot = dark ? 0xB336F1B0 : 0xFF08805A; shadow = dark ? 0x5910B981 : 0x2606704E; break;
                case SELECTED:      // the one row that is on, bright from far away
                    top = dark ? 0xFF006642 : 0xFFDFF3EA; bottom = dark ? 0xFF00452C : 0xFFCFEBDE; rim = dark ? 0xE3E3FFF6 : 0xFF08805A; foot = dark ? 0xB215FFC1 : 0xFF08805A;
                    shadow = dark ? 0x7300E699 : 0x3306704E; break;
                case TILE: case TINTED:
                    top = colours[0]; bottom = colours[1]; rim = blend(colours[2], 0x00FFFFFF & colours[2], .55f); foot = blend(colours[2], 0x00FFFFFF & colours[2], .85f);
                    shadow = dark ? 0x59000000 : 0x120A2624; blur = 6 * unit; fall = 2 * unit; break;
                case WARM:
                    top = dark ? 0xFF16211F : 0xFFFFFBF1; bottom = dark ? 0xFF0B1316 : 0xFFFFFFFF; rim = dark ? 0xA6B9E8DE : 0x99F0B95A;
                    foot = dark ? 0x5936B08A : 0x66F0C67A; shadow = dark ? 0x99000000 : 0x26B0761A; break;
                case LIT:
                    top = dark ? 0xFF0E3A2E : 0xFFEFF8F4; bottom = dark ? 0xFF07211C : 0xFFFFFFFF; rim = dark ? 0xFF9BFFDA : 0x9908805A;
                    foot = dark ? 0xE636F1B0 : 0x6608805A; shadow = dark ? 0x9912C97E : 0x4006704E; blur = 24 * unit; fall = 0; break;
                case FRESH:
                    top = dark ? 0xFF122925 : 0xFFF4FAFB; bottom = dark ? 0xFF0A1518 : 0xFFFFFFFF; rim = dark ? 0xCC8BEFD0 : 0x40406A72;
                    foot = dark ? 0x7336F1B0 : 0x4D406A72; shadow = dark ? 0x99000000 : 0x2E0A2624; break;
                default:
                    boolean field = kind == FIELD;
                    top = dark ? field ? 0xFF0F1A1C : 0xFF14221F : 0xFFFFFFFF; bottom = dark ? field ? 0xFF0B1417 : 0xFF0C1518 : 0xFFFFFFFF;
                    rim = dark ? field ? 0xB36FC9BD : 0x8CB9EAE0 : field ? 0xFF718A88 : 0x240C2C2A; foot = dark ? field ? 0x8036D3A5 : 0x3372C4B4 : field ? 0xFF718A88 : 0x380C2C2A;
                    shadow = dark ? 0x80000000 : 0x290A2624;
            }
            glow.setColor(kind == MAIN ? bottom : bottom | 0xFF000000);
            glow.setShadowLayer(blur, 0, fall, shadow);
            base = new LinearGradient(0, b.top, 0, b.bottom, top, bottom, clamp);
            edge = new LinearGradient(0, b.top, 0, b.bottom, new int[]{rim, blend(rim, foot, .75f) & (kind == MAIN ? 0x66FFFFFF : 0xFFFFFFFF), foot},
                new float[]{0, Math.min(.9f, 26 * unit / h), 1}, clamp);
            float half = Math.min(h * .62f, 90 * unit);
            int shine = kind == MAIN ? 0x33FFFFFF : kind == TILE ? 0x24FFFFFF : dark || kind == PROMO ? 0x12DFFFF5 : 0x80FFFFFF;
            gloss = new LinearGradient(0, b.top, 0, b.top + half, shine, shine & 0xFFFFFF, clamp);
            int spot = kind == WARM ? dark ? 0x2EF59E0B : 0x52FFC862 : kind == FRESH ? dark ? 0x2E12C97E : 0x3D8FD0E0 : kind == PROMO ? 0x2624E79E
                : kind == CARD || kind == FIELD ? dark ? 0x1C2FD3AE : 0 : 0;
            light = spot == 0 || w < 90 * unit ? null
                : kind == WARM || kind == FRESH ? new RadialGradient(b.exactCenterX(), b.top + 104 * unit, Math.max(1, w * .62f), new int[]{spot, spot & 0xFFFFFF | 0x1C000000, spot & 0xFFFFFF}, new float[]{0, .55f, 1}, clamp)
                : kind == PROMO ? new RadialGradient(b.left + w * .72f, b.top + h * .5f, Math.max(1, w * .5f), spot, spot & 0xFFFFFF, clamp)
                : new RadialGradient(b.left + w * .16f, b.top - h * .1f, Math.max(1, w * .72f), spot, spot & 0xFFFFFF, clamp);
            if (kind == PROMO) {
                shape.reset();
                shape.addRoundRect(box, radius, radius, Path.Direction.CW);
                wave.reset();
                wave.moveTo(b.left, b.bottom - h * .04f);
                wave.cubicTo(b.left + w * .34f, b.bottom - h * .02f, b.left + w * .5f, b.bottom - h * .42f, b.right, b.bottom - h * .34f);
                wave.lineTo(b.right, b.bottom);
                wave.lineTo(b.left, b.bottom);
                wave.close();
                wave.op(shape, Path.Op.INTERSECT);
                tide = new LinearGradient(0, b.bottom - h * .42f, 0, b.bottom, 0x381CE79B, 0x051CE79B, clamp);
            }
        }

        @Override public void draw(Canvas canvas) {
            if (box.isEmpty()) return;
            // The bright side of this card lies behind the picture, which stands on the other side in Arabic and Persian.
            boolean mirrored = kind == PROMO && getLayoutDirection() == View.LAYOUT_DIRECTION_RTL;
            if (mirrored) {
                canvas.save();
                canvas.scale(-1, 1, box.centerX(), 0);
            }
            paint(canvas);
            if (mirrored) canvas.restore();
        }

        private void paint(Canvas canvas) {
            if (!pressed) canvas.drawRoundRect(box, radius, radius, glow);
            brush.setStyle(Paint.Style.FILL);
            if (base != null) {
                brush.setShader(base);
                canvas.drawRoundRect(box, radius, radius, brush);
            }
            if (light != null) {
                brush.setShader(light);
                canvas.drawRoundRect(box, radius, radius, brush);
            }
            if (gloss != null) {
                brush.setShader(gloss);
                canvas.drawRoundRect(box, radius, radius, brush);
            }
            if (tide != null) {
                brush.setShader(tide);
                canvas.drawPath(wave, brush);
            }
            brush.setShader(null);
            if (pressed) {
                brush.setColor(dark ? 0x16FFFFFF : 0x0C053D2B);
                canvas.drawRoundRect(box, radius, radius, brush);
                brush.setColor(0xFF000000);
            }
            brush.setStyle(Paint.Style.STROKE);
            brush.setStrokeWidth(kind == CHOSEN ? line * 1.6f : line);
            brush.setShader(edge);
            canvas.drawRoundRect(box, radius, radius, brush);
        }

        @Override public void getOutline(android.graphics.Outline outline) { outline.setRoundRect(getBounds(), radius); }
        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /**
     * The night or the morning behind every page: two ribbons of light that fall away softly and never show a border. It belongs
     * to the window and not to a page, so it stays still while pages move, scroll or shrink behind a sheet.
     */
    public static final class Backdrop extends Drawable {
        private static final int COARSE = 4;    // the soft light needs no more points than every fourth
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG | Paint.DITHER_FLAG);
        private final Path upper = new Path(), lower = new Path();
        private final RectF place = new RectF();
        private final boolean dark, rtl;
        private final float unit;
        private final int ground;
        // Pages with the bar of tabs and those without it take turns, so both pictures are kept.
        private final java.util.LinkedHashMap<String, android.graphics.Bitmap> drawn = new java.util.LinkedHashMap<>();
        private android.graphics.Bitmap light;
        private Shader spark, shore;
        private int from, to;
        private boolean plain, dirty;
        private float[] firstCurve, secondCurve;
        private float wideCached, hCached;
        private boolean lowCached;

        public Backdrop(Ui ui) {
            dark = ui.dark;
            rtl = ui.rtl();
            ground = ui.background();
            unit = ui.dp(100) / 100f;
        }

        /** The part of the window that a page has, without the bars of the system and the tabs. */
        public void frame(int top, int bottom) {
            if (top == from && bottom == to) return;
            from = top;
            to = bottom;
            paint();
        }

        /** Only the colour, below a scene that brings a light of its own. */
        public void plain(boolean on) {
            if (plain == on) return;
            plain = on;
            invalidateSelf();
        }

        private static int with(int alpha, int color) { return alpha << 24 | color & 0xFFFFFF; }

        /** The height of a curve above every column, or a place far below where it has ended. */
        private static float[] heights(float[] p, int columns) {
            float[] result = new float[columns];
            java.util.Arrays.fill(result, Float.MAX_VALUE);
            for (int i = 0; i <= columns * 3; i++) {
                float t = i / (columns * 3f), s = 1 - t, a = s * s * s, b = 3 * s * s * t, c = 3 * s * t * t, d = t * t * t;
                int x = Math.round((a * p[0] + b * p[2] + c * p[4] + d * p[6]) / COARSE);
                if (x >= 0 && x < columns) result[x] = (a * p[1] + b * p[3] + c * p[5] + d * p[7]) / COARSE;
            }
            return result;
        }

        private static float fade(float value) {
            float v = Math.max(0, Math.min(1, value));
            return v * v * (3 - 2 * v);
        }

        @Override protected void onBoundsChange(Rect b) { paint(); }

        private void paint() {
            Rect b = getBounds();
            if (b.isEmpty()) return;
            float w = b.width(), h = to > from ? to - from : b.height(), top = 34 * unit, wide = Math.min(w, 460 * unit), left = w - wide;
            float[] first = {w + 20 * unit, top, left + wide * .88f, top + 6 * unit, left + wide * .76f, top + 44 * unit, left + wide * .62f, top + 104 * unit};
            float[] second = {-20 * unit, h - 34 * unit, w * .18f, h - 108 * unit, w * .4f, h - 66 * unit, w * .78f, h - 122 * unit};
            upper.reset();
            upper.moveTo(first[0], first[1]);
            upper.cubicTo(first[2], first[3], first[4], first[5], first[6], first[7]);
            lower.reset();
            boolean low = h < 520 * unit;   // in landscape the lower ribbon would lie behind the words
            if (!low) {
                lower.moveTo(second[0], second[1]);
                lower.cubicTo(second[2], second[3], second[4], second[5], second[6], second[7]);
            }
            int bright = dark ? 0x36F1B0 : 0x3BDDA4;
            Shader.TileMode clamp = Shader.TileMode.CLAMP;
            spark = new LinearGradient(left + wide * .62f, 0, w, 0, new int[]{with(0, bright), with(0x99, bright), with(dark ? 0xB3 : 0x99, bright), with(0x40, bright)}, new float[]{0, .4f, .72f, 1}, clamp);
            shore = new LinearGradient(0, 0, w * .78f, 0, new int[]{with(0x40, bright), with(dark ? 0x8C : 0x99, bright), with(dark ? 0x59 : 0x73, bright), with(0, bright)}, new float[]{0, .35f, .7f, 1}, clamp);

            place.set(b);
            firstCurve = first;
            secondCurve = second;
            wideCached = wide;
            hCached = h;
            lowCached = low;
            String form = b.width() + " " + b.height() + " " + from + " " + to;
            light = drawn.get(form);
            dirty = light == null;
            invalidateSelf();
        }

        private void renderBitmap() {
            Rect b = getBounds();
            if (b.isEmpty() || firstCurve == null) return;
            String form = b.width() + " " + b.height() + " " + from + " " + to;
            light = drawn.get(form);
            if (light != null) {
                dirty = false;
                return;
            }
            float w = b.width();
            int columns = Math.max(1, Math.round(w / COARSE)), rows = Math.max(1, Math.round(b.height() / (float) COARSE));
            float shift = to > from ? from / (float) COARSE : 0;
            int[] points = new int[columns * rows];
            float[] over = heights(firstCurve, columns), under = heights(secondCurve, columns);
            float ground = unit / COARSE, far = wideCached / COARSE;
            float cx = columns * .98f, cy = 96 * ground, rad = far * .95f, radSq = rad * rad, invRad = 1f / rad;
            float invFoldY = 1f / (34 * ground), invTideY = 1f / (38 * ground);
            float maxDown = 240 * ground, maxUp = 266 * ground;
            float hazeScale = dark ? .2f : .24f, foldScale = dark ? .34f : .3f, tideScale = dark ? .24f : .26f;
            float[] foldX = new float[columns], tideX = new float[columns];
            for (int x = 0; x < columns; x++) {
                foldX[x] = fade((x - columns + far * .38f) / (far * .3f)) * foldScale;
                tideX[x] = lowCached ? 0 : fade((columns * .78f - x) / (columns * .4f)) * tideScale;
            }
            float r0 = dark ? 8 : 244, g0 = dark ? 12 : 247, b0 = dark ? 18 : 248;
            float dr = (dark ? 18 : 146) - r0, dg = (dark ? 186 : 210) - g0, db = (dark ? 132 : 220) - b0;
            int seed = 7;
            for (int line = 0; line < rows; line++) {
                float y = line - shift, dy = y - cy, dySq = dy * dy;
                int rowOff = line * columns;
                for (int x = 0; x < columns; x++) {
                    float haze = 0;
                    if (dySq < radSq) {
                        float dx = cx - x, dSq = dx * dx + dySq;
                        if (dSq < radSq) haze = fade(1 - (float) Math.sqrt(dSq) * invRad) * hazeScale;
                    }
                    float fx = foldX[x], tx = tideX[x];
                    float down = y - over[x], up = y - under[x];
                    float fold = fx == 0 || down < 0 || down > maxDown ? 0 : fade(down * .5f) * (float) Math.exp(-down * invFoldY) * fx;
                    float tide = tx == 0 || up < 0 || up > maxUp ? 0 : fade(up * .5f) * (float) Math.exp(-up * invTideY) * tx;
                    float all = haze + fold + tide;
                    if (all > 1f) all = 1f;
                    seed ^= seed << 13; seed ^= seed >>> 17; seed ^= seed << 5;
                    float dust = ((seed & 0xFFFF) * (1f / 65536f)) - .5f; // without it large even areas show steps
                    int r = Math.round(r0 + dr * all + dust);
                    int g = Math.round(g0 + dg * all + dust);
                    int bl = Math.round(b0 + db * all + dust);
                    points[rowOff + x] = 0xFF000000 | (r < 0 ? 0 : r > 255 ? 255 : r) << 16
                        | (g < 0 ? 0 : g > 255 ? 255 : g) << 8 | (bl < 0 ? 0 : bl > 255 ? 255 : bl);
                }
            }
            light = android.graphics.Bitmap.createBitmap(points, columns, rows, android.graphics.Bitmap.Config.ARGB_8888);
            if (drawn.size() > 2) drawn.remove(drawn.keySet().iterator().next());
            drawn.put(form, light);
            dirty = false;
        }

        private void edge(Canvas canvas, Path path, Shader shader) {
            brush.setShader(shader);
            brush.setStyle(Paint.Style.STROKE);
            for (int i = 3; i >= 0; i--) {
                brush.setStrokeWidth((1.3f + i * 2.4f) * unit);
                brush.setAlpha(i == 0 ? 255 : 46 - i * 10);
                canvas.drawPath(path, brush);
            }
            brush.setAlpha(255);
        }

        @Override public void draw(Canvas canvas) {
            brush.setShader(null);
            brush.setStyle(Paint.Style.FILL);
            if (plain) {
                brush.setColor(ground);
                canvas.drawRect(getBounds(), brush);
                return;
            }
            if (dirty || light == null) renderBitmap();
            if (light == null) {
                brush.setColor(ground);
                canvas.drawRect(getBounds(), brush);
                return;
            }
            canvas.save();
            if (rtl) canvas.scale(-1, 1, place.centerX(), 0); // the ribbon above stays away from the headline
            canvas.drawBitmap(light, null, place, brush);
            canvas.translate(place.left, place.top + (to > from ? from : 0));
            edge(canvas, upper, spark);
            edge(canvas, lower, shore);
            canvas.restore();
        }

        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.OPAQUE; }
    }

    /** A sign in a ball of glass with its own light around it. */
    private static final class Orb extends Drawable {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Drawable sign;
        private final int[] colours;
        private final boolean dark;
        private final float unit;
        private final int side;
        private Shader halo, body, bottomGlow, rim;
        private float cx, cy, radius, outer;

        Orb(Parts parts, Drawable sign, int[] colours, int sideDp) {
            this.sign = sign;
            this.colours = colours;
            dark = parts.dark;
            unit = parts.dp(100) / 100f;
            side = Math.round(sideDp * unit);
        }

        @Override protected void onBoundsChange(Rect b) {
            if (b.isEmpty()) return;
            cx = b.exactCenterX();
            cy = b.exactCenterY();
            radius = Math.min(b.width(), b.height()) * .34f;
            outer = radius * 1.48f;
            Shader.TileMode clamp = Shader.TileMode.CLAMP;
            int light = colours[2] & 0xFFFFFF, edge = dark ? light : blend(colours[0], colours[2], .35f) & 0xFFFFFF;
            halo = new RadialGradient(cx, cy, outer, new int[]{(dark ? 0x6B000000 : 0x40000000) | edge, (dark ? 0x4D000000 : 0x33000000) | edge, edge}, new float[]{0, .62f, 1}, clamp);
            int middle = dark ? colours[0] : blend(colours[0], 0xFFFFFFFF, .35f), deep = dark ? blend(colours[1], 0xFF05090D, .35f) : blend(colours[0], colours[2], .12f);
            body = new RadialGradient(cx - radius * .3f, cy - radius * .55f, radius * 1.9f, new int[]{dark ? blend(middle, 0xFFFFFFFF, .22f) : 0xFFFFFFFF, middle, deep}, new float[]{0, .4f, 1}, clamp);
            bottomGlow = new RadialGradient(cx, cy + radius * .95f, radius * 1.05f, (dark ? 0x80000000 : 0x59000000) | edge, edge, clamp);
            rim = new LinearGradient(0, cy - radius, 0, cy + radius, new int[]{dark ? 0xF2FFFFFF : 0xFFFFFFFF, (dark ? 0x66000000 : 0x99000000) | edge, 0xFF000000 | edge}, null, clamp);
            int half = Math.round(radius * .5f);
            sign.setBounds(Math.round(cx) - half, Math.round(cy) - half, Math.round(cx) + half, Math.round(cy) + half);
        }

        @Override public void draw(Canvas canvas) {
            if (radius <= 0 || halo == null) return;
            brush.setStyle(Paint.Style.FILL);
            brush.setShader(halo);
            canvas.drawCircle(cx, cy, outer, brush);
            brush.setShader(body);
            canvas.drawCircle(cx, cy, radius, brush);
            brush.setShader(bottomGlow);
            canvas.drawCircle(cx, cy, radius, brush);
            brush.setStyle(Paint.Style.STROKE);
            brush.setStrokeWidth(1.6f * unit);
            brush.setShader(rim);
            canvas.drawCircle(cx, cy, radius, brush);
            brush.setStrokeCap(Paint.Cap.ROUND);
            brush.setStrokeWidth(3f * unit);
            brush.setShader(null);
            brush.setColor(dark ? 0x80FFFFFF : 0xD9FFFFFF);
            canvas.drawArc(cx - radius * .84f, cy - radius * .84f, cx + radius * .84f, cy + radius * .84f, 196, 46, false, brush);
            brush.setAlpha(255);
            sign.draw(canvas);
        }

        @Override public int getIntrinsicWidth() { return side; }
        @Override public int getIntrinsicHeight() { return side; }
        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** A QR code of rounded points that gathers from its middle. */
    static final class QrView extends View {
        private final boolean[][] code;
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path ink = new Path();
        private Path settled;
        private int settledSide;
        private final float[] radii = new float[8];
        private final float unit;
        private ValueAnimator grow;
        private float grown = 1;

        QrView(Parts parts, boolean[][] code) {
            super(parts.app);
            this.code = code;
            unit = parts.dp(100) / 100f;
            if (!parts.first || !Ui.motion()) return;
            grown = 0;
            grow = ValueAnimator.ofFloat(0, 1);
            grow.setDuration(240);
            grow.addUpdateListener(a -> {
                grown = (Float) a.getAnimatedValue();
                invalidate();
            });
            grow.start();
        }

        @Override protected void onDetachedFromWindow() {
            if (grow != null) {
                grow.cancel();
                grow = null;
            }
            super.onDetachedFromWindow();
        }

        private boolean dark(int y, int x) { return y >= 0 && x >= 0 && y < code.length && x < code.length && code[y][x]; }

        private boolean finder(int y, int x) {
            int last = code.length - 8;
            return y < 8 && x < 8 || y < 8 && x >= last || y >= last && x < 8;
        }

        private void eye(Canvas canvas, float x, float y, float m) {
            brush.setColor(0xFF062A20);
            canvas.drawRoundRect(x, y, x + 7 * m, y + 7 * m, .5f * m, .5f * m, brush);
            brush.setColor(0xFFFFFFFF);
            canvas.drawRoundRect(x + m, y + m, x + 6 * m, y + 6 * m, .25f * m, .25f * m, brush);
            brush.setColor(0xFF0A8D62);
            canvas.drawRoundRect(x + 2 * m, y + 2 * m, x + 5 * m, y + 5 * m, .5f * m, .5f * m, brush);
        }

        @Override protected void onDraw(Canvas canvas) {
            int n = code.length;
            float side = Math.min(getWidth(), getHeight()), m = side / (n + 8), from = 4 * m, middle = n / 2f, far = middle * 1.42f;
            brush.setColor(0xFFFFFFFF);
            canvas.drawRoundRect(0, 0, side, side, 20 * unit, 20 * unit, brush);
            brush.setColor(0xFF062A20);
            if (grown >= 1f) {
                int key = Math.round(side);
                if (settled == null || settledSide != key) {
                    settled = new Path();
                    settledSide = key;
                    float half = m * .5f, r = m * .34f;
                    for (int y = 0; y < n; y++) for (int x = 0; x < n; x++) {
                        if (!code[y][x] || finder(y, x)) continue;
                        float cx = from + (x + .5f) * m, cy = from + (y + .5f) * m;
                        boolean left = dark(y, x - 1) && !finder(y, x - 1), right = dark(y, x + 1) && !finder(y, x + 1);
                        boolean up = dark(y - 1, x) && !finder(y - 1, x), down = dark(y + 1, x) && !finder(y + 1, x);
                        float a = left || up ? 0 : r, b = right || up ? 0 : r, c = right || down ? 0 : r, d = left || down ? 0 : r;
                        radii[0] = radii[1] = a;
                        radii[2] = radii[3] = b;
                        radii[4] = radii[5] = c;
                        radii[6] = radii[7] = d;
                        settled.addRoundRect(cx - half - (left ? .8f : 0), cy - half - (up ? .8f : 0), cx + half + (right ? .8f : 0), cy + half + (down ? .8f : 0), radii, Path.Direction.CW);
                    }
                }
                canvas.drawPath(settled, brush);
            } else {
                for (int y = 0; y < n; y++) for (int x = 0; x < n; x++) {
                    if (!code[y][x] || finder(y, x)) continue;
                    float wait = (float) Math.hypot(y - middle, x - middle) / far * .52f, size = EASE.getInterpolation(Math.max(0, Math.min(1, (grown - wait) / .475f)));
                    if (size <= 0) continue;
                    float cx = from + (x + .5f) * m, cy = from + (y + .5f) * m, half = m / 2 * size * .92f, r = size < 1 ? half : m * .34f;
                    canvas.drawRoundRect(cx - half, cy - half, cx + half, cy + half, r, r, brush);
                }
            }
            eye(canvas, from, from, m);
            eye(canvas, from + (n - 7) * m, from, m);
            eye(canvas, from, from + (n - 7) * m, m);
        }
    }

    /** A drawable with a size of its own, so that an ImageView neither guesses nor stretches it. */
    private static class Sized extends Drawable {
        final Drawable inner;
        private final int size;

        Sized(Drawable inner, int size) {
            this.inner = inner;
            this.size = size;
        }

        @Override protected void onBoundsChange(Rect b) { inner.setBounds(b); }
        @Override public boolean onLayoutDirectionChanged(int direction) { return inner.setLayoutDirection(direction); }
        @Override public boolean isAutoMirrored() { return inner.isAutoMirrored(); }
        @Override public void setAutoMirrored(boolean mirrored) { inner.setAutoMirrored(mirrored); }
        @Override public void draw(Canvas canvas) { inner.draw(canvas); }
        @Override public int getIntrinsicWidth() { return size; }
        @Override public int getIntrinsicHeight() { return size; }
        @Override public void setAlpha(int value) { inner.setAlpha(value); }
        @Override public void setColorFilter(ColorFilter filter) { inner.setColorFilter(filter); }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    private static final class Turned extends Sized {
        Turned(Drawable inner, int size) { super(inner, size); }
        @Override public void draw(Canvas canvas) {
            canvas.save();
            canvas.rotate(180, getBounds().exactCenterX(), getBounds().exactCenterY());
            super.draw(canvas);
            canvas.restore();
        }
    }

    /** A round light behind a small sign whose place for the finger is larger. */
    private static final class Inset extends Drawable {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final int margin;
        Inset(int color, int margin) {
            brush.setColor(color);
            this.margin = margin;
        }
        @Override public void draw(Canvas canvas) {
            Rect b = getBounds();
            canvas.drawCircle(b.exactCenterX(), b.exactCenterY(), Math.min(b.width(), b.height()) / 2f - margin, brush);
        }
        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** The round tick of a chosen answer. */
    public static final class Mark extends Drawable {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path tick = new Path();
        private final int disc, line;
        private float progress = 1f;
        private ValueAnimator drawAnim;

        public Mark(Parts parts) { this(parts, false); }

        /** White on the bright glass of a chosen row, green on all other panes. */
        public Mark(Parts parts, boolean white) {
            disc = white ? 0xFFFFFFFF : parts.dark ? 0xFF36F1B0 : 0xFF059669;
            line = white ? parts.dark ? 0xFF006442 : 0xFF047552 : parts.dark ? 0xFF03150F : 0xFFFFFFFF;
        }

        public void play(View host) {
            if (drawAnim != null) {
                drawAnim.cancel();
                drawAnim = null;
            }
            if (!Ui.motion()) {
                progress = 1f;
                invalidateSelf();
                return;
            }
            progress = 0f;
            drawAnim = ValueAnimator.ofFloat(0f, 1f);
            drawAnim.setDuration(200);
            drawAnim.setInterpolator(EASE);
            drawAnim.addUpdateListener(a -> {
                progress = (Float) a.getAnimatedValue();
                invalidateSelf();
            });
            if (host != null) {
                host.addOnAttachStateChangeListener(new View.OnAttachStateChangeListener() {
                    @Override public void onViewAttachedToWindow(View v) { }
                    @Override public void onViewDetachedFromWindow(View v) {
                        v.removeOnAttachStateChangeListener(this);
                        if (drawAnim != null) {
                            drawAnim.cancel();
                            drawAnim = null;
                        }
                    }
                });
            }
            drawAnim.start();
        }

        @Override public void draw(Canvas canvas) {
            Rect b = getBounds();
            float r = Math.min(b.width(), b.height()) / 2f, x = b.exactCenterX(), y = b.exactCenterY();
            float discScale = progress >= 1f ? 1f : (.86f + .14f * Math.min(1f, progress * 2f));
            brush.setStyle(Paint.Style.FILL);
            brush.setColor(disc);
            canvas.drawCircle(x, y, r * discScale, brush);
            float x0 = x - r * .42f, y0 = y + r * .02f;
            float x1 = x - r * .1f, y1 = y + r * .34f;
            float x2 = x + r * .44f, y2 = y - r * .3f;
            tick.reset();
            if (progress <= 0f) return;
            tick.moveTo(x0, y0);
            if (progress <= .42f) {
                float part = progress / .42f;
                tick.lineTo(x0 + (x1 - x0) * part, y0 + (y1 - y0) * part);
            } else {
                tick.lineTo(x1, y1);
                float part = Math.min(1f, (progress - .42f) / .58f);
                tick.lineTo(x1 + (x2 - x1) * part, y1 + (y2 - y1) * part);
            }
            brush.setStyle(Paint.Style.STROKE);
            brush.setStrokeWidth(r * .2f);
            brush.setStrokeCap(Paint.Cap.ROUND);
            brush.setStrokeJoin(Paint.Join.ROUND);
            brush.setColor(line);
            canvas.drawPath(tick, brush);
        }
        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** The switch. Its row speaks for it, so it is only light. */
    public static final class Toggle extends View {
        boolean on;
        private float place;
        private final boolean dark;
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private ValueAnimator move;
        private Shader shine;

        Toggle(Parts parts, boolean on) {
            super(parts.app);
            this.on = on;
            dark = parts.dark;
            place = on ? 1 : 0;
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        public void set(boolean value) {
            if (on == value) return;
            on = value;
            if (move != null) move.cancel();
            if (!Ui.motion()) {
                place = on ? 1 : 0;
                invalidate();
                return;
            }
            move = ValueAnimator.ofFloat(place, on ? 1 : 0);
            move.setDuration(180);
            move.setInterpolator(EASE);
            move.addUpdateListener(a -> {
                place = (Float) a.getAnimatedValue();
                invalidate();
            });
            move.start();
        }

        @Override protected void onDetachedFromWindow() {
            if (move != null) {
                move.cancel();
                move = null;
            }
            super.onDetachedFromWindow();
        }

        @Override protected void onDraw(Canvas canvas) {
            float h = getHeight(), w = getWidth(), r = h / 2;
            brush.setStyle(Paint.Style.FILL);
            brush.setColor(blend(dark ? 0xFF5A6F72 : 0xFF708780, dark ? 0xFF0E9465 : 0xFF08805A, place));
            canvas.drawRoundRect(0, 0, w, h, r, r, brush);
            if (shine == null) shine = new LinearGradient(0, 0, 0, h * .62f, 0x20FFFFFF, 0x00FFFFFF, Shader.TileMode.CLAMP);
            brush.setShader(shine); // the light has the shape of the track, so nothing of it lies outside
            brush.setAlpha(Math.round(255 * place));
            canvas.drawRoundRect(0, 0, w, h, r, r, brush);
            brush.setShader(null);
            float x = r + (w - h) * (getLayoutDirection() == LAYOUT_DIRECTION_RTL ? 1 - place : place);
            float pulse = 1f + .08f * (float) Math.sin(place * Math.PI);
            float kr = r * .78f;
            float rx = kr * pulse;
            brush.setColor(0x33000000);
            canvas.drawRoundRect(x - rx, r + h * .04f - r * .8f, x + rx, r + h * .04f + r * .8f, r * .8f, r * .8f, brush);
            brush.setColor(blend(dark ? 0xFFECF4F2 : 0xFFFFFFFF, 0xFFFFFFFF, place));
            canvas.drawRoundRect(x - rx, r - kr, x + rx, r + kr, kr, kr, brush);
        }
    }

    /** A ring of light that goes round while the page works. It stands still in the background and without animations. */
    public static final class Ring extends View {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF box = new RectF();
        private final boolean dark;
        private final float unit;
        private float turn;
        private ValueAnimator spin;
        private Shader sweep, dome;

        public Ring(Parts parts) {
            super(parts.app);
            dark = parts.dark;
            unit = parts.dp(100) / 100f;
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
            sweep = new SweepGradient(w / 2f, h / 2f, new int[]{0x0036F1B0, 0x3336F1B0, dark ? 0xFF36F1B0 : 0xFF0FB57B, 0x0036F1B0}, new float[]{0, .25f, .74f, .7401f});
            dome = new RadialGradient(w * .4f, h * .3f, w * .55f, dark ? new int[]{0xFF2C4541, 0xFF121F20, 0xFF0B1417} : new int[]{0xFFFFFFFF, 0xFFE9FBF3, 0xFFD3F3E5}, null, Shader.TileMode.CLAMP);
        }

        private void run(boolean on) {
            if (spin != null) spin.cancel();
            spin = null;
            if (!on || !Ui.motion()) return;
            spin = ValueAnimator.ofFloat(0, 360);
            spin.setDuration(1400);
            spin.setInterpolator(new LinearInterpolator());
            spin.setRepeatCount(ValueAnimator.INFINITE);
            spin.addUpdateListener(a -> {
                turn = (Float) a.getAnimatedValue();
                invalidate();
            });
            spin.start();
        }

        @Override protected void onAttachedToWindow() { super.onAttachedToWindow(); run(isShown() && getWindowVisibility() == VISIBLE); }
        @Override protected void onDetachedFromWindow() { run(false); super.onDetachedFromWindow(); }
        @Override public void onVisibilityAggregated(boolean isVisible) { super.onVisibilityAggregated(isVisible); run(isVisible); }

        @Override protected void onDraw(Canvas canvas) {
            float c = getWidth() / 2f, r = c - 12 * unit;
            brush.setStyle(Paint.Style.FILL);
            brush.setShader(dome);
            canvas.drawCircle(c, c, r - 9 * unit, brush);
            brush.setShader(null);
            brush.setStyle(Paint.Style.STROKE);
            brush.setStrokeWidth(1.2f * unit);
            brush.setColor(dark ? 0x40BFEFE3 : 0x59199A6E);
            canvas.drawCircle(c, c, r, brush);
            canvas.drawCircle(c, c, r - 9 * unit, brush);
            box.set(c - r, c - r, c + r, c + r);
            canvas.save();
            canvas.rotate(turn, c, c);
            brush.setShader(sweep);
            brush.setStrokeCap(Paint.Cap.BUTT);
            for (int i = 4; i >= 0; i--) {
                brush.setStrokeWidth((6 + i * 4) * unit);
                brush.setAlpha(i == 0 ? 255 : 44 - i * 8);
                canvas.drawArc(box, 4, 262, false, brush);
            }
            brush.setAlpha(255);
            brush.setShader(null);
            brush.setStyle(Paint.Style.FILL);
            double end = Math.toRadians(266);
            float x = (float) (c + r * Math.cos(end)), y = (float) (c + r * Math.sin(end));
            for (int i = 4; i >= 0; i--) {
                brush.setColor(i == 0 ? 0xFFFFFFFF : (30 << 24) | 0x9FFFDC);
                canvas.drawCircle(x, y, (4.2f + i * 1.9f) * unit, brush);
            }
            canvas.restore();
        }
    }

    /**
     * A picture that settles softly into place once when shown, then stays calm at rest so cheap phones do no idle work.
     */
    private static final class Floating extends ImageView {
        private final int height;
        private float offset;
        private boolean settled;
        private ValueAnimator drift;

        Floating(Context context, int height) {
            super(context);
            this.height = height;
        }

        private void run(boolean on) {
            if (drift != null) {
                drift.cancel();
                drift = null;
            }
            if (!on || settled || !Ui.motion()) {
                offset = 0;
                invalidate();
                return;
            }
            settled = true;
            offset = height;
            drift = ValueAnimator.ofFloat(height, 0);
            drift.setDuration(200);
            drift.setInterpolator(EASE);
            drift.addUpdateListener(a -> {
                offset = (Float) a.getAnimatedValue();
                invalidate();
            });
            drift.start();
        }

        @Override protected void onAttachedToWindow() { super.onAttachedToWindow(); run(getWindowVisibility() == VISIBLE); }
        @Override protected void onDetachedFromWindow() {
            if (drift != null) {
                drift.cancel();
                drift = null;
            }
            offset = 0;
            super.onDetachedFromWindow();
        }
        @Override protected void onWindowVisibilityChanged(int visibility) { super.onWindowVisibilityChanged(visibility); run(visibility == VISIBLE); }

        @Override protected void onDraw(Canvas canvas) {
            if (offset == 0) {
                super.onDraw(canvas);
                return;
            }
            canvas.save();
            canvas.translate(0, offset);
            super.onDraw(canvas);
            canvas.restore();
        }
    }

    /** Children beside each other, and a new line when there is no more room. */
    public static final class Flow extends ViewGroup {
        private final int gap;

        Flow(Context context, int gap) {
            super(context);
            this.gap = gap;
            setClipChildren(false);
        }

        private int place(int width, boolean put) {
            int x = 0, y = 0, tall = 0;
            boolean rtl = getLayoutDirection() == LAYOUT_DIRECTION_RTL;
            for (int i = 0; i < getChildCount(); i++) {
                View child = getChildAt(i);
                int w = child.getMeasuredWidth(), h = child.getMeasuredHeight();
                if (x > 0 && x + w > width) {
                    x = 0;
                    y += tall + gap;
                    tall = 0;
                }
                int left = rtl ? width - x - w : x;
                if (put) child.layout(left, y, left + w, y + h);
                x += w + gap;
                tall = Math.max(tall, h);
            }
            return y + tall;
        }

        @Override protected void onMeasure(int wide, int high) {
            boolean line = MeasureSpec.getMode(wide) == MeasureSpec.UNSPECIFIED; // inside something that is moved sideways
            int width = line ? 0 : MeasureSpec.getSize(wide);
            for (int i = 0; i < getChildCount(); i++) {
                View child = getChildAt(i);
                child.measure(MeasureSpec.makeMeasureSpec(width, line ? MeasureSpec.UNSPECIFIED : MeasureSpec.AT_MOST), MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED));
                if (line) width += child.getMeasuredWidth() + (i > 0 ? gap : 0);
            }
            setMeasuredDimension(width, place(width, false));
        }

        @Override protected void onLayout(boolean changed, int l, int t, int r, int b) { place(r - l, true); }
    }
}
