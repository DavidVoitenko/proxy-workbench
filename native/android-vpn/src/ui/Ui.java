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

/**
 * Colours and controls that every screen shares. One column, sizes of text in sp and heights that grow,
 * so the largest font and a screen of 320 dp need no second layout.
 */
public final class Ui {
    public static final int PRIMARY = 1, SECONDARY = 2, TONAL = 3, DANGER_OUTLINED = 4, DANGER = 5, WARNING = 6;
    public static final int IDLE = 0, GOOD = 1, WAIT = 2, BAD = 3;
    public final Activity activity;
    public final boolean dark;

    public Ui(Activity activity) {
        this.activity = activity;
        dark = Theme.dark(activity);
    }

    public int dp(int value) { return Math.round(value * activity.getResources().getDisplayMetrics().density); }

    int background() { return dark ? 0xFF080C12 : 0xFFF3FAF6; }
    int surface() { return dark ? 0xFF0C1518 : 0xFFFFFFFF; }
    int border() { return dark ? 0xFF263546 : 0xFFD2E3DC; }
    public int text() { return dark ? 0xFFF9FCFB : 0xFF102320; }
    public int muted() { return dark ? 0xFFACBEBD : 0xFF49605C; }
    public int disabled() { return dark ? 0xFF94A3B8 : 0xFF50635D; }
    public int line() { return dark ? 0x12FFFFFF : 0x12041E16; }
    public int accent() { return dark ? 0xFF36F1B0 : 0xFF047552; }
    int bad() { return dark ? 0xFFFF8DA0 : 0xFFB61C43; }
    int badSurface() { return dark ? 0xFF2D1918 : 0xFFFCEEEE; }
    int badBorder() { return dark ? 0xFF6E3430 : 0xFFEAB7B4; }
    public int warn() { return dark ? 0xFFFAB246 : 0xFF8A5300; }
    int warnSurface() { return dark ? 0xFF2B2213 : 0xFFFEF6E7; }
    int warnBorder() { return dark ? 0xFF5E471F : 0xFFF0D5A0; }
    public int good() { return dark ? 0xFF36F1B0 : 0xFF047552; }

