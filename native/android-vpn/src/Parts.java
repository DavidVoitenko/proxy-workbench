// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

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

/**
 * What every page outside of the main one is made of: the sign of the app, one headline, a picture, panes of
 * smoked glass with coloured icons, one bright button. A page says what it shows, and this class how it looks.
 */
final class Parts {
    static final int GREEN = 0, BLUE = 1, PURPLE = 2, PINK = 3, AZURE = 4, AMBER = 5, RED = 6;
    /** Top and bottom of a tile and its icon, on the dark page and on the light one. */
    private static final int[][] DARK = {{0xFF12594A, 0xFF072A26, 0xFF4BF0AE}, {0xFF174A66, 0xFF0B2435, 0xFF8FDCFF},
        {0xFF44305F, 0xFF20162F, 0xFFD5B8FF}, {0xFF5E2B50, 0xFF2C1428, 0xFFFFB3E6}, {0xFF1C4F8C, 0xFF0D2647, 0xFFA5D2FF},
        {0xFF66481C, 0xFF2E210E, 0xFFFFCB6B}, {0xFF66302E, 0xFF2E1514, 0xFFFFA59A}};
    private static final int[][] LIGHT = {{0xFFC9F8E1, 0xFFE6FCF2, 0xFF04694A}, {0xFFCFEDFF, 0xFFEAF7FF, 0xFF0A6595},
        {0xFFE7DAFF, 0xFFF5EFFF, 0xFF6A33BD}, {0xFFFFDBF2, 0xFFFFF0F9, 0xFFA02A7C}, {0xFFD6E7FF, 0xFFEDF4FF, 0xFF1C57AE},
        {0xFFFFE7B8, 0xFFFFF5DF, 0xFF865006}, {0xFFFFDAD6, 0xFFFFEFED, 0xFFA82D2D}};
    static final PathInterpolator EASE = new PathInterpolator(.22f, 1, .36f, 1);
    private static int drawn;       // the page that has already come in

    final MainActivity app;
    final Ui ui;
    final LinearLayout page;
    final boolean dark, first;
    private final float scale;
    private int order;

    /** Called at the start of build(). */
    Parts(Screen screen) {
        app = screen.app;
        ui = screen.ui;
        page = screen.page;
        dark = ui.dark;
        scale = app.getResources().getConfiguration().fontScale;
        first = drawn != System.identityHashCode(screen);
        drawn = System.identityHashCode(screen);
        page.setClipChildren(false);
        page.setClipToPadding(false);
    }

    int dp(float value) { return Math.round(value * app.getResources().getDisplayMetrics().density); }

    boolean large() { return scale > 1.35f; }
    boolean narrow() { return app.getResources().getConfiguration().screenWidthDp < 350; }
    boolean flat() { return app.getResources().getConfiguration().orientation == Configuration.ORIENTATION_LANDSCAPE; }

    // ---- The top of a page ----

    /** The bar with the way back, the sign of the app and the headline. The message line of the shell stays below. */
    TextView head(String title, boolean centred, boolean back) {
        View window = (View) page.getParent();
        boolean sheet = window != null && window.getParent() instanceof Sheet;
        int from = sheet ? 1 : 0;       // the grip of a sheet
        while (page.getChildCount() > from + 1) page.removeViewAt(from);
        if (!sheet && window instanceof ScrollView) window.setBackground(new Backdrop(this));

        LinearLayout bar = new LinearLayout(app);
        bar.setGravity(Gravity.CENTER_VERTICAL);
        bar.setClipChildren(false);
        page.addView(bar, from, Ui.wide(0));
        View side = back ? square(bar, "back", Lang.t("back"), 48, app::onBackPressed) : new View(app);
        if (!back) bar.addView(side, new LinearLayout.LayoutParams(0, dp(48)));
        LinearLayout sign = new LinearLayout(app);
        sign.setGravity(Gravity.CENTER);
        bar.addView(sign, new LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1));
        ImageView layers = new ImageView(app);
        layers.setImageDrawable(ui.icon("layers", 30, ui.emerald()));
        layers.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        sign.addView(layers, new LinearLayout.LayoutParams(dp(30), dp(30)));
        TextView name = words(sign, "Workbench", 21 / Math.max(1, scale / 1.3f), 700, ui.text());
        name.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        name.setSingleLine(true);
        LinearLayout.LayoutParams beside = new LinearLayout.LayoutParams(-2, -2);
        beside.setMarginStart(dp(9));
        name.setLayoutParams(beside);
        if (back) bar.addView(new View(app), new LinearLayout.LayoutParams(dp(48), dp(48)));

