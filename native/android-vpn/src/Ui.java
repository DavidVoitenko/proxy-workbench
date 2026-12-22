// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.content.res.ColorStateList;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.graphics.Typeface;
import android.graphics.drawable.BitmapDrawable;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.text.InputType;
import android.text.Layout;
import android.view.Gravity;
import android.view.View;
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

/**
 * Colours and controls that every screen shares. One column, sizes of text in sp and heights that grow,
 * so the largest font and a screen of 320 dp need no second layout.
 */
final class Ui {
    static final int PRIMARY = 1, SECONDARY = 2, TONAL = 3, DANGER_OUTLINED = 4, DANGER = 5, WARNING = 6;
    static final int IDLE = 0, GOOD = 1, WAIT = 2, BAD = 3;
    final Activity activity;
    final boolean dark;

    Ui(Activity activity) {
        this.activity = activity;
        dark = (activity.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK) == Configuration.UI_MODE_NIGHT_YES;
    }

    int dp(int value) { return Math.round(value * activity.getResources().getDisplayMetrics().density); }

    int background() { return dark ? 0xFF101318 : 0xFFF3F5F8; }
    int surface() { return dark ? 0xFF1A1F27 : 0xFFFFFFFF; }
    int border() { return dark ? 0xFF2C3440 : 0xFFDCE2EA; }
    int text() { return dark ? 0xFFF1F4F9 : 0xFF141923; }
    int muted() { return dark ? 0xFFB4C0D0 : 0xFF4B5565; }
    int disabled() { return dark ? 0xFF7D899C : 0xFF687385; }
    int line() { return dark ? 0xFF2A313C : 0xFFE5E9F0; }
    int accent() { return dark ? 0xFF7CACF8 : 0xFF0B57D0; }
    int bad() { return dark ? 0xFFF2B8B5 : 0xFFB3261E; }
    int badSurface() { return dark ? 0xFF2D1918 : 0xFFFCEEEE; }
    int badBorder() { return dark ? 0xFF6E3430 : 0xFFEAB7B4; }
    int warn() { return dark ? 0xFFFFCA6A : 0xFF8A5300; }
    int warnSurface() { return dark ? 0xFF2B2213 : 0xFFFEF6E7; }
    int warnBorder() { return dark ? 0xFF5E471F : 0xFFF0D5A0; }
    int good() { return dark ? 0xFF8BD8A4 : 0xFF1B6B3A; }

    int tone(int tone) { return tone == GOOD ? good() : tone == BAD ? bad() : tone == WAIT ? warn() : text(); }

    GradientDrawable box(int fill, int stroke, int radiusDp) {
        GradientDrawable shape = new GradientDrawable();
        shape.setCornerRadius(dp(radiusDp));
        shape.setColor(fill);
        if (stroke != 0) shape.setStroke(Math.max(1, dp(1)), stroke);
        return shape;
    }

    /** The colours of a state. The words say the same, so nobody has to see colours. */
    void paint(View card, int tone) {
        card.setBackground(tone == GOOD ? box(dark ? 0xFF15271D : 0xFFEDF7F0, dark ? 0xFF28523A : 0xFFBCE0C6, 14)
            : tone == WAIT ? box(warnSurface(), warnBorder(), 14) : tone == BAD ? box(badSurface(), badBorder(), 14)
            : box(surface(), border(), 14));
    }

    // ---- Places ----

    static LinearLayout.LayoutParams wide(int top) {
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.topMargin = top;
        return params;
    }

    LinearLayout column(LinearLayout parent) {
        LinearLayout box = new LinearLayout(activity);
        box.setOrientation(LinearLayout.VERTICAL);
        if (parent != null) parent.addView(box, wide(0));
        return box;
    }