    public int emerald() { return dark ? 0xFF36F1B0 : 0xFF059669; }
    public int ink() { return dark ? 0xFFD0DBDA : 0xFF304F47; }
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
        if (tone == IDLE) { Glass.apply(this, card, Glass.CARD, 24); return; }
        card.setBackground(tone == GOOD ? box(dark ? 0xFF15271D : 0xFFEDF7F0, dark ? 0xFF28523A : 0xFFBCE0C6, 14)
            : tone == WAIT ? box(warnSurface(), warnBorder(), 14) : tone == BAD ? box(badSurface(), badBorder(), 14)
            : box(surface(), border(), 14));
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
        box.setPadding(dp(16), dp(14), dp(16), dp(16));
        paint(box, IDLE);
        parent.addView(box, wide(dp(12)));
        return box;
    }

    public View divider(LinearLayout parent) {
        View line = new View(activity);
        line.setBackgroundColor(line());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(1)));
        params.topMargin = dp(12);
        params.bottomMargin = dp(8);
        parent.addView(line, params);
        return line;
    }

    // ---- Words ----

    TextView label(LinearLayout parent, String text, int size) {
        TextView view = new TextView(activity);
        view.setTextSize(Math.max(size, 15));
        view.setText(text);
        view.setTextColor(text());
        view.setLineSpacing(0f, 1.25f);
        view.setPadding(0, dp(4), 0, dp(4));
        parent.addView(view, wide(0));
        return view;
    }

    public TextView note(LinearLayout parent, String text) {
        TextView view = label(parent, text, 14);
        view.setTextColor(muted());
        return view;
    }

    public TextView heading(LinearLayout parent, String text, int size) {
        TextView view = label(parent, text, size);
        view.setTypeface(view.getTypeface(), Typeface.BOLD);
        view.setLineSpacing(0f, 1.15f);
        view.setAccessibilityHeading(true);
        return view;
    }

    /** A message that TalkBack reads when it appears or changes. */
    public TextView message(LinearLayout parent, String text, int tone) {
        TextView view = label(parent, "", 15);
        view.setPadding(dp(14), dp(12), dp(14), dp(12));
        view.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ((LinearLayout.LayoutParams) view.getLayoutParams()).topMargin = dp(10);
        tell(view, text, tone);
        return view;
    }

    /** Changes a text that is read aloud, once for every new wording. */
    public static void put(TextView view, String text) { if (!text.contentEquals(view.getText())) view.setText(text); }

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
        b.setText(text);
        b.setAllCaps(false);
        b.setFilterTouchesWhenObscured(true);
        sink(b);
        b.setElevation(0f);
        b.setMinHeight(dp(48));
        b.setMinimumHeight(dp(48));
        b.setPadding(dp(16), dp(10), dp(16), dp(10));
        b.setTextSize(17);
        b.setLineSpacing(0f, 1.15f);
        b.setGravity(Gravity.CENTER);
        b.setOnClickListener(v -> {
            Object tag = v.getTag();
            boolean strong = tag instanceof Integer && (((Integer) tag) / 2 == PRIMARY || ((Integer) tag) / 2 == DANGER);
            haptic(v, strong);
            action.run();
        });
        parent.addView(b, wide(dp(8)));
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
            text = 0xFF021612;
            ripple = dark ? 0x33000000 : 0x33FFFFFF;
        } else if (style == TONAL) {
            fill = dark ? 0xFF0C2926 : 0xFFE5F8EF;
            stroke = dark ? 0xFF175244 : 0xFFBCE9D4;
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
            stroke = dark ? 0xFF2B4050 : 0xFFC4DBD2;
            text = text();
            ripple = dark ? 0x22FFFFFF : 0x14000000;
        }
        if (enabled && (style == PRIMARY || style == SECONDARY)) {
            Glass.apply(this, b, style == PRIMARY ? Glass.BUTTON : Glass.CARD, 24);
            b.setMinHeight(dp(style == PRIMARY ? (compact() || low() ? 54 : 58) : 54));
            b.setTextSize(style == PRIMARY ? (compact() ? 18 : 19) : 17);
            b.setForeground(new RippleDrawable(ColorStateList.valueOf(ripple), null, box(Color.WHITE, 0, 24)));
        } else {
            GradientDrawable shape = box(fill, stroke, 24);
            b.setForeground(null);
            b.setElevation(0);
            b.setBackground(enabled ? new RippleDrawable(ColorStateList.valueOf(ripple), shape, null) : shape);
        }
        b.setTextColor(text);
        b.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
    }

    private void sink(View target) {
        StateListAnimator states = new StateListAnimator();
        for (boolean down : new boolean[]{true, false}) {
            float value = down ? .97f : 1;
            ObjectAnimator move = ObjectAnimator.ofPropertyValuesHolder(target,
                PropertyValuesHolder.ofFloat(View.SCALE_X, value), PropertyValuesHolder.ofFloat(View.SCALE_Y, value));
            move.setInterpolator(EASE);
            move.setDuration(down ? 110 : 210);
            states.addState(down ? new int[]{android.R.attr.state_pressed} : new int[0], move);
        }
        target.setStateListAnimator(motion() ? states : null);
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
        text.setTypeface(Typeface.create(Typeface.DEFAULT, weight, false));
        text.setBreakStrategy(Layout.BREAK_STRATEGY_BALANCED);
        if (size >= 24) text.setLetterSpacing(Lang.spacing(-.025f));
        return text;
    }

    /** The height of the bar with the sign of the app, and its place from the top. The sign never moves when the page changes. */
    static final int BAR = 48;
    public int top() { return dp(compact() ? 4 : 12); }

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
        name.setPaddingRelative(dp(10), 0, 0, 0);
        name.setLayoutParams(new LinearLayout.LayoutParams(-2, -2));
    }

    public ImageView tile(LinearLayout row, String icon, int size, boolean gold) {
        ImageView image = new ImageView(activity);
        image.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        image.setImageDrawable(new TileIcon(this,icon,size * 3 / 5,gold));
        int inset = dp(size / 5);
        image.setPadding(inset,inset,inset,inset);
        Glass.apply(this,image,gold ? Glass.GOLD : Glass.TILE,size / 3);
        row.addView(image, new LinearLayout.LayoutParams(dp(size), dp(size)));
        return image;
    }

    public LinearLayout pane(LinearLayout parent, int top, int height, Runnable action) {
        LinearLayout row = horizontal(parent,top);
        if (action != null) {
            touch(row,action);
            row.setForeground(new RippleDrawable(ColorStateList.valueOf(dark ? 0x2234D399 : 0x18059669), null, box(Color.WHITE, 0, 24)));
        }
        int edge = dp(large() ? 10 : compact() ? 13 : 17);
        row.setPadding(edge,dp(9),edge,dp(9));
        Glass.apply(this,row,Glass.CARD,24);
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
        place.setMarginStart(dp(8));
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
            .setDuration(200).setStartDelay(delay).start();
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

    public void touch(View view, Runnable action) {
        view.setFilterTouchesWhenObscured(true);
        view.setMinimumHeight(dp(48));
        view.setMinimumWidth(dp(48));
        sink(view);
        view.setFocusable(true);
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
            : selected ? new int[]{0xFFE0F9EE, 0xFFF1FCF6} : new int[]{Color.WHITE, 0xFFFAFDFB});
        return face;
    }

    void medium(TextView view) { view.setTypeface(Typeface.create(Typeface.DEFAULT, 500, false)); }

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
        box.setTextSize(15);
        box.setLineSpacing(0f, 1.25f);
        box.setTextColor(text());
        box.setSaveEnabled(false);
        box.setFilterTouchesWhenObscured(true);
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
        if (lines > 1) {
            field.setMinLines(lines);
            field.setMaxLines(8);
            field.setGravity(Gravity.TOP | Gravity.START);
        } else {
            field.setSingleLine(true);
        }
        guard(field);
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
        field.setError(Lang.t("field_empty"));
        field.requestFocus();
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
        field.setMinHeight(dp(48));
        field.setMinimumHeight(dp(48));
        field.setPadding(dp(12), dp(10), dp(12), dp(10));
        field.setTextSize(16);
        field.setTextColor(text());
        field.setHintTextColor(muted());
        field.setBackground(box(surface(), dark ? 0xFF445C6F : 0xFF6D877E, 15));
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
        TextView view = label(parent, text, size);
        view.setTypeface(Typeface.MONOSPACE);
        view.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        view.setPadding(dp(12), dp(10), dp(12), dp(10));
        view.setBackground(box(background(), border(), 10));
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
