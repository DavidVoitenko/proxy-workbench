// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.Rect;
import android.graphics.Shader;
import android.graphics.drawable.Drawable;
import java.util.HashMap;
import java.util.Map;
import org.proxyworkbench.vpn.state.RecentCountries;

/** Renders a small circular country flag or globe bitmap for RemoteViews widgets. */
final class WidgetFlag {
    private static final int SIZE = 96;
    private static final int W = Color.WHITE, R = 0xFFE51E39, B = 0xFF0847AC, Y = 0xFFFFD42A,
        G = 0xFF069960, K = 0xFF101216, C = 0xFF249BE1, N = 0xFF112E67, O = 0xFFFF8522;
    private static final Map<String, int[]> BANDS = new HashMap<>();
    static {
        BANDS.put("NL", new int[]{0xFFB91834, W, 0xFF1651A3});
        BANDS.put("DE", new int[]{Color.BLACK, 0xFFDF0018, 0xFFFFCE00});
        BANDS.put("PL", new int[]{W, 0xFFDE123E});
        BANDS.put("RU", new int[]{W, 0xFF0645A2, 0xFFD62526});
        BANDS.put("UA", new int[]{0xFF005BBB, 0xFFFFD500});
        BANDS.put("AT", new int[]{R, W, R});
        BANDS.put("EE", new int[]{0xFF1586D2, K, W});
        BANDS.put("LT", new int[]{0xFFFFBD28, 0xFF007048, 0xFFBE2438});
        BANDS.put("LV", new int[]{0xFFA01E38, 0xFFA01E38, W, 0xFFA01E38, 0xFFA01E38});
        BANDS.put("BG", new int[]{W, G, R});
        BANDS.put("HU", new int[]{0xFFCF2340, W, 0xFF44744F});
        BANDS.put("AM", new int[]{R, 0xFF1539A9, 0xFFFFA120});
        BANDS.put("ID", new int[]{R, W});
        BANDS.put("MC", new int[]{R, W});
        BANDS.put("LU", new int[]{R, W, C});
        BANDS.put("TH", new int[]{R, W, N, N, W, R});
        BANDS.put("FR", new int[]{0xFF092E78, W, R});
        BANDS.put("IT", new int[]{G, W, R});
        BANDS.put("BE", new int[]{K, Y, R});
        BANDS.put("RO", new int[]{B, Y, R});
        BANDS.put("IE", new int[]{G, W, O});
    }
    private static final String VERTICAL = " FR IT BE RO IE ";

    private WidgetFlag() { }

    static Bitmap draw(Context context, String rawCode, boolean dark) {
        Bitmap out = Bitmap.createBitmap(SIZE, SIZE, Bitmap.Config.ARGB_8888);
        Canvas c = new Canvas(out);
        Paint pen = new Paint(Paint.ANTI_ALIAS_FLAG);
        Path clip = new Path();
        clip.addCircle(50f, 50f, 48f, Path.Direction.CW);
        String code = RecentCountries.validCode(rawCode);
        if (code != null && canDraw(code, pen)) {
            c.save();
            c.scale(SIZE / 100f, SIZE / 100f);
            c.clipPath(clip);
            if (BANDS.containsKey(code)) {
                bands(c, pen, code);
            } else if (!emblem(c, pen, code)) {
                glyph(c, pen, code);
            }
            pen.setShader(new RadialGradient(42, 35, 65,
                new int[]{0x1CFFFFFF, 0x00FFFFFF, 0x31000000}, null, Shader.TileMode.CLAMP));
            c.drawCircle(50, 50, 48, pen);
            pen.setShader(null);
            pen.setStyle(Paint.Style.STROKE);
            pen.setColor(0x48FFFFFF);
            pen.setStrokeWidth(2f);
            c.drawCircle(50, 50, 47f, pen);
            c.restore();
            return out;
        }
        globe(context, c, pen, dark);
        return out;
    }

    private static boolean canDraw(String code, Paint pen) {
        if (BANDS.containsKey(code)) return true;
        switch (code) {
            case "FI": case "SE": case "DK": case "NO": case "IS":
            case "CH": case "US": case "GB": case "JP": case "CA":
            case "TR": case "CZ": case "ES": case "SG": case "AE":
                return true;
            default:
                return pen.hasGlyph(letters(code));
        }
    }

    private static String letters(String code) {
        return new String(Character.toChars(0x1F1E6 + code.charAt(0) - 'A'))
            + new String(Character.toChars(0x1F1E6 + code.charAt(1) - 'A'));
    }

    private static void bands(Canvas c, Paint pen, String code) {
        int[] colours = BANDS.get(code);
        boolean vertical = VERTICAL.contains(" " + code + " ");
        pen.setStyle(Paint.Style.FILL);
        for (int i = 0; i < colours.length; i++) {
            float a = i * 100f / colours.length, b = (i + 1) * 100f / colours.length;
            pen.setColor(colours[i]);
            if (vertical) c.drawRect(a, 0, b, 100, pen);
            else c.drawRect(0, a, 100, b, pen);
        }
    }