    LinearLayout card(LinearLayout parent) {
        LinearLayout box = new LinearLayout(activity);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(14), dp(16), dp(16));
        paint(box, IDLE);
        parent.addView(box, wide(dp(12)));
        return box;
    }

    View divider(LinearLayout parent) {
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
        view.setTextSize(size);
        view.setText(text);
        view.setTextColor(text());
        view.setLineSpacing(0f, 1.25f);
        view.setPadding(0, dp(4), 0, dp(4));
        parent.addView(view, wide(0));
        return view;
    }

    TextView note(LinearLayout parent, String text) {
        TextView view = label(parent, text, 14);
        view.setTextColor(muted());
        return view;
    }

    TextView heading(LinearLayout parent, String text, int size) {
        TextView view = label(parent, text, size);
        view.setTypeface(view.getTypeface(), Typeface.BOLD);
        view.setLineSpacing(0f, 1.15f);
        view.setAccessibilityHeading(true);
        return view;
    }

    /** A message that TalkBack reads when it appears or changes. */
    TextView message(LinearLayout parent, String text, int tone) {
        TextView view = label(parent, "", 15);
        view.setPadding(dp(14), dp(12), dp(14), dp(12));
        view.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        ((LinearLayout.LayoutParams) view.getLayoutParams()).topMargin = dp(10);
        tell(view, text, tone);
        return view;
    }

    /** Changes a text that is read aloud, once for every new wording. */
    static void put(TextView view, String text) { if (!text.contentEquals(view.getText())) view.setText(text); }

    /** Changes a message. An empty one takes no place. */
    void tell(TextView view, String text, int tone) {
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
        b.setStateListAnimator(null);
        b.setElevation(0f);
        b.setMinHeight(dp(48));
        b.setMinimumHeight(dp(48));
        b.setPadding(dp(16), dp(12), dp(16), dp(12));
        b.setTextSize(16);
        b.setLineSpacing(0f, 1.15f);
        b.setGravity(Gravity.CENTER);
        b.setOnClickListener(v -> action.run());
        parent.addView(b, wide(dp(8)));
        return b;
    }

    Button button(LinearLayout parent, String text, int style, Runnable action) {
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
        int fill, stroke, text, ripple;
        if (!enabled) {
            fill = dark ? 0xFF232933 : 0xFFE8ECF1;
            stroke = dark ? 0xFF323B48 : 0xFFD5DCE6;
            text = disabled();
            ripple = 0;
        } else if (style == PRIMARY) {
            fill = accent();
            stroke = 0;
            text = dark ? 0xFF062E6F : 0xFFFFFFFF;
            ripple = dark ? 0x33000000 : 0x33FFFFFF;
        } else if (style == TONAL) {
            fill = dark ? 0xFF1E2D45 : 0xFFE8F0FE;
            stroke = dark ? 0xFF34507A : 0xFFC6DAF8;
            text = dark ? 0xFFA8C7FA : 0xFF0B57D0;
            ripple = dark ? 0x26A8C7FA : 0x1F0B57D0;
        } else if (style == DANGER_OUTLINED) {
            fill = surface();
            stroke = dark ? 0xFF6E3430 : 0xFFE5B4B0;
            text = bad();
            ripple = dark ? 0x26F2B8B5 : 0x1AB3261E;
        } else if (style == DANGER) {
            fill = bad();
            stroke = 0;
            text = dark ? 0xFF601410 : 0xFFFFFFFF;
            ripple = dark ? 0x33000000 : 0x33FFFFFF;
        } else if (style == WARNING) {
            fill = dark ? 0xFF2C2211 : 0xFFFEF5E4;
            stroke = dark ? 0xFF664B1A : 0xFFE8C67D;
            text = dark ? 0xFFFFD993 : 0xFF6B3F00;
            ripple = dark ? 0x26FFD993 : 0x1F8A5300;
        } else {
            fill = surface();
            stroke = dark ? 0xFF3C4656 : 0xFFC4CEDB;
            text = text();
            ripple = dark ? 0x22FFFFFF : 0x14000000;
        }
        GradientDrawable shape = box(fill, stroke, 10);
        b.setBackground(enabled ? new RippleDrawable(ColorStateList.valueOf(ripple), shape, null) : shape);
        b.setTextColor(text);
        b.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
    }

    /** The one button of the main screen. */
    void large(Button b) {
        b.setTextSize(22);
        b.setMinHeight(dp(72));
        b.setMinimumHeight(dp(72));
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
    void small(android.text.SpannableStringBuilder text, String more) {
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

    CheckBox check(LinearLayout parent, String text, boolean value) {
        CheckBox box = new CheckBox(activity);
        box.setText(text);
        box.setChecked(value);
        style(box);
        parent.addView(box, wide(dp(4)));
        return box;
    }

    RadioGroup choices(LinearLayout parent) {
        RadioGroup group = new RadioGroup(activity);
        group.setSaveFromParentEnabled(false);
        parent.addView(group, wide(dp(4)));
        return group;
    }

    RadioButton choice(RadioGroup group, int id, CharSequence text) {
        RadioButton row = new RadioButton(activity);
        row.setId(id);
        row.setText(text);
        style(row);
        group.addView(row, new RadioGroup.LayoutParams(RadioGroup.LayoutParams.MATCH_PARENT, RadioGroup.LayoutParams.WRAP_CONTENT));
        return row;
    }

    /** A field with its name above it. Nothing typed here is saved, suggested or learned by the system. */
    EditText field(LinearLayout parent, String name, String example, int lines) {
        TextView title = label(parent, name, 14);
        EditText field = new EditText(activity);
        field.setId(View.generateViewId());
        title.setLabelFor(field.getId());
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

    EditText password(LinearLayout parent, String name) {
        EditText field = field(parent, name, "", 1);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        return field;
    }

    /** A button that needs this field says so, instead of doing nothing. */
    static void missing(EditText field) {
        field.setError(Lang.t("field_empty"));
        field.requestFocus();
    }

    static void guard(EditText field) {
        field.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING | EditorInfo.IME_FLAG_NO_EXTRACT_UI);
        field.setSaveEnabled(false);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        field.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
        field.setFilterTouchesWhenObscured(true);
    }

    void style(EditText field) {
        field.setMinHeight(dp(48));
        field.setMinimumHeight(dp(48));
        field.setPadding(dp(12), dp(10), dp(12), dp(10));
        field.setTextSize(16);
        field.setTextColor(text());
        field.setHintTextColor(muted());
        field.setBackground(box(surface(), dark ? 0xFF5A6678 : 0xFF8A96A8, 10));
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
