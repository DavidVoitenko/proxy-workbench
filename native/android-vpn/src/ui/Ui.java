// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ValueAnimator;
import android.app.Activity;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.Drawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.InputType;
import android.text.Layout;
import android.view.Gravity;
import android.view.HapticFeedbackConstants;
import android.view.View;
import android.view.animation.PathInterpolator;
import android.animation.StateListAnimator;
import android.animation.ObjectAnimator;
import android.animation.PropertyValuesHolder;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ProgressBar;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.TextView;
import org.proxyworkbench.vpn.qr.Qr;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Television;

/**
 * Colours and controls that every screen shares. One column, sizes of text in sp and heights that grow,
 * so the largest font and a screen of 320 dp need no second layout.
 */
public final class Ui {
    public static final int PRIMARY = 1, SECONDARY = 2, TONAL = 3, DANGER_OUTLINED = 4, DANGER = 5, WARNING = 6;
    public static final int IDLE = 0, GOOD = 1, WAIT = 2, BAD = 3;
    public static final int RADIUS_CARD = 20, RADIUS_BUTTON = 24, RADIUS_SMALL = 14, RADIUS_TILE = 12;
    public final Activity activity;
    public final boolean dark, tv;

    public Ui(Activity activity) {
        this.activity = activity;
        dark = Theme.dark(activity);
        tv = Remote.tv(activity);
    }

    public int dp(int value) { return Math.round(value * activity.getResources().getDisplayMetrics().density); }

    /** The width that a page has. A television gets a margin, see MainActivity. */
    public int room() { return activity.getResources().getDisplayMetrics().widthPixels - (tv ? 2 * dp(Television.SAFE_X) : 0); }

    public int edge() { return edge(room()); }

    public int edge(int widthPx) {
        int widthDp = Math.round(widthPx / activity.getResources().getDisplayMetrics().density);
        int base = dp(widthDp < 400 ? 16 : 20);
        return Math.max(base, (widthPx - dp(560)) / 2);
    }

    private static final java.util.regex.Pattern NBSP_NUM_UNIT = java.util.regex.Pattern.compile("(\\p{Nd}) ([^\\s]{1,6})(?=\\s|$|[.,;:!?\\u00B7)])");
    private static final java.util.regex.Pattern NBSP_LABEL_NUM = java.util.regex.Pattern.compile("(:|(?<=^|[ \\u00A0])\\p{L}{1,4}) (\\p{Nd})");
    private static final java.util.regex.Pattern NBSP_SHORT_WORD = java.util.regex.Pattern.compile("(^|[ \\u00A0])(\\p{L}{1,2}) (?=\\p{L}|\\p{Nd})");

    /** Language-neutral line-break hygiene: keeps numbers with units, around middle dots, and avoids short orphan last words. */
    public static String tidy(String text) {
        if (text == null || text.isEmpty() || text.indexOf(' ') < 0 || text.contains("://")) return text;
        char[] out = text.toCharArray();
        tidyChars(text, out);
        return new String(out);
    }

    public static CharSequence tidy(CharSequence raw) {
        if (raw == null || raw.length() == 0) return raw;
        if (!(raw instanceof android.text.Spanned)) return tidy(raw.toString());
        String s = raw.toString();
        if (s.indexOf(' ') < 0 || s.contains("://")) return raw;
        char[] out = s.toCharArray();
        if (!tidyChars(s, out)) return raw;
        android.text.SpannableStringBuilder sb = new android.text.SpannableStringBuilder(raw);
        for (int i = 0; i < out.length; i++) {
            if (out[i] != s.charAt(i)) sb.replace(i, i + 1, "\u00A0");
        }
        return sb;
    }

    private static boolean tidyChars(String text, char[] out) {
        boolean changed = false;
        int start = 0, len = text.length();
        while (start <= len) {
            int nl = text.indexOf('\n', start);
            int end = nl < 0 ? len : nl;
            if (end - start > 2 && text.indexOf(' ', start) >= 0 && text.indexOf(' ', start) < end) {
                changed |= tidyLine(out, start, end);
            }
            if (nl < 0) break;
            start = nl + 1;
        }
        return changed;
    }