        TextView head = headline(title, narrow() ? 28 : 32);
        head.setGravity(centred ? Gravity.CENTER_HORIZONTAL : Gravity.START);
        head.setPadding(dp(4), dp(18), dp(4), dp(centred ? 6 : 10));
        page.addView(head, from + 1, Ui.wide(0));
        return head;
    }

    private TextView headline(String text, float size) {
        TextView view = plain(text, size / Math.max(1, scale / 1.35f), 700, ui.text());
        view.setLetterSpacing(-.018f);
        view.setLineSpacing(0, 1.04f);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_FULL);
        view.setAccessibilityHeading(true);
        return view;
    }

    /** A headline further down, such as the one of a result. */
    TextView headline(LinearLayout parent, String text, float size) {
        TextView view = headline(text, narrow() ? size - 2 : size);
        view.setGravity(Gravity.CENTER_HORIZONTAL);
        view.setPadding(0, dp(6), 0, dp(4));
        parent.addView(view, Ui.wide(0));
        return view;
    }

    /** A picture made of light. It has no edge, so it lies on any pane, and it floats a little while it is seen. */
    ImageView art(LinearLayout parent, String name, int height) {
        ImageView view = new Floating(app, dp(3));
        view.setImageDrawable(app.getDrawable(id("art_" + name)));
        view.setScaleType(ImageView.ScaleType.FIT_CENTER);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-1, dp(flat() ? Math.min(height, 130) : height));
        place.topMargin = dp(8);
        place.bottomMargin = dp(8);
        parent.addView(view, place);
        return view;
    }

    /** At most two short sentences under the headline or the picture. */
    TextView lead(LinearLayout parent, String text, boolean centred) {
        TextView view = words(parent, text, 18, 400, dark ? 0xFFC9D8D5 : 0xFF3B544D);
        view.setLineSpacing(0, 1.16f);
        view.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        view.setGravity(centred ? Gravity.CENTER_HORIZONTAL : Gravity.START);
        view.setPadding(dp(centred ? 10 : 4), dp(2), dp(centred ? 10 : 4), dp(14));
        return view;
    }

    // ---- Words ----

    private TextView plain(String text, float size, int weight, int color) {
        TextView view = new TextView(app);
        view.setText(text);
        view.setTextSize(size);
        view.setTextColor(color);
        view.setIncludeFontPadding(false);
        view.setTypeface(Typeface.create(Typeface.DEFAULT, weight, false));
        return view;
    }

    TextView words(LinearLayout parent, String text, float size, int weight, int color) {
        TextView view = plain(text, size, weight, color);
        view.setLineSpacing(0, 1.08f);
        parent.addView(view, Ui.wide(0));
        return view;
    }

    /** Quiet text, for what is behind "more". */
    TextView note(LinearLayout parent, String text) {
        TextView view = words(parent, text, 16, 400, ui.muted());
        view.setLineSpacing(0, 1.2f);
        view.setPadding(dp(4), dp(5), dp(4), dp(5));
        return view;
    }

    TextView section(LinearLayout parent, String text) {
        TextView view = words(parent, text, 18, 700, dark ? 0xFFD9E6E3 : 0xFF23443A);
        view.setPadding(dp(6), dp(22), dp(6), dp(4));
        view.setAccessibilityHeading(true);
        return view;
    }

    /** One sentence that matters, on its own warm or green glass. */
    TextView hint(LinearLayout parent, String icon, String text, int tint) {
        LinearLayout row = new LinearLayout(app);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setPadding(dp(14), dp(12), dp(16), dp(12));
        int[] colours = tints()[tint];
        row.setBackground(new Pane(this, Pane.TINTED, 20, dark ? new int[]{colours[1], blend(colours[1], 0xFF0A1014, .5f), colours[2]}
            : new int[]{colours[1], 0xFFFFFFFF, colours[2]}));
        parent.addView(row, Ui.wide(dp(12)));
        ImageView sign = image(icon, 24, colours[2]);
        row.addView(sign, new LinearLayout.LayoutParams(dp(26), dp(26)));
        TextView view = words(row, text, 16, 500, ui.text());
        view.setLineSpacing(0, 1.15f);
        view.setPaddingRelative(dp(12), 0, 0, 0);
        view.setLayoutParams(Ui.share());
        view.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        return view;
    }

    // ---- Glass ----

    /** A pane that holds other parts. */
    LinearLayout card(LinearLayout parent) {
        LinearLayout box = new LinearLayout(app);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setClipChildren(false);
        box.setClipToPadding(false);
        box.setPadding(dp(18), dp(16), dp(18), dp(18));
        box.setBackground(new Pane(this, Pane.CARD, 24, null));
        parent.addView(box, Ui.wide(dp(12)));
        appear(box);
        return box;
    }

    /** A pane for rows that belong together. */
    LinearLayout group(LinearLayout parent) {
        LinearLayout box = card(parent);
        box.setPadding(0, dp(4), 0, dp(4));
        return box;
    }

    ImageView tile(LinearLayout row, String icon, int tint, int size) {
        ImageView view = image(icon, size * 3 / 5, tints()[tint][2]);
        view.setScaleType(ImageView.ScaleType.CENTER);
        view.setBackground(new Pane(this, Pane.TILE, size * .31f, tints()[tint]));
        row.addView(view, new LinearLayout.LayoutParams(dp(size), dp(size)));
        return view;
    }

    int[][] tints() { return dark ? DARK : LIGHT; }

    ImageView image(String icon, int size, int color) {
        ImageView view = new ImageView(app);
        view.setImageDrawable(line(icon, size, color));
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return view;
    }

    private int id(String name) { return app.getResources().getIdentifier(name, "drawable", app.getPackageName()); }

    Drawable line(String name, int size, int color) {
        Drawable image = app.getDrawable(id("line_" + name)).mutate();
        image.setTint(color);
        image.setBounds(0, 0, dp(size), dp(size));
        if (name.equals("back") || name.equals("next") || name.equals("direct")) image.setAutoMirrored(true);
        return new Sized(image, dp(size));
    }

    /** The sign of a well-known site in its own colours. */
    Drawable brand(String name, int size) { return new Sized(app.getDrawable(id("site_" + name)), dp(size)); }

    // ---- Rows ----

    /** The country of a server as a round flag, or a globe while nobody knows it. */
    View flag(LinearLayout row, String name, int size) {
        ImageView view = tile(row, "globe", GREEN, size);
        view.setBackground(new Pane(this, Pane.TILE, size / 2f, tints()[GREEN]));
        return view;
    }

    /** An empty row of a card or of the page, with the place, the touch and the light of all others. */
    LinearLayout bare(LinearLayout parent, Runnable action) {
        LinearLayout row = new LinearLayout(app);
        row.setGravity(Gravity.CENTER_VERTICAL);
        row.setBaselineAligned(false);
        row.setMinimumHeight(dp(66));
        row.setPadding(dp(narrow() ? 12 : 15), dp(10), dp(narrow() ? 10 : 14), dp(10));
        boolean own = parent == page || parent.getTag() == page;
        if (own) row.setBackground(new Pane(this, Pane.CARD, 22, null));
        else if (parent.getChildCount() > 0) {
            View line = new View(app);
            line.setBackgroundColor(dark ? 0x1AD6FFF2 : 0x1A0B5A41);
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-1, Math.max(1, dp(.8f)));
            place.setMarginStart(dp(18));
            place.setMarginEnd(dp(18));
            parent.addView(line, place);
        }
        if (action != null) press(row, 22, action);
        parent.addView(row, Ui.wide(own ? dp(9) : 0));
        if (own) appear(row);
        return row;
    }

    /** A column of rows that are cards of their own, for lists that grow. */
    LinearLayout column(LinearLayout parent) {
        LinearLayout box = new LinearLayout(app);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setClipChildren(false);
        box.setTag(page);
        parent.addView(box, Ui.wide(0));
        return box;
    }

    /** Title and a quiet line below it, beside the icon. */
    LinearLayout text(LinearLayout row, String title, String hint) {
        LinearLayout text = new LinearLayout(app);
        text.setOrientation(LinearLayout.VERTICAL);
        LinearLayout.LayoutParams place = Ui.share();
        place.setMarginStart(dp(narrow() ? 12 : 16));
        place.setMarginEnd(dp(8));
        row.addView(text, place);
        words(text, title, narrow() ? 18 : 19, 600, ui.text()).setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NORMAL);
        if (!hint.isEmpty()) words(text, hint, 16, 400, ui.muted()).setPadding(0, dp(4), 0, 0);
        return text;
    }

    LinearLayout row(LinearLayout parent, String icon, int tint, String title, String hint, String value, Runnable action) {
        LinearLayout row = bare(parent, action);
        tile(row, icon, tint, narrow() ? 42 : 46);
        LinearLayout text = text(row, title, value.isEmpty() || !large() ? hint : value);
        if (!value.isEmpty() && !large()) {
            TextView now = words(row, value, 17, 400, ui.muted());
            LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(-2, -2);
            place.setMarginEnd(dp(6));
            now.setLayoutParams(place);
            now.setMaxWidth(dp(130));
        }
        arrow(row);
        text.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_AUTO);
        button(row);
        return row;
    }

    LinearLayout row(LinearLayout parent, String icon, int tint, String title, Runnable action) { return row(parent, icon, tint, title, "", "", action); }

    void arrow(LinearLayout row) { row.addView(image("next", 22, ui.ink()), new LinearLayout.LayoutParams(dp(22), dp(22))); }

    /** TalkBack reads the whole row once and calls it a button. */
    private static void button(View row) {
        row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
    }

    interface Turn { /** False when the choice could not be saved, and the switch goes back. */ boolean to(boolean on); }

    /** A row with a switch. The whole row turns it. */
    Toggle toggle(LinearLayout row, boolean on, Turn turn) {
        Toggle toggle = new Toggle(this, on);
        row.addView(toggle, new LinearLayout.LayoutParams(dp(54), dp(32)));
        press(row, 22, () -> {
            boolean wanted = !toggle.on;
            if (turn.to(wanted)) toggle.set(wanted);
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

    /** One of a few big answers. TalkBack reads them as radio buttons. */
    LinearLayout answer(LinearLayout parent, String icon, int tint, String title, String hint, boolean chosen, Runnable action) {
        LinearLayout row = bare(parent, action);
        if (chosen) row.setBackground(new Pane(this, Pane.CHOSEN, 24, null));
        row.setPadding(dp(15), dp(18), dp(14), dp(18));
        tile(row, icon, tint, narrow() || large() ? 48 : 62);
        text(row, title, hint);
        Drawable mark = chosen ? new Mark(this) : null;
        View place = new View(app);
        if (mark != null) place.setBackground(mark);
        else place.setBackground(ui.box(0, dark ? 0x669DB5AF : 0x88527168, 14));
        row.addView(place, new LinearLayout.LayoutParams(dp(28), dp(28)));
        row.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(android.widget.RadioButton.class.getName());
                info.setCheckable(true);
                info.setChecked(chosen);
            }
        });
        return row;
    }

    /** A step that the person does, with its number in the place of an icon. */
    void step(LinearLayout parent, int number, String text) {
        LinearLayout row = bare(parent, null);
        row.setMinimumHeight(dp(58));
        TextView sign = plain(String.valueOf(number), 19, 700, tints()[GREEN][2]);
        sign.setGravity(Gravity.CENTER);
        sign.setBackground(new Pane(this, Pane.TILE, 19, tints()[GREEN]));
        int side = dp(large() ? 46 : 38);
        row.addView(sign, new LinearLayout.LayoutParams(side, side));
        TextView words = words(row, text, 17, 500, ui.text());
        words.setLineSpacing(0, 1.12f);
        LinearLayout.LayoutParams place = Ui.share();
        place.setMarginStart(dp(14));
        words.setLayoutParams(place);
    }

    // ---- Buttons ----

    /** The bright one. A page has exactly one. */
    Button main(LinearLayout parent, String text, Runnable action) {
        Button button = make(parent, text, action);
        button.setTextSize(narrow() ? 19 : 21);
        button.setMinHeight(dp(64));
        button.setMinimumHeight(dp(64));
        button.setTextColor(0xFF03150F);
        button.setBackground(new Pane(this, Pane.MAIN, 24, null));
        button.setLayoutParams(Ui.wide(dp(18)));
        return button;
    }

    /** A second way, on glass. */
    Button second(LinearLayout parent, String text, Runnable action) {
        Button button = make(parent, text, action);
        button.setBackground(new Pane(this, Pane.CARD, 22, null));
        button.setLayoutParams(Ui.wide(dp(12)));
        return button;
    }

    Button danger(LinearLayout parent, String text, Runnable action) {
        Button button = second(parent, text, action);
        button.setTextColor(ui.bad());
        return button;
    }

    /** Only words, for what few people need. */
    Button quiet(LinearLayout parent, String text, Runnable action) {
        Button button = make(parent, text, action);
        button.setTextSize(17);
        button.setMinHeight(dp(52));
        button.setTypeface(Typeface.create(Typeface.DEFAULT, 500, false));
        button.setTextColor(dark ? 0xFFB9CBC7 : 0xFF3F5B53);
        button.setBackground(null);
        button.setLayoutParams(Ui.wide(dp(8)));
        return button;
    }

    private Button make(LinearLayout parent, String text, Runnable action) {
        Button button = new Button(app);
        button.setText(text);
        button.setAllCaps(false);
        button.setTextSize(18);
        button.setTextColor(ui.text());
        button.setTypeface(Typeface.create(Typeface.DEFAULT, 700, false));
        button.setLetterSpacing(0);
        button.setLineSpacing(0, 1.05f);
        button.setGravity(Gravity.CENTER);
        button.setMinHeight(dp(58));
        button.setMinimumHeight(dp(52));
        button.setPadding(dp(16), dp(10), dp(16), dp(10));
        press(button, 24, action);
        parent.addView(button);
        return button;
    }

    /** Lets a button wait for an answer. */
    void enable(Button button, boolean on) {
        button.setEnabled(on);
        button.setAlpha(on ? 1 : .45f);
    }

    ImageView square(LinearLayout row, String icon, String title, int size, Runnable action) {
        ImageView view = image(icon, size > 50 ? 30 : 24, ui.text());
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        view.setContentDescription(title);
        view.setTooltipText(title);
        view.setScaleType(ImageView.ScaleType.CENTER);
        view.setBackground(new Pane(this, Pane.CARD, size > 50 ? 22 : 16, null));
        press(view, size > 50 ? 22 : 16, action);
        row.addView(view, new LinearLayout.LayoutParams(dp(size), dp(size)));
        return view;
    }

    /** The bright button with a square one beside it. */
    LinearLayout pair(LinearLayout parent, String text, Runnable action, String icon, String title, Runnable other) {
        LinearLayout row = new LinearLayout(app);
        row.setClipChildren(false);
        row.setBaselineAligned(false);
        parent.addView(row, Ui.wide(dp(18)));
        Button main = main(row, text, action);
        LinearLayout.LayoutParams wide = new LinearLayout.LayoutParams(0, -1, 1);
        main.setLayoutParams(wide);
        ImageView side = square(row, icon, title, 64, other);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(66), -1);
        place.setMarginStart(dp(12));
        side.setMinimumHeight(dp(64));
        side.setLayoutParams(place);
        return row;
    }

    /** Touch, focus and the light of a finger. A pane sinks below it and springs back. */
    void press(View view, int radius, Runnable action) {
        view.setFilterTouchesWhenObscured(true);
        view.setMinimumHeight(Math.max(view.getMinimumHeight(), dp(48)));
        view.setFocusable(true);
        view.setOnClickListener(v -> action.run());
        view.setForeground(new RippleDrawable(ColorStateList.valueOf(dark ? 0x2636F1B0 : 0x18059669), null, ui.box(Color.WHITE, 0, radius)));
        if (!Ui.motion()) {
            view.setStateListAnimator(null);
            return;
        }
        StateListAnimator states = new StateListAnimator();
        for (boolean down : new boolean[]{true, false}) {
            float value = down ? .97f : 1;
            ObjectAnimator move = ObjectAnimator.ofPropertyValuesHolder(view,
                PropertyValuesHolder.ofFloat(View.SCALE_X, value), PropertyValuesHolder.ofFloat(View.SCALE_Y, value));
            move.setInterpolator(down ? EASE : new android.view.animation.OvershootInterpolator(1.6f));
            move.setDuration(down ? 120 : 320);
            states.addState(down ? new int[]{android.R.attr.state_pressed} : new int[0], move);
        }
        view.setStateListAnimator(states);
    }

    /** Rows come in one after another, once for every page. */
    void appear(View view) {
        if (!first || !Ui.motion() || order > 12) return;
        view.setAlpha(0);
        view.setTranslationY(dp(10));
        view.animate().alpha(1).translationY(0).setInterpolator(EASE).setDuration(260).setStartDelay(25L * order++).start();
    }

    // ---- More, only for those who ask ----

    /** A small "more" and the place below it. */
    LinearLayout details(LinearLayout parent, boolean open) {
        LinearLayout more = new LinearLayout(app);
        more.setOrientation(LinearLayout.VERTICAL);
        more.setClipChildren(false);
        more.setTag(parent == page ? page : null);
        Button[] button = new Button[1];
        button[0] = quiet(parent, Lang.t("details"), () -> {
            boolean show = more.getVisibility() != View.VISIBLE;
            more.setVisibility(show ? View.VISIBLE : View.GONE);
            turn(button[0], show);
            if (!show || !Ui.motion()) return;
            more.setAlpha(0);
            more.setTranslationY(-dp(8));
            more.animate().alpha(1).translationY(0).setInterpolator(EASE).setDuration(220).start();
        });
        turn(button[0], open);
        more.setVisibility(open ? View.VISIBLE : View.GONE);
        parent.addView(more, Ui.wide(0));
        return more;
    }

    private void turn(Button button, boolean open) {
        button.setText(Lang.t(open ? "details_hide" : "details"));
        Drawable arrow = line("down", 18, ui.muted());
        if (open) arrow = new Turned(arrow, dp(18));
        arrow.setBounds(0, 0, dp(18), dp(18));
        button.setCompoundDrawablePadding(dp(6));
        // Beside the words and not at the far edge of the button.
        android.text.SpannableStringBuilder text = new android.text.SpannableStringBuilder(button.getText()).append("  ");
        int at = text.length();
        text.append("\u2009");
        text.setSpan(new android.text.style.ImageSpan(arrow, android.text.style.ImageSpan.ALIGN_BASELINE), at, at + 1, 0);
        button.setText(text);
        button.setContentDescription(Lang.t(open ? "details_hide" : "details"));
    }

    // ---- Fields ----

    /** A field in glass with a sign before it and a cross after it. Nothing typed is saved or learned by the system. */
    final class Field {
        final EditText edit = new EditText(app);
        final ImageView icon;
        final LinearLayout row = new LinearLayout(app);

        Field(LinearLayout parent, String sign, String name, String example, boolean lines) {
            row.setGravity(Gravity.CENTER_VERTICAL);
            row.setPadding(dp(16), dp(8), dp(10), dp(8));
            row.setMinimumHeight(dp(lines ? 96 : 68));
            row.setBackground(new Pane(Parts.this, Pane.FIELD, 22, null));
            parent.addView(row, Ui.wide(dp(12)));
            icon = image(sign, 28, tints()[GREEN][2]);
            row.addView(icon, new LinearLayout.LayoutParams(dp(32), dp(32)));
            edit.setBackground(null);
            edit.setHint(example);
            edit.setContentDescription(name);
            edit.setTextSize(20);
            edit.setTextColor(ui.text());
            edit.setHintTextColor(dark ? 0xFF8FA39F : 0xFF5B736B);
            edit.setPadding(dp(14), dp(8), dp(6), dp(8));
            edit.setMinimumHeight(dp(48));
            edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | (lines
                ? InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD : InputType.TYPE_TEXT_VARIATION_URI));
            if (lines) {
                edit.setMaxLines(6);
                edit.setTextSize(17);
            } else {
                edit.setSingleLine(true);
            }
            Ui.guard(edit);
            row.addView(edit, Ui.share());
            ImageView clear = image("close", 16, ui.text());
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

        String text() { return edit.getText().toString().trim(); }

        void password() {
            edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
            edit.setTypeface(Typeface.DEFAULT);
        }
    }

    /** Small answers that flow into as many lines as they need. */
    Flow chips(LinearLayout parent) {
        Flow flow = new Flow(app, dp(9));
        parent.addView(flow, Ui.wide(dp(12)));
        return flow;
    }

    TextView chip(Flow flow, Drawable sign, String text, boolean chosen, Runnable action) {
        TextView chip = plain(text, 17, 500, ui.text());
        chip.setGravity(Gravity.CENTER_VERTICAL);
        chip.setPaddingRelative(dp(sign == null ? 16 : 12), dp(9), dp(16), dp(9));
        chip.setMinHeight(dp(48));
        if (sign != null) {
            sign.setBounds(0, 0, dp(24), dp(24));
            chip.setCompoundDrawablesRelative(sign, null, null, null);
            chip.setCompoundDrawablePadding(dp(9));
        }
        chip.setBackground(new Pane(this, chosen ? Pane.CHOSEN : Pane.CARD, 24, null));
        chip.setSelected(chosen);
        press(chip, 24, action);
        button(chip);
        flow.addView(chip);
        return chip;
    }

    // ---- Work and its end ----

    /** Work in progress: a ring of light and one line. Returns the line, which TalkBack reads when it changes. */
    TextView busy(LinearLayout parent, String text, Runnable cancel) {
        LinearLayout box = card(parent);
        box.setPadding(dp(18), dp(30), dp(18), dp(14));
        Ring ring = new Ring(this);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(132), dp(132));
        place.gravity = Gravity.CENTER_HORIZONTAL;
        box.addView(ring, place);
        TextView words = words(box, text, 20, 600, ui.text());
        words.setGravity(Gravity.CENTER_HORIZONTAL);
        words.setLineSpacing(0, 1.12f);
        words.setPadding(0, dp(22), 0, dp(10));
        words.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (cancel != null) quiet(box, Lang.t("cancel"), cancel);
        return words;
    }

    /** What came out: a picture, a few words and one sentence. The button that solves it belongs inside. */
    LinearLayout result(LinearLayout parent, String picture, String title, String text) {
        LinearLayout box = card(parent);
        box.setPadding(dp(16), dp(14), dp(16), dp(16));
        boolean warm = picture.equals("blocked");
        box.setBackground(new Pane(this, warm ? Pane.WARM : Pane.FRESH, 26, null));
        art(box, picture, 172);
        TextView head = headline(box, title, 27);
        head.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        if (!text.isEmpty()) lead(box, text, true).setPadding(dp(6), dp(4), dp(6), dp(4));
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
    static final class Pane extends Drawable {
        static final int CARD = 0, MAIN = 1, PROMO = 2, TILE = 3, CHOSEN = 4, FIELD = 5, TINTED = 6, WARM = 7, FRESH = 8;
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG), glow = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF box = new RectF();
        private final Path wave = new Path(), shape = new Path();
        private final int kind;
        private final boolean dark;
        private final float radius, line, unit;
        private final int[] colours;
        private Shader base, light, gloss, edge, tide;
        private boolean pressed;

        Pane(Parts parts, int kind, float radius, int[] colours) {
            this.kind = kind;
            this.colours = colours;
            dark = parts.dark;
            unit = parts.dp(100) / 100f;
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
                    top = 0xFF4BF0AE; bottom = 0xFF12C97E; rim = 0xE6E9FFF7; foot = 0x9917E79A;
                    shadow = dark ? 0xA60FD08A : 0x7310B981; blur = 22 * unit; fall = 6 * unit; break;
                case PROMO:
                    top = 0xFF0B7A55; bottom = 0xFF064A35; rim = 0xD97BFFD0; foot = 0xE636F1B0;
                    shadow = dark ? 0x8010B981 : 0x6610B981; blur = 20 * unit; break;
                case CHOSEN:
                    top = dark ? 0xFF0E5F46 : 0xFFC4F9E0; bottom = dark ? 0xFF07382B : 0xFFE4FDF2; rim = dark ? 0xE67BFFD0 : 0xFF14B981;
                    foot = dark ? 0xB336F1B0 : 0xFF14B981; shadow = dark ? 0x5910B981 : 0x3310B981; break;
                case TILE: case TINTED:
                    top = colours[0]; bottom = colours[1]; rim = blend(colours[2], 0x00FFFFFF & colours[2], .55f); foot = blend(colours[2], 0x00FFFFFF & colours[2], .85f);
                    shadow = dark ? 0x59000000 : 0x140B5A41; blur = 6 * unit; fall = 2 * unit; break;
                case WARM:
                    top = dark ? 0xFF16211F : 0xFFFFFBF1; bottom = dark ? 0xFF0B1316 : 0xFFFFFFFF; rim = dark ? 0xA6B9E8DE : 0x99F0B95A;
                    foot = dark ? 0x5936B08A : 0x66F0C67A; shadow = dark ? 0x99000000 : 0x26B0761A; break;
                case FRESH:
                    top = dark ? 0xFF122925 : 0xFFF1FFF8; bottom = dark ? 0xFF0A1518 : 0xFFFFFFFF; rim = dark ? 0xCC8BEFD0 : 0xCC4BDFAF;
                    foot = dark ? 0x7336F1B0 : 0x994BDFAF; shadow = dark ? 0x99000000 : 0x26107A56; break;
                default:
                    boolean field = kind == FIELD;
                    top = dark ? field ? 0xFF0F1A1C : 0xFF16262A : 0xFFFFFFFF; bottom = dark ? field ? 0xFF0B1417 : 0xFF0C1518 : 0xFFF2FBF7;
                    rim = dark ? field ? 0xB36FC9BD : 0x8CB9EAE0 : field ? 0xFF6FBFA3 : 0x99B4E4D0; foot = dark ? field ? 0x8036D3A5 : 0x3372C4B4 : 0x6693D9BD;
                    shadow = dark ? 0x80000000 : 0x1F107A56;
            }
            glow.setColor(kind == MAIN ? bottom : bottom | 0xFF000000);
            glow.setShadowLayer(blur, 0, fall, shadow);
            base = new LinearGradient(0, b.top, 0, b.bottom, top, bottom, clamp);
            edge = new LinearGradient(0, b.top, 0, b.bottom, new int[]{rim, blend(rim, foot, .75f) & (kind == MAIN ? 0x66FFFFFF : 0xFFFFFFFF), foot},
                new float[]{0, Math.min(.9f, 26 * unit / h), 1}, clamp);
            float half = Math.min(h * .62f, 90 * unit);
            int shine = kind == MAIN ? 0x59FFFFFF : kind == TILE ? 0x24FFFFFF : dark ? 0x12DFFFF5 : 0x80FFFFFF;
            gloss = new LinearGradient(0, b.top, 0, b.top + half, shine, shine & 0xFFFFFF, clamp);
            int spot = kind == WARM ? dark ? 0x5CF59E0B : 0x52FFC862 : kind == FRESH ? dark ? 0x6612C97E : 0x5247E9B0 : kind == PROMO ? 0x8C24E79E
                : kind == CARD || kind == FIELD ? dark ? 0x2E2FD3AE : 0x33A5F3D0 : 0;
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
                tide = new LinearGradient(0, b.bottom - h * .42f, 0, b.bottom, 0xB31CE79B, 0x0A1CE79B, clamp);
            }
        }

        @Override public void draw(Canvas canvas) {
            if (box.isEmpty()) return;
            if (!pressed) canvas.drawRoundRect(box, radius, radius, glow);
            brush.setStyle(Paint.Style.FILL);
            for (Shader shader : new Shader[]{base, light, gloss}) {
                if (shader == null) continue;
                brush.setShader(shader);
                canvas.drawRoundRect(box, radius, radius, brush);
            }
            if (tide != null) {
                brush.setShader(tide);
                canvas.drawPath(wave, brush);
            }
            brush.setShader(null);
            if (pressed) {
                brush.setColor(dark ? 0x33000000 : 0x14053D2B);
                canvas.drawRoundRect(box, radius, radius, brush);
                brush.setColor(0xFF000000);
            }
            brush.setStyle(Paint.Style.STROKE);
            brush.setStrokeWidth(kind == CHOSEN ? line * 1.6f : line);
            brush.setShader(edge);
            canvas.drawRoundRect(box, radius, radius, brush);
        }

        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** The night or the morning behind a page: two ribbons of light that never carry a border. */
    static final class Backdrop extends Drawable {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path upper = new Path(), rim = new Path(), lower = new Path(), foot = new Path();
        private final boolean dark;
        private final float unit;
        private final int ground;
        private Shader haze, ribbon, spark, tide, shore;

        Backdrop(Parts parts) {
            dark = parts.dark;
            unit = parts.dp(100) / 100f;
            ground = parts.dark ? 0xFF080C12 : 0xFFF3FAF6;
        }

        @Override protected void onBoundsChange(Rect b) {
            if (b.isEmpty()) return;
            float w = b.width(), h = b.height();
            Shader.TileMode clamp = Shader.TileMode.CLAMP;
            int green = dark ? 0x12C98A : 0x7BEBC0, bright = dark ? 0x37F5B5 : 0x35D79F;
            haze = new RadialGradient(w * .96f, 118 * unit, w * .85f, (dark ? 0x3D000000 : 0x5C000000) | green, green, clamp);
            float top = 40 * unit, fall = 176 * unit;
            rim.reset();
            rim.moveTo(w, top);
            rim.cubicTo(w * .87f, top + 4 * unit, w * .74f, top + 52 * unit, w * .60f, top + fall * .62f);
            upper.reset();
            upper.moveTo(w, top);
            upper.cubicTo(w * .87f, top + 4 * unit, w * .74f, top + 52 * unit, w * .60f, top + fall * .62f);
            upper.cubicTo(w * .76f, top + fall * .5f, w * .9f, top + fall * .52f, w, top + fall * .74f);
            upper.close();
            ribbon = new LinearGradient(w * .8f, top, w * .9f, top + fall * .72f, (dark ? 0x66000000 : 0x73000000) | green, green, clamp);
            spark = new LinearGradient(w * .60f, 0, w, 0, new int[]{bright, (dark ? 0xA6000000 : 0x8C000000) | bright, (dark ? 0x59000000 : 0x40000000) | bright},
                new float[]{0, .62f, 1}, clamp);
            foot.reset();
            foot.moveTo(0, h - 46 * unit);
            foot.cubicTo(w * .2f, h - 118 * unit, w * .42f, h - 74 * unit, w * .72f, h - 128 * unit);
            lower.reset();
            lower.moveTo(0, h - 46 * unit);
            lower.cubicTo(w * .2f, h - 118 * unit, w * .42f, h - 74 * unit, w * .72f, h - 128 * unit);
            lower.cubicTo(w * .5f, h - 40 * unit, w * .3f, h - 40 * unit, 0, h);
            lower.close();
            tide = new LinearGradient(0, h - 122 * unit, 0, h, (dark ? 0x47000000 : 0x73000000) | green, green, clamp);
            shore = new LinearGradient(0, 0, w * .72f, 0, new int[]{(dark ? 0x40000000 : 0x40000000) | bright, (dark ? 0x80000000 : 0x73000000) | bright, bright}, null, clamp);
        }

        @Override public void draw(Canvas canvas) {
            brush.setShader(null);
            brush.setStyle(Paint.Style.FILL);
            brush.setColor(ground);
            Rect b = getBounds();
            canvas.save();
            canvas.translate(b.left, b.top);
            canvas.drawRect(0, 0, b.width(), b.height(), brush);
            brush.setShader(haze);
            canvas.drawRect(0, 0, b.width(), Math.min(b.height(), 640 * unit), brush);
            brush.setShader(ribbon);
            canvas.drawPath(upper, brush);
            brush.setShader(tide);
            canvas.drawPath(lower, brush);
            brush.setStyle(Paint.Style.STROKE);
            brush.setStrokeCap(Paint.Cap.ROUND);
            for (int i = 0; i < 5; i++) { // the light around the edge, without a blur that a cheap phone cannot draw
                brush.setStrokeWidth((1.4f + i * i * 1.1f) * unit);
                brush.setAlpha(i == 0 ? 255 : 74 - i * 14);
                brush.setShader(spark);
                canvas.drawPath(rim, brush);
                brush.setAlpha(i == 0 ? 190 : 60 - i * 12);
                brush.setShader(shore);
                canvas.drawPath(foot, brush);
            }
            brush.setAlpha(255);
            canvas.restore();
        }

        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.OPAQUE; }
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
    static final class Mark extends Drawable {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path tick = new Path();
        private final boolean dark;
        Mark(Parts parts) { dark = parts.dark; }
        @Override public void draw(Canvas canvas) {
            Rect b = getBounds();
            float r = Math.min(b.width(), b.height()) / 2f, x = b.exactCenterX(), y = b.exactCenterY();
            brush.setStyle(Paint.Style.FILL);
            brush.setColor(dark ? 0xFF36F1B0 : 0xFF059669);
            canvas.drawCircle(x, y, r, brush);
            tick.reset();
            tick.moveTo(x - r * .42f, y + r * .02f);
            tick.lineTo(x - r * .1f, y + r * .34f);
            tick.lineTo(x + r * .44f, y - r * .3f);
            brush.setStyle(Paint.Style.STROKE);
            brush.setStrokeWidth(r * .2f);
            brush.setStrokeCap(Paint.Cap.ROUND);
            brush.setStrokeJoin(Paint.Join.ROUND);
            brush.setColor(dark ? 0xFF03150F : 0xFFFFFFFF);
            canvas.drawPath(tick, brush);
        }
        @Override public void setAlpha(int value) { }
        @Override public void setColorFilter(ColorFilter filter) { }
        @Override public int getOpacity() { return PixelFormat.TRANSLUCENT; }
    }

    /** The switch. Its row speaks for it, so it is only light. */
    static final class Toggle extends View {
        boolean on;
        private float place;
        private final boolean dark;
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private ValueAnimator move;

        Toggle(Parts parts, boolean on) {
            super(parts.app);
            this.on = on;
            dark = parts.dark;
            place = on ? 1 : 0;
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
        }

        void set(boolean value) {
            if (on == value) return;
            on = value;
            if (move != null) move.cancel();
            if (!Ui.motion()) {
                place = on ? 1 : 0;
                invalidate();
                return;
            }
            move = ValueAnimator.ofFloat(place, on ? 1 : 0);
            move.setDuration(220);
            move.setInterpolator(EASE);
            move.addUpdateListener(a -> {
                place = (Float) a.getAnimatedValue();
                invalidate();
            });
            move.start();
        }

        @Override protected void onDraw(Canvas canvas) {
            float h = getHeight(), w = getWidth(), r = h / 2;
            brush.setStyle(Paint.Style.FILL);
            brush.setColor(blend(dark ? 0xFF2A383B : 0xFFC3D5CD, dark ? 0xFF14B97C : 0xFF10B981, place));
            canvas.drawRoundRect(0, 0, w, h, r, r, brush);
            brush.setColor((Math.round(70 * place) << 24) | 0xFFFFFF);
            canvas.drawRoundRect(h * .06f, h * .05f, w - h * .06f, h * .5f, r, r, brush);
            float x = r + (w - h) * (getLayoutDirection() == LAYOUT_DIRECTION_RTL ? 1 - place : place);
            brush.setColor(0x33000000);
            canvas.drawCircle(x, r + h * .04f, r * .8f, brush);
            brush.setColor(blend(dark ? 0xFFC3D2CE : 0xFFFFFFFF, 0xFFFFFFFF, place));
            canvas.drawCircle(x, r, r * .78f, brush);
        }
    }

    /** A ring of light that goes round while the page works. It stands still in the background and without animations. */
    static final class Ring extends View {
        private final Paint brush = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF box = new RectF();
        private final boolean dark;
        private final float unit;
        private float turn;
        private ValueAnimator spin;
        private Shader sweep, dome;

        Ring(Parts parts) {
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

        @Override protected void onAttachedToWindow() { super.onAttachedToWindow(); run(getWindowVisibility() == VISIBLE); }
        @Override protected void onDetachedFromWindow() { run(false); super.onDetachedFromWindow(); }
        @Override protected void onWindowVisibilityChanged(int visibility) { super.onWindowVisibilityChanged(visibility); run(visibility == VISIBLE); }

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

    /** A picture that rises and sinks by a hair, slowly, only while somebody can see it. */
    private static final class Floating extends ImageView {
        private final int height;
        private ObjectAnimator move;

        Floating(Context context, int height) {
            super(context);
            this.height = height;
        }

        private void run(boolean on) {
            if (move != null) move.cancel();
            move = null;
            if (!on || !Ui.motion()) return;
            move = ObjectAnimator.ofFloat(this, View.TRANSLATION_Y, height, -height);
            move.setDuration(2600);
            move.setInterpolator(new android.view.animation.AccelerateDecelerateInterpolator());
            move.setRepeatMode(ValueAnimator.REVERSE);
            move.setRepeatCount(ValueAnimator.INFINITE);
            move.start();
        }

        @Override protected void onAttachedToWindow() { super.onAttachedToWindow(); run(getWindowVisibility() == VISIBLE); }
        @Override protected void onDetachedFromWindow() { run(false); super.onDetachedFromWindow(); }
        @Override protected void onWindowVisibilityChanged(int visibility) { super.onWindowVisibilityChanged(visibility); run(visibility == VISIBLE); }
    }

    /** Children beside each other, and a new line when there is no more room. */
    static final class Flow extends ViewGroup {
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
            int width = MeasureSpec.getSize(wide);
            for (int i = 0; i < getChildCount(); i++)
                getChildAt(i).measure(MeasureSpec.makeMeasureSpec(width, MeasureSpec.AT_MOST), MeasureSpec.makeMeasureSpec(0, MeasureSpec.UNSPECIFIED));
            setMeasuredDimension(width, place(width, false));
        }

        @Override protected void onLayout(boolean changed, int l, int t, int r, int b) { place(r - l, true); }
    }
}