    private static void box(Canvas c, Paint pen, int color, float l, float t, float r, float b) {
        pen.setColor(color);
        c.drawRect(l, t, r, b, pen);
    }

    private static void cross(Canvas c, Paint pen, int color, int x, int y, int r, int len) {
        box(c, pen, color, x - r, y - len, x + r, y + len);
        box(c, pen, color, x - len, y - r, x + len, y + r);
    }

    private static boolean emblem(Canvas c, Paint pen, String code) {
        pen.setStyle(Paint.Style.FILL);
        switch (code) {
            case "FI": c.drawColor(W); cross(c, pen, 0xFF003783, 38, 50, 11, 63); return true;
            case "SE": c.drawColor(0xFF006AA7); cross(c, pen, Y, 38, 50, 10, 63); return true;
            case "DK": c.drawColor(0xFFC60C30); cross(c, pen, W, 38, 50, 8, 63); return true;
            case "NO": case "IS": {
                boolean no = "NO".equals(code);
                c.drawColor(no ? R : B);
                cross(c, pen, W, 38, 50, 13, 63);
                cross(c, pen, no ? N : R, 38, 50, 7, 63);
                return true;
            }
            case "CH": c.drawColor(R); cross(c, pen, W, 50, 50, 9, 29); return true;
            case "JP": c.drawColor(W); pen.setColor(0xFFBC002D); c.drawCircle(50, 50, 27, pen); return true;
            case "CA":
                c.drawColor(R);
                box(c, pen, W, 24, 0, 76, 100);
                pen.setColor(R);
                c.drawCircle(50, 50, 15, pen);
                return true;
            case "TR":
                c.drawColor(R);
                pen.setColor(W);
                c.drawCircle(42, 50, 24, pen);
                pen.setColor(R);
                c.drawCircle(48, 50, 19, pen);
                pen.setColor(W);
                c.drawCircle(68, 50, 8, pen);
                return true;
            case "GB":
                c.drawColor(N);
                for (int i = 0; i < 2; i++) {
                    c.save();
                    c.rotate(i == 0 ? 33 : -33, 50, 50);
                    box(c, pen, W, -30, 40, 130, 60);
                    box(c, pen, R, -30, 46, 130, 54);
                    c.restore();
                }
                cross(c, pen, W, 50, 50, 15, 50);
                cross(c, pen, R, 50, 50, 9, 50);
                return true;
            case "US":
                c.drawColor(W);
                for (int i = 0; i < 13; i += 2) box(c, pen, R, 0, i * 100f / 13f, 100, (i + 1) * 100f / 13f);
                box(c, pen, N, 0, 0, 52, 700f / 13f);
                return true;
            case "CZ": {
                c.drawColor(W);
                box(c, pen, R, 0, 50, 100, 100);
                Path tri = new Path();
                tri.moveTo(0, 0);
                tri.lineTo(53, 50);
                tri.lineTo(0, 100);
                tri.close();
                pen.setColor(N);
                c.drawPath(tri, pen);
                return true;
            }
            case "ES":
                c.drawColor(R);
                box(c, pen, Y, 0, 25, 100, 75);
                return true;
            case "SG":
                c.drawColor(W);
                box(c, pen, R, 0, 0, 100, 50);
                pen.setColor(W);
                c.drawCircle(28, 28, 14, pen);
                pen.setColor(R);
                c.drawCircle(34, 28, 13, pen);
                return true;
            case "AE":
                c.drawColor(W);
                box(c, pen, G, 0, 0, 100, 33);
                box(c, pen, K, 0, 67, 100, 100);
                box(c, pen, R, 0, 0, 26, 100);
                return true;
            default:
                return false;
        }
    }

    private static void glyph(Canvas c, Paint pen, String code) {
        String text = letters(code);
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(K);
        pen.setTextSize(82f);
        Rect bounds = new Rect();
        pen.getTextBounds(text, 0, text.length(), bounds);
        float zoom = bounds.height() > 0 ? 105f / bounds.height() : 1f;
        c.save();
        c.translate(50f, 50f);
        c.scale(zoom, zoom);
        c.drawText(text, -bounds.exactCenterX(), -bounds.exactCenterY(), pen);
        c.restore();
    }

    private static void globe(Context context, Canvas c, Paint pen, boolean dark) {
        pen.setStyle(Paint.Style.FILL);
        pen.setColor(dark ? 0xFF16262C : 0xFFE5F2EC);
        c.drawCircle(SIZE / 2f, SIZE / 2f, SIZE / 2f - 2f, pen);
        int id = context.getResources().getIdentifier("line_globe", "drawable", context.getPackageName());
        if (id == 0) return;
        Drawable d = context.getDrawable(id);
        if (d == null) return;
        d = d.mutate();
        d.setTint(dark ? 0xFF4BF0AE : 0xFF047552);
        int inset = SIZE / 4;
        d.setBounds(inset, inset, SIZE - inset, SIZE - inset);
        d.draw(c);
    }
}