    private static boolean tidyLine(char[] buf, int start, int end) {
        boolean changed = false;
        String line = new String(buf, start, end - start);
        if (line.contains("://")) return false;

        // 1. Number + unit / short word
        java.util.regex.Matcher m = NBSP_NUM_UNIT.matcher(line);
        while (m.find()) {
            int sp = start + m.start(2) - 1;
            if (buf[sp] == ' ') { buf[sp] = '\u00A0'; changed = true; }
        }
        line = new String(buf, start, end - start);

        // 2. Colon or short label (1-4 letters) + number
        m = NBSP_LABEL_NUM.matcher(line);
        while (m.find()) {
            int sp = start + m.start(2) - 1;
            if (buf[sp] == ' ') { buf[sp] = '\u00A0'; changed = true; }
        }

        // 3. Keep middle dot attached to preceding word so a line never starts with '·'
        for (int i = start + 1; i < end; i++) {
            if (buf[i] == '\u00B7' && buf[i - 1] == ' ') {
                buf[i - 1] = '\u00A0';
                changed = true;
            }
        }

        // 4. Hanging 1-2 letter words (run twice for adjacent short words)
        for (int pass = 0; pass < 2; pass++) {
            line = new String(buf, start, end - start);
            m = NBSP_SHORT_WORD.matcher(line);
            while (m.find()) {
                int sp = start + m.end(2);
                if (sp < end && buf[sp] == ' ') { buf[sp] = '\u00A0'; changed = true; }
            }
        }

        // 5. Avoid single short orphan word on last line (>= 3 space-separated tokens)
        int spaces = 0, lastSp = -1, prevSp = -1;
        for (int i = start; i < end; i++) {
            if (buf[i] == ' ') {
                spaces++;
                prevSp = lastSp;
                lastSp = i;
            }
        }
        if (spaces >= 2 && lastSp > start) {
            int lastLen = end - (lastSp + 1);
            int pairLen = end - (prevSp + 1);
            // A text can come here twice. A last word that has its neighbour already gets no second one, or the whole line would
            // hold together and break after its first word.
            boolean paired = false;
            for (int i = lastSp + 1; i < end; i++) paired |= buf[i] == '\u00A0';
            if (!paired && lastLen > 0 && lastLen <= 6 && pairLen <= 16) {
                buf[lastSp] = '\u00A0';
                changed = true;
            }
        }
        return changed;
    }

    int background() { return dark ? 0xFF080C12 : 0xFFF4F7F8; }
    int surface() { return dark ? 0xFF0C1518 : 0xFFFFFFFF; }
    int border() { return dark ? 0xFF263546 : 0xFFDAE3E4; }
    public int text() { return dark ? 0xFFF9FCFB : 0xFF0A1F1D; }
    public int muted() { return dark ? 0xFFACBEBD : 0xFF4A605E; }
    public int disabled() { return dark ? 0xFF94A3B8 : 0xFF50635D; }
    public int line() { return dark ? 0x12FFFFFF : 0x12041E16; }
    public int accent() { return dark ? 0xFF36F1B0 : 0xFF06704E; }
    int bad() { return dark ? 0xFFFF8DA0 : 0xFFB61C43; }
    int badSurface() { return dark ? 0xFF2D1918 : 0xFFFCEEEE; }
    int badBorder() { return dark ? 0xFF6E3430 : 0xFFEAB7B4; }
    public int warn() { return dark ? 0xFFFAB246 : 0xFF8A5300; }
    int warnSurface() { return dark ? 0xFF2B2213 : 0xFFFEF6E7; }
    int warnBorder() { return dark ? 0xFF5E471F : 0xFFF0D5A0; }
    public int good() { return dark ? 0xFF36F1B0 : 0xFF06704E; }

    public int emerald() { return dark ? 0xFF36F1B0 : 0xFF08805A; }
    /** Words and signs on a filled button. */
    public int onAccent() { return dark ? 0xFF03150F : 0xFFFFFFFF; }
    public int ink() { return dark ? 0xFFD0DBDA : 0xFF344A49; }
    public int amber() { return dark ? 0xFFF59E0B : 0xFF97550A; }
    public int tone(int tone) { return tone == GOOD ? good() : tone == BAD ? bad() : tone == WAIT ? warn() : text(); }

    public GradientDrawable box(int fill, int stroke, int radiusDp) {
        GradientDrawable shape = new GradientDrawable();
        shape.setCornerRadius(dp(radiusDp));
        shape.setColor(fill);
        if (stroke != 0) shape.setStroke(Math.max(1, dp(1)), stroke);
        return shape;
    }

