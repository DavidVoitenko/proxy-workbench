// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.content.Context;
import android.content.res.Configuration;
import android.graphics.Bitmap;
import android.graphics.BlurMaskFilter;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.RectF;
import android.graphics.Shader;
import android.graphics.Typeface;
import android.graphics.drawable.Drawable;
import android.view.View;
import java.util.ArrayList;
import java.util.List;
import org.proxyworkbench.vpn.qr.Qr;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.ResultCard;

/** Draws a ResultCard in the look of the app: the night sky, a ring of light, glass and a code of the project. Nothing leaves the phone here. */
public final class CardPicture {
    /** Square for messengers, wide for a link or a post. */
    public enum Shape {
        SQUARE(1080, 1080), WIDE(1200, 630);

        public final int width, height;

        Shape(int width, int height) {
            this.width = width;
            this.height = height;
        }
    }

    private static final int BRIGHT = 0xFFF4FFFA, GREEN = 0xFF5FF3B6, FLAG = 128, FLAGS = 7;

    private final ResultCard card;
    private final Shape shape;
    private final boolean rtl;
    private final List<ResultCard.Fact> facts;
    private final List<View> flags = new ArrayList<>();
    private final Drawable sky, sign;
    private final List<Drawable> signs = new ArrayList<>();
    private final String what = Lang.t("card_what"), open = Lang.t("card_open"), top, value, unit;
    private final Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG | Paint.FILTER_BITMAP_FLAG);
    private final RectF box = new RectF();
    private Canvas canvas;

    /** On the main thread, because flags are views. draw() may take its time elsewhere. */
    public CardPicture(Ui ui, ResultCard card, boolean shown, Shape shape) {
        this.card = card;
        this.shape = shape;
        rtl = ui.rtl();
        facts = card.facts(shown);
        top = card.top();
        value = card.value();
        unit = card.unit();
        Context context = ui.activity;
        Configuration night = new Configuration(context.getResources().getConfiguration());
        night.uiMode = night.uiMode & ~Configuration.UI_MODE_NIGHT_MASK | Configuration.UI_MODE_NIGHT_YES;
        Context dark = context.createConfigurationContext(night); // the picture is the same in both looks of the app
        sky = image(dark, "aurora");
        sign = image(dark, "ic_layers");
        for (ResultCard.Fact fact : facts) signs.add(image(dark, fact.sign.isEmpty() ? "line_globe" : "line_" + fact.sign));
        if (!facts.isEmpty() && facts.get(0).sign.isEmpty()) for (String code : card.countries) {
            View flag = Flags.view(ui, code);
            if (flag == null || flags.size() == FLAGS) continue;
            int side = View.MeasureSpec.makeMeasureSpec(FLAG, View.MeasureSpec.EXACTLY);
            flag.measure(side, side);
            flag.layout(0, 0, FLAG, FLAG);
            flags.add(flag);
        }
    }

    private static Drawable image(Context context, String name) {
        return context.getDrawable(context.getResources().getIdentifier(name, "drawable", context.getPackageName())).mutate();
    }

    public Bitmap draw() {
        Bitmap picture = Bitmap.createBitmap(shape.width, shape.height, Bitmap.Config.ARGB_8888);
        canvas = new Canvas(picture);
        boolean wide = shape == Shape.WIDE;
        float w = shape.width, h = shape.height;
        canvas.drawColor(0xFF020B0D);
        int across = wide ? 1200 : 1272, left = Math.round((w - across) / 2), up = wide ? -63 : 0;
        sky.setBounds(new Rect(left, up, left + across, up + across * sky.getIntrinsicHeight() / Math.max(1, sky.getIntrinsicWidth())));
        sky.draw(canvas);

        // Darker where words stand.
        float cx = wide ? left(262, 0) : 540, cy = wide ? 300 : 400, radius = wide ? 196 : 226;
        shade(new RadialGradient(cx, cy, radius * 2.1f, new int[]{0xBD010C0D, 0xBD010C0D, 0x6B010C0D, 0x00010C0D}, new float[]{0, .14f, .66f, 1}, Shader.TileMode.CLAMP));
        if (wide) shade(new LinearGradient(left(w, 0), 0, left(w * .3f, 0), 0, new int[]{0xBD010A0C, 0x99010A0C, 0x00010A0C}, new float[]{0, .62f, 1}, Shader.TileMode.CLAMP));
        else shade(new LinearGradient(0, 0, 0, h, new int[]{0x94010A0C, 0x1A010A0C, 0x1A010A0C, 0xD1010A0C}, new float[]{0, .2f, .56f, 1}, Shader.TileMode.CLAMP));

        ring(cx, cy, radius);
        if (wide) {
            brand(520, 84, 38, false);
            say(what, 520, 176, 50, 780, BRIGHT, 620, false);
            facts(520, 214, 31, 620, false);
            glass(520, 398, 620, 184, 34, .62f);
            code(966, 408, 4);
            say(open, 552, 448, 25, 540, 0xFFC6DDD5, 390, false);
            int cut = link().lastIndexOf('/') + 1;      // one line of it would be too small here
            say(link().substring(0, cut), 552, 500, 33, 680, GREEN, 400, false);
            say(link().substring(cut), 552, 543, 33, 680, GREEN, 400, false);
        } else {
            brand(540, 88, 44, true);
            facts(540, 690, 34, 1000, true);
            glass(48, 800, 984, 232, 44, .62f);
            code(814, 813, 5);
            say(what, 92, 908, 50, 780, BRIGHT, 690, false);
            say(link(), 92, 968, 34, 640, GREEN, 690, false);
        }
        canvas = null;
        return picture;
    }

    private static String link() { return ResultCard.PROJECT.replace("https://", ""); }

    /** Where something `wide` begins. In a language that is read from the right the picture is the other way round. */
    private float left(float x, float wide) { return rtl ? shape.width - x - wide : x; }

    private void shade(Shader shader) {
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(0xFFFFFFFF);
        pen.setShader(shader);
        canvas.drawRect(0, 0, shape.width, shape.height, pen);
        pen.setShader(null);
    }

    // ---- Words ----

    private float measure(String text, float size, int weight) {
        pen.setTextSize(size);
        pen.setTypeface(Typeface.create(Typeface.DEFAULT, weight, false));
        return pen.measureText(text);
    }

    /** One line. Where the words are too long for `most`, they get smaller. */
    private void say(String text, float x, float y, float size, int weight, int color, float most, boolean centred) {
        float wide = measure(text, size, weight);
        if (wide > most) wide = measure(text, size * most / wide, weight);
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(color);
        canvas.drawText(text, centred ? x - wide / 2 : left(x, wide), y, pen);
    }

    private void brand(float x, float y, float size, boolean centred) {
        String name = "Proxy Workbench";
        float side = size * 1.5f, gap = size * .42f, words = measure(name, size, 740), all = side + gap + words, from = centred ? x - all / 2 : x;
        put(sign, left(from, side), y - side / 2, side);
        say(name, from + side + gap, y + size * .35f, size, 740, BRIGHT, 600, false);
    }

    private void put(Drawable image, float x, float y, float side) {
        image.setBounds(Math.round(x), Math.round(y), Math.round(x + side), Math.round(y + side));
        image.draw(canvas);
    }

    // ---- Glass and light ----

    private static int dim(int color, float alpha) { return Math.round(alpha * 255) << 24 | color; }

    private void glass(float from, float y, float w, float h, float round, float dark) {
        float x = left(from, w);
        box.set(x, y, x + w, y + h);
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(0xFFFFFFFF);
        pen.setShader(new LinearGradient(x, y, x + w * .25f, y + h, dim(0x1C3E37, dark), dim(0x051314, Math.min(1, dark + .16f)), Shader.TileMode.CLAMP));
        canvas.drawRoundRect(box, round, round, pen);
        box.inset(1, 1);
        pen.setStyle(Paint.Style.STROKE);
        pen.setStrokeWidth(2);
        pen.setShader(new LinearGradient(x, y, x, y + h, 0x75CEFFED, 0x268CDEC2, Shader.TileMode.CLAMP));
        canvas.drawRoundRect(box, round - 1, round - 1, pen);
        pen.setShader(null);
    }

    private void ring(float cx, float cy, float radius) {
        boolean closed = card.part < 0;
        float from = closed ? -90 : 135, whole = closed ? 360 : 270, wide = radius * .1f, shown = whole * (closed ? 1 : card.part);
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(0xFFFFFFFF);
        pen.setShader(new RadialGradient(cx, cy - radius * .3f, radius * 1.16f, 0xDB143832, 0xE6030F11, Shader.TileMode.CLAMP));
        canvas.drawCircle(cx, cy, radius * .84f, pen);
        pen.setShader(null);
        pen.setStyle(Paint.Style.STROKE);
        pen.setStrokeWidth(2);
        pen.setColor(0x42BEFFE6);
        canvas.drawCircle(cx, cy, radius * .84f, pen);
        box.set(cx - radius, cy - radius, cx + radius, cy + radius);
        pen.setStrokeCap(Paint.Cap.ROUND);
        pen.setStrokeWidth(wide);
        pen.setColor(0xE00A2422);
        canvas.drawArc(box, from, whole, false, pen);
        if (shown > 0) {
            pen.setMaskFilter(new BlurMaskFilter(radius * .17f, BlurMaskFilter.Blur.NORMAL));
            pen.setColor(0xF02EF0A6);
            canvas.drawArc(box, from, shown, false, pen);
            pen.setMaskFilter(null);
            pen.setColor(0xFFFFFFFF);
            pen.setShader(new LinearGradient(cx - radius, cy + radius, cx + radius, cy - radius, new int[]{0xFF0FA874, 0xFF34E8A4, 0xFFC4FFE9}, null, Shader.TileMode.CLAMP));
            canvas.drawArc(box, from, shown, false, pen);
            pen.setShader(null);
        }
        pen.setStrokeCap(Paint.Cap.BUTT);
        if (!closed && shown > 0) {
            double tip = Math.toRadians(from + shown);
            pen.setStyle(Paint.Style.FILL);
            canvas.drawCircle(cx + (float) Math.cos(tip) * radius, cy + (float) Math.sin(tip) * radius, wide * .32f, pen);
        }
        float middle = radius * 1.36f;
        say(top, cx, cy - radius * .43f, radius * .165f, 600, 0xFFA9F5D6, middle * .84f, true);
        say(value, cx, cy + radius * .23f, radius * .74f, 780, BRIGHT, middle, true);
        say(unit, cx, cy + radius * .52f, radius * .19f, 600, 0xFFB9D8CD, middle * .84f, true);
    }

    // ---- The other facts ----

    /** Panes side by side. They get smaller before they need one more line than there is room for. */
    private void facts(float x, float y, float size, float most, boolean centred) {
        List<List<Integer>> rows = new ArrayList<>();
        float[] wide = new float[facts.size()];
        for (; ; size--) {
            rows.clear();
            float taken = most + 1;
            for (int i = 0; i < wide.length; i++) {
                wide[i] = size * 1.94f + mark(i, size) + measure(facts.get(i).text, size, 620);
                if (taken + size * .44f + wide[i] > most) {
                    rows.add(new ArrayList<>());
                    taken = -size * .44f;
                }
                rows.get(rows.size() - 1).add(i);
                taken += size * .44f + wide[i];
            }
            if (rows.size() <= (centred ? 1 : 2) || size <= 27) break;
        }
        float high = size * 2.1f, gap = size * .44f;
        for (List<Integer> row : rows) {
            float at = -gap;
            for (int i : row) at += gap + wide[i];
            at = centred ? x - at / 2 : x;
            for (int i : row) {
                glass(at, y, wide[i], high, high / 2, .7f);
                float sign = size * 1.22f, inside = at + size * .69f;
                if (i > 0 || flags.isEmpty()) {
                    signs.get(i).setTint(0xFF46EFAE);
                    put(signs.get(i), left(inside, sign), y + (high - sign) / 2, sign);
                } else for (int flag = 0; flag < flags.size(); flag++) flag(flags.get(flag), left(inside + flag * sign * .72f, sign), y + (high - sign) / 2, sign);
                say(facts.get(i).text, inside + mark(i, size) + size * .42f, y + high / 2 + size * .35f, size, 620, 0xFFEFFBF6, wide[i], false);
                at += wide[i] + gap;
            }
            y += high + gap;
        }
    }

    private float mark(int fact, float size) { return size * 1.22f * (1 + (fact > 0 ? 0 : Math.max(0, flags.size() - 1)) * .72f); }

    private void flag(View flag, float x, float y, float side) {
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(0xFF0A2420);
        canvas.drawCircle(x + side / 2, y + side / 2, side / 2 + 2, pen);
        canvas.save();
        canvas.translate(x, y);
        canvas.scale(side / FLAG, side / FLAG);
        flag.draw(canvas);
        canvas.restore();
    }

    /** Dark on white with a border of four modules, as every reader wants it. */
    private void code(float from, float y, int module) {
        boolean[][] rows = Qr.draw(ResultCard.PROJECT);
        int quiet = module * 4, side = rows.length * module + quiet * 2;
        float x = left(from, side);
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(0xFFFFFFFF);
        box.set(x, y, x + side, y + side);
        canvas.drawRoundRect(box, quiet, quiet, pen);
        pen.setColor(0xFF04110F);
        for (int row = 0; row < rows.length; row++) for (int at = 0; at < rows.length; at++) if (rows[row][at])
            canvas.drawRect(x + quiet + at * module, y + quiet + row * module, x + quiet + (at + 1) * module, y + quiet + (row + 1) * module, pen);
    }
}