    /** The colours of a state. The words say the same, so nobody has to see colours. */
    void paint(View card, int tone) {
        if (tone == IDLE) { Glass.apply(this, card, Glass.CARD, RADIUS_CARD); return; }
        card.setBackground(tone == GOOD ? box(dark ? 0xFF15271D : 0xFFEDF7F0, dark ? 0xFF28523A : 0xFFBCE0C6, RADIUS_CARD)
            : tone == WAIT ? box(warnSurface(), warnBorder(), RADIUS_CARD) : tone == BAD ? box(badSurface(), badBorder(), RADIUS_CARD)
            : box(surface(), border(), RADIUS_CARD));
    }

    // ---- Places ----

    public static LinearLayout.LayoutParams wide(int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.topMargin = top;
        return params;
    }

    public LinearLayout column(LinearLayout parent) {
        LinearLayout box = new LinearLayout(activity);
        box.setOrientation(LinearLayout.VERTICAL);
        airy(box);
        if (parent != null) parent.addView(box, wide(0));
        return box;
    }

    /** The light of a button or a pane falls on what is around it, so nothing may cut it into a rectangle. */
    static void airy(android.view.ViewGroup box) {
        box.setClipChildren(false);
        box.setClipToPadding(false);
    }

    public LinearLayout card(LinearLayout parent) {
        LinearLayout box = new LinearLayout(activity);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(16), dp(16), dp(16));
        paint(box, IDLE);
        parent.addView(box, wide(dp(12)));
        return box;
    }

    public View divider(LinearLayout parent) {
        View line = new View(activity);
        line.setBackgroundColor(line());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(1)));
        params.topMargin = dp(12);
        params.bottomMargin = dp(12);
        parent.addView(line, params);
        return line;
    }

    // ---- Words ----

    TextView label(LinearLayout parent, String text, int size) {
        TextView view = new TextView(activity);
        view.setTextSize(Television.letters(Math.max(size, 15), tv));
        view.setText(tidy(text));
        view.setTextColor(text());
        view.setLineSpacing(0f, 1.25f);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        // Balanced lines suit a title. A longer text would become a narrow column with an empty half beside it.
        view.setBreakStrategy(text != null && text.length() <= 60 ? Layout.BREAK_STRATEGY_BALANCED : Layout.BREAK_STRATEGY_HIGH_QUALITY);
        // No text alignment here: it would win over every setGravity(CENTER) of a page, as under the signs of the lower bar.
        view.setPadding(0, dp(4), 0, dp(4));
        parent.addView(view, wide(0));
        return view;
    }

    public TextView note(LinearLayout parent, String text) {
        TextView view = label(parent, text, 14);
        view.setTextColor(muted());
        return view;
    }

    public static Typeface weight(int weight) {
        if (android.os.Build.VERSION.SDK_INT >= 28) return Typeface.create(Typeface.DEFAULT, weight, false);
        String family = weight >= 650 ? "sans-serif" : weight >= 500 ? "sans-serif-medium" : "sans-serif";
        return Typeface.create(family, weight >= 650 ? Typeface.BOLD : Typeface.NORMAL);
    }

    public static void heading(View view) {
        if (android.os.Build.VERSION.SDK_INT >= 28) view.setAccessibilityHeading(true);
    }

    public TextView heading(LinearLayout parent, String text, int size) {
        TextView view = label(parent, text, size);
        view.setTypeface(view.getTypeface(), Typeface.BOLD);
        view.setLineSpacing(0f, 1.15f);
        heading(view);
        return view;
    }

    /** A message that TalkBack reads when it appears or changes. */
    public TextView message(LinearLayout parent, String text, int tone) {
        TextView view = label(parent, "", 15);
        view.setPadding(dp(16), dp(12), dp(16), dp(12));
        view.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ((LinearLayout.LayoutParams) view.getLayoutParams()).topMargin = dp(12);
        tell(view, text, tone);
        return view;
    }

    /** Changes a text that is read aloud, once for every new wording. */
    public static void put(TextView view, String text) {
        String clean = !(view instanceof EditText) && view.getTypeface() != Typeface.MONOSPACE ? tidy(text) : text;
        if (!clean.contentEquals(view.getText())) view.setText(clean);
    }

    /** Changes a message. An empty one takes no place. */
    public void tell(TextView view, String text, int tone) {
        view.setVisibility(text.isEmpty() ? View.GONE : View.VISIBLE);
        put(view, text);
        view.setTextColor(tone(tone));
        paint(view, tone);
    }

    // ---- Controls ----

    Button button(LinearLayout parent, String text, Runnable action) {
        Button b = new Button(activity);
        b.setText(tidy(text));
        b.setAllCaps(false);
        b.setFilterTouchesWhenObscured(true);
        sink(b);
        b.setElevation(0f);
        b.setMinHeight(dp(48));
        b.setMinimumHeight(dp(48));
        b.setPadding(dp(16), dp(10), dp(16), dp(10));
        b.setTextSize(16);
        b.setLineSpacing(0f, 1.15f);
        b.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        b.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        b.setGravity(Gravity.CENTER);
        b.setOnClickListener(v -> {
            Object tag = v.getTag();
            boolean strong = tag instanceof Integer && (((Integer) tag) / 2 == PRIMARY || ((Integer) tag) / 2 == DANGER);
            haptic(v, strong);
            action.run();
        });
        parent.addView(b, wide(dp(12)));
        return b;
    }

    public Button button(LinearLayout parent, String text, int style, Runnable action) {
        Button b = button(parent, text, action);
        style(b, style);
        return b;
    }

    /** Colours by style and by whether the button works now. */
    void style(Button b, int style) {
        boolean enabled = b.isEnabled();
        int key = style * 2 + (enabled ? 1 : 0);
        Object tag = b.getTag();
        if (tag instanceof Integer && (Integer) tag == key) return;
        b.setTag(key);
        b.setFocusedByDefault(style == PRIMARY); // of a remote control, see Remote
        int fill, stroke, text, ripple;
        if (!enabled) {
            fill = dark ? 0xFF232933 : 0xFFE8ECF1;
            stroke = dark ? 0xFF323B48 : 0xFFD5DCE6;
            text = disabled();
            ripple = 0;
        } else if (style == PRIMARY) {
            fill = accent();
            stroke = 0;
            text = onAccent();
            ripple = dark ? 0x33000000 : 0x33FFFFFF;
        } else if (style == TONAL) {
            fill = dark ? 0xFF0C2926 : 0xFFE4F4ED;
            stroke = dark ? 0xFF175244 : 0xFFC3E2D5;
            text = dark ? 0xFF68E9BA : 0xFF047552;
            ripple = dark ? 0x2668E9BA : 0x1F047552;
        } else if (style == DANGER_OUTLINED) {
            fill = surface();
            stroke = dark ? 0xFF6E3430 : 0xFFE5B4B0;
            text = bad();
            ripple = dark ? 0x26FF8DA0 : 0x1AB61C43;
        } else if (style == DANGER) {
            fill = bad();
            stroke = 0;
            text = dark ? 0xFF490C1D : 0xFFFFFFFF;
            ripple = dark ? 0x33000000 : 0x33FFFFFF;
        } else if (style == WARNING) {
            fill = dark ? 0xFF2C2211 : 0xFFFEF5E4;
            stroke = dark ? 0xFF664B1A : 0xFFE8C67D;
            text = dark ? 0xFFFFD993 : 0xFF6B3F00;
            ripple = dark ? 0x26FFD993 : 0x1F8A5300;
        } else {
            fill = surface();
            stroke = dark ? 0xFF2B4050 : 0xFFCFDADB;
            text = text();
            ripple = dark ? 0x22FFFFFF : 0x14000000;
        }
        if (enabled && (style == PRIMARY || style == SECONDARY)) {
            Glass.apply(this, b, style == PRIMARY ? Glass.BUTTON : Glass.CARD, RADIUS_BUTTON);
            b.setMinHeight(dp(style == PRIMARY ? (compact() || low() ? 54 : 56) : 48));
            b.setMinimumHeight(dp(style == PRIMARY ? (compact() || low() ? 54 : 56) : 48));
            b.setTextSize(style == PRIMARY ? (compact() ? 17 : 18) : 16);
            b.setForeground(new RippleDrawable(ColorStateList.valueOf(ripple), null, box(Color.WHITE, 0, RADIUS_BUTTON)));
        } else {
            GradientDrawable shape = box(fill, stroke, RADIUS_BUTTON);
            b.setMinHeight(dp(style == PRIMARY ? (compact() || low() ? 54 : 56) : 48));
            b.setMinimumHeight(dp(style == PRIMARY ? (compact() || low() ? 54 : 56) : 48));
            b.setForeground(null);
            b.setElevation(0);
            b.setBackground(enabled ? new RippleDrawable(ColorStateList.valueOf(ripple), shape, null) : shape);
        }
        b.setTextColor(text);
        b.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
    }

    private void sink(View target) {
        if (!motion()) {
            target.setStateListAnimator(null);
            return;
        }
        StateListAnimator states = new StateListAnimator();
        for (boolean down : new boolean[]{true, false}) {
            float value = down ? .965f : 1;
            ObjectAnimator move = ObjectAnimator.ofPropertyValuesHolder(target,
                PropertyValuesHolder.ofFloat(View.SCALE_X, value), PropertyValuesHolder.ofFloat(View.SCALE_Y, value));
            move.setInterpolator(EASE);
            move.setDuration(down ? 70 : 165);
            states.addState(down ? new int[]{android.R.attr.state_pressed} : new int[0], move);
        }
        target.setStateListAnimator(states);
    }

    public static void haptic(View view, boolean strong) {
        if (view != null) view.performHapticFeedback(strong ? HapticFeedbackConstants.VIRTUAL_KEY : HapticFeedbackConstants.CLOCK_TICK);
    }

    public boolean compact() { return activity.getResources().getConfiguration().screenWidthDp <= 355; }
    public boolean low() { return activity.getResources().getConfiguration().screenHeightDp < 700; }
    public boolean large() { return activity.getResources().getConfiguration().fontScale > 1.35f; }

    public TextView type(LinearLayout parent, String value, int size, int weight) {
        TextView text = label(parent, value, size);
        text.setPadding(0,0,0,0);
        text.setIncludeFontPadding(false);
        text.setLineSpacing(0,1.03f);
        text.setTypeface(Ui.weight(weight));
        text.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        if (size >= 24) text.setLetterSpacing(Lang.spacing(-.025f));
        return text;
    }

    /** The height of the bar with the sign of the app, and its place from the top. The sign never moves when the page changes. */
    static final int BAR = 48;
    public int top() { return dp(compact() || low() ? 8 : 12); }

    public void brand(LinearLayout parent) {
        LinearLayout bar = horizontal(parent, 0);
        bar.setMinimumHeight(dp(BAR));
        bar.setGravity(Gravity.CENTER);
        sign(bar);
    }

    void sign(LinearLayout bar) {
        int side = dp(compact() ? 30 : 34);
        bar.addView(image("layers", 34, 0), new LinearLayout.LayoutParams(side, side));
        TextView name = type(bar, "Workbench", compact() ? 21 : 24, 750);
        name.setTextSize((compact() ? 21 : 24) / Math.max(1, activity.getResources().getConfiguration().fontScale / 1.3f));
        name.setSingleLine(true);
        name.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams lp = new LinearLayout.LayoutParams(-2, -2);
        lp.setMarginStart(dp(10));
        name.setLayoutParams(lp);
    }

    public ImageView tile(LinearLayout row, String icon, int size, boolean gold) {
        ImageView image = new ImageView(activity);
        image.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        image.setImageDrawable(new TileIcon(this,icon,size * 3 / 5,gold));
        int inset = dp(size / 5);
        image.setPadding(inset,inset,inset,inset);
        Glass.apply(this,image,gold ? Glass.GOLD : Glass.TILE,RADIUS_TILE);
        row.addView(image, new LinearLayout.LayoutParams(dp(size), dp(size)));
        return image;
    }

    public LinearLayout pane(LinearLayout parent, int top, int height, Runnable action) {
        LinearLayout row = horizontal(parent,top);
        if (action != null) {
            touch(row,action);
            row.setForeground(new RippleDrawable(ColorStateList.valueOf(dark ? 0x2234D399 : 0x18059669), null, box(Color.WHITE, 0, RADIUS_CARD)));
        }
        int edge = dp(16);
        row.setPadding(edge,dp(12),edge,dp(12));
        Glass.apply(this,row,Glass.CARD,RADIUS_CARD);
        row.setMinimumHeight(dp(height));
        return row;
    }

    public void arrow(LinearLayout row) {
        Drawable next = line("next");
        next.setTint(ink());
        next.setAutoMirrored(true);
        ImageView view = new ImageView(activity);
        view.setImageDrawable(next);
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(20), dp(20));
        place.setMarginStart(dp(12));
        row.addView(view, place);
    }

    /** A text of two lines is as wide as the longer one, so that its icon stands beside the words and both in the centre. */
    public static void hug(TextView view) {
        view.addOnLayoutChangeListener((v, l, t, r, b, ol, ot, or, ob) -> {
            Layout lines = view.getLayout();
            if (lines == null || lines.getLineCount() < 2) return;
            float widest = 0;
            for (int i = 0; i < lines.getLineCount(); i++) widest = Math.max(widest, lines.getLineWidth(i));
            int width = (int) Math.ceil(widest) + view.getCompoundPaddingLeft() + view.getCompoundPaddingRight();
            if (width < r - l) view.post(() -> { view.setMaxWidth(width); });
        });
    }

    public void space(LinearLayout parent, int min, float weight) {
        parent.addView(new View(activity),new LinearLayout.LayoutParams(1,dp(min),weight));
    }

    public static boolean motion() { return ValueAnimator.areAnimatorsEnabled(); }

    public static final PathInterpolator EASE = new PathInterpolator(.22f, 1, .36f, 1);

    public void enter(View view, int delay, boolean page) {
        if (!motion()) return;
        view.setAlpha(0);
        if (page) view.setTranslationX(dp(24) * (rtl() ? -1 : 1));
        else view.setTranslationY(dp(6));
        view.animate().alpha(1).translationX(0).translationY(0).setInterpolator(EASE)
            .setDuration(190).setStartDelay(delay).start();
    }

    /** Softly brings in a view without flashing blank. */
    public void enterSoft(View view, int delay) {
        if (!motion()) return;
        view.setAlpha(.35f);
        view.setTranslationY(dp(5));
        view.animate().alpha(1).translationY(0).setInterpolator(EASE)
            .setDuration(180).setStartDelay(delay).start();
    }

    public boolean rtl() { return activity.getResources().getConfiguration().getLayoutDirection() == View.LAYOUT_DIRECTION_RTL; }

    /** An icon in one colour, or in its own colours when the colour is 0. */
    public Drawable icon(String name, int size, int color) {
        // The shell build links resources independently, with no generated R class.
        int id = activity.getResources().getIdentifier("ic_" + name, "drawable", activity.getPackageName());
        Drawable image = activity.getDrawable(id).mutate();
        if (color != 0) image.setTint(color);
        image.setBounds(0, 0, dp(size), dp(size));
        return image;
    }

    /** An icon of two strengths, the same ones on the tiles of all pages. */
    public Drawable line(String name) {
        return activity.getDrawable(activity.getResources().getIdentifier("line_" + name, "drawable", activity.getPackageName())).mutate();
    }

    public ImageView image(String name, int size, int color) {
        ImageView view = new ImageView(activity);
        view.setImageDrawable(icon(name, size, color));
        view.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        return view;
    }

    /** Gives a clickable non-button view the Button role for TalkBack. */
    public static void asButton(View view) {
        view.setAccessibilityDelegate(new View.AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, android.view.accessibility.AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });
    }

    public void touch(View view, Runnable action) {
        view.setFilterTouchesWhenObscured(true);
        view.setMinimumHeight(dp(48));
        view.setMinimumWidth(dp(48));
        sink(view);
        view.setFocusable(true);
        if (!(view instanceof Button) && !(view instanceof CompoundButton)) asButton(view);
        view.setOnClickListener(v -> {
            haptic(v, false);
            action.run();
        });
        view.setForeground(new RippleDrawable(ColorStateList.valueOf(dark ? 0x2234D399 : 0x18059669),
            null, box(Color.WHITE, 0, 16)));
    }

    public LinearLayout horizontal(LinearLayout parent, int top) {
        LinearLayout line = new LinearLayout(activity);
        airy(line);
        line.setGravity(Gravity.CENTER_VERTICAL);
        line.setBaselineAligned(false);
        parent.addView(line, wide(dp(top)));
        return line;
    }

    public static LinearLayout.LayoutParams share() {
        return new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1);
    }

    GradientDrawable panel(boolean selected) {
        GradientDrawable face = box(surface(), selected ? emerald() : border(), 18);
        if (selected) face.setStroke(dp(2), emerald());
        face.setColors(dark ? selected ? new int[]{0xFF10352F, 0xFF0B2023}
            : new int[]{0xFF14221F, 0xFF0C1518}
            : selected ? new int[]{0xFFE4F4ED, 0xFFF1F9F5} : new int[]{Color.WHITE, Color.WHITE});
        return face;
    }

    void medium(TextView view) { view.setTypeface(Ui.weight(500)); }

    public Button quiet(LinearLayout parent, String title, Runnable action) {
        Button button = button(parent, title, action);
        button.setTextColor(ink());
        button.setBackground(null);
        medium(button);
        touch(button, action);
        return button;
    }

    /** A row that opens another screen, with an explanation in the same control. */
    Button row(LinearLayout parent, String title, String hint, Runnable action) {
        android.text.SpannableStringBuilder text = new android.text.SpannableStringBuilder(title);
        if (!hint.isEmpty()) small(text, "\n" + hint);
        Button b = button(parent, "", SECONDARY, action);
        b.setText(text);
        b.setGravity(Gravity.CENTER_VERTICAL | Gravity.START);
        return b;
    }

    /** Appends quiet text after the first line of a control. */
    public void small(android.text.SpannableStringBuilder text, String more) {
        int from = text.length();
        text.append(more);
        int flags = android.text.Spanned.SPAN_EXCLUSIVE_EXCLUSIVE;
        text.setSpan(new android.text.style.RelativeSizeSpan(0.86f), from, text.length(), flags);
        text.setSpan(new android.text.style.StyleSpan(Typeface.NORMAL), from, text.length(), flags);
        text.setSpan(new android.text.style.ForegroundColorSpan(muted()), from, text.length(), flags);
    }

    void style(CompoundButton box) {
        box.setMinHeight(dp(48));
        box.setMinimumHeight(dp(48));
        box.setPadding(dp(8), dp(10), dp(8), dp(10));
        box.setTextSize(Television.letters(15, tv));
        box.setLineSpacing(0f, 1.25f);
        box.setTextColor(text());
        box.setSaveEnabled(false);
        box.setFilterTouchesWhenObscured(true);
        box.setForeground(new RippleDrawable(ColorStateList.valueOf(dark ? 0x2234D399 : 0x18059669), null, box(Color.WHITE, 0, RADIUS_SMALL)));
    }

    public CheckBox check(LinearLayout parent, String text, boolean value) {
        CheckBox box = new CheckBox(activity);
        box.setText(text);
        box.setChecked(value);
        style(box);
        parent.addView(box, wide(dp(4)));
        return box;
    }

    public RadioGroup choices(LinearLayout parent) {
        RadioGroup group = new RadioGroup(activity);
        group.setSaveFromParentEnabled(false);
        parent.addView(group, wide(dp(4)));
        return group;
    }

    public RadioButton choice(RadioGroup group, int id, CharSequence text) {
        RadioButton row = new RadioButton(activity);
        row.setId(id);
        row.setText(text);
        style(row);
        group.addView(row, new RadioGroup.LayoutParams(RadioGroup.LayoutParams.MATCH_PARENT, RadioGroup.LayoutParams.WRAP_CONTENT));
        return row;
    }

    /** A field with its name above it. Nothing typed here is saved, suggested or learned by the system. */
    public EditText field(LinearLayout parent, String name, String example, int lines) {
        TextView title = name.isEmpty() ? null : label(parent, name, 14);
        EditText field = new EditText(activity);
        field.setId(View.generateViewId());
        if (title != null) title.setLabelFor(field.getId());
        field.setHint(example);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | (lines > 1
            ? InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD : InputType.TYPE_TEXT_VARIATION_URI));
        field.setTextDirection(View.TEXT_DIRECTION_LTR);
        field.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        if (lines > 1) {
            field.setMinLines(lines);
            field.setMaxLines(8);
            field.setGravity(Gravity.TOP | Gravity.START);
        } else {
            field.setSingleLine(true);
        }
        guard(field);
        if (lines == 1) done(field);
        style(field);
        parent.addView(field, wide(dp(4)));
        return field;
    }

    public EditText password(LinearLayout parent, String name) {
        EditText field = field(parent, name, "", 1);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        return field;
    }

    /** A button that needs this field says so, instead of doing nothing. */
    public static void missing(EditText field) {
        Haptics.error(field);
        field.setError(Lang.t("field_empty"));
        field.requestFocus();
    }

    /**
     * Without this the keyboard of a television offers "Next". That leads to the cross beside the field, where the next press of OK
     * deletes what somebody has just typed with the arrows.
     */
    void done(EditText field) {
        if (tv) field.setImeOptions(field.getImeOptions() & ~EditorInfo.IME_MASK_ACTION | EditorInfo.IME_ACTION_DONE);
    }

    static void guard(EditText field) {
        field.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        field.setSaveEnabled(false);
        secret(field);
        field.setFilterTouchesWhenObscured(true);
    }

    /** Android neither fills this text in nor learns it. Android 10 has no public method for the second. */
    public static void secret(TextView view) {
        view.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        if (android.os.Build.VERSION.SDK_INT >= 30) view.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
    }

    void style(EditText field) {
        field.setMinHeight(dp(56));
        field.setMinimumHeight(dp(56));
        field.setPadding(dp(16), dp(12), dp(16), dp(12));
        field.setTextSize(16);
        field.setTextColor(text());
        field.setHintTextColor(muted());
        field.setBackground(box(surface(), dark ? 0xFF4D697E : 0xFF6D877E, RADIUS_CARD));
    }

    /** Work in progress with a way to stop it. */
    LinearLayout progress(LinearLayout parent, String text, Runnable cancel) {
        LinearLayout box = card(parent);
        ProgressBar bar = new ProgressBar(activity);
        bar.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(dp(40), dp(40));
        place.gravity = Gravity.CENTER_HORIZONTAL;
        box.addView(bar, place);
        TextView words = label(box, text, 16);
        words.setGravity(Gravity.CENTER_HORIZONTAL);
        words.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        box.setTag(words);
        if (cancel != null) {
            note(box, Lang.t("stay")).setGravity(Gravity.CENTER_HORIZONTAL); // Screen.leave() ends the work
            button(box, Lang.t("cancel"), SECONDARY, cancel);
        }
        return box;
    }

    /** Text that is read letter by letter, such as a password or a link. */
    TextView code(LinearLayout parent, String text, int size) {
        TextView view = label(parent, "", size);
        view.setText(text);
        view.setTypeface(Typeface.MONOSPACE);
        view.setTextDirection(View.TEXT_DIRECTION_LTR);
        view.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        view.setPadding(dp(16), dp(12), dp(16), dp(12));
        view.setBackground(box(background(), border(), RADIUS_SMALL));
        return view;
    }

    /** A QR code, always dark on white: many readers miss an inverted one. */
    ImageView qr(LinearLayout parent, String text, String description) {
        boolean[][] code = Qr.draw(text);
        int size = code.length + 8; // four white modules on every side
        int[] pixels = new int[size * size];
        for (int y = 0; y < size; y++) for (int x = 0; x < size; x++) {
            int row = y - 4, column = x - 4;
            boolean inside = row >= 0 && column >= 0 && row < code.length && column < code.length;
            pixels[y * size + x] = inside && code[row][column] ? Color.BLACK : Color.WHITE;
        }
        BitmapDrawable picture = new BitmapDrawable(activity.getResources(), Bitmap.createBitmap(pixels, size, size, Bitmap.Config.ARGB_8888));
        picture.setFilterBitmap(false); // sharp edges at any size
        ImageView view = new ImageView(activity);
        view.setImageDrawable(picture);
        view.setAdjustViewBounds(true);
        view.setScaleType(ImageView.ScaleType.FIT_CENTER);
        view.setContentDescription(description);
        android.util.DisplayMetrics screen = activity.getResources().getDisplayMetrics();
        int side = Math.min(dp(440), Math.min(screen.widthPixels - dp(64), screen.heightPixels - dp(120)));
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(Math.max(side, dp(200)), Math.max(side, dp(200)));
        place.gravity = Gravity.CENTER_HORIZONTAL;
        place.topMargin = dp(8);
        parent.addView(view, place);
        return view;
    }
}
