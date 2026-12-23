// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.ui;

import android.animation.ValueAnimator;
import android.content.Context;
import android.content.SharedPreferences;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.Shader;
import android.net.TrafficStats;
import android.os.Process;
import android.view.Gravity;
import android.view.View;
import android.view.accessibility.AccessibilityNodeInfo;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.util.Calendar;
import java.util.Locale;
import org.proxyworkbench.vpn.session.Rate;
import org.proxyworkbench.vpn.state.Lang;

/**
 * Single compact traffic card: at rest shows today's total volume and a calm living line;
 * when traffic flows, smoothly crossfades to live download/upload speeds with counting numbers.
 */
public final class Traffic extends LinearLayout {
    private static final float ACTIVE_BYTES_PER_SEC = 6_250f; // ~0.05 Mbit/s
    private static final long FLUSH_DELTA_BYTES = 64L * 1024L;
    private static final String PREF = "traffic", KEY_DAY = "day", KEY_TOTAL = "today_bytes", KEY_LAST = "last_uid_bytes";

    private final Ui ui;
    private final SharedPreferences prefs;
    private final LinearLayout restRow, activeRow;
    private final TextView todayValue, activeToday, downVal, upVal;
    private final Spark spark;
    private final ValueAnimator downAnim, upAnim;
    private float targetDown, shownDown, targetUp, shownUp;
    private long todayBytes, lastUidBytes, savedTotalBytes;
    private int currentDay;
    private boolean modeActive;
    private boolean initialized;

    public Traffic(Ui ui, Runnable onTap) {
        super(ui.activity);
        this.ui = ui;
        prefs = ui.activity.getSharedPreferences(PREF, Context.MODE_PRIVATE);
        setOrientation(VERTICAL);
        Glass.apply(ui, this, Glass.CARD, Ui.RADIUS_CARD);
        int hPad = ui.dp(16);
        int vPad = ui.dp(12);
        setPadding(hPad, vPad, hPad, vPad);
        setMinimumHeight(ui.dp(ui.compact() ? 84 : 92));
        ui.touch(this, onTap);
        setForeground(new android.graphics.drawable.RippleDrawable(
            android.content.res.ColorStateList.valueOf(ui.dark ? 0x2234D399 : 0x18059669),
            null, ui.box(0xFFFFFFFF, 0, Ui.RADIUS_CARD)));
        setAccessibilityDelegate(new AccessibilityDelegate() {
            @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                super.onInitializeAccessibilityNodeInfo(host, info);
                info.setClassName(Button.class.getName());
            }
        });

        LinearLayout header = new LinearLayout(ui.activity);
        header.setOrientation(HORIZONTAL);
        header.setGravity(Gravity.CENTER_VERTICAL);
        header.setBaselineAligned(false);
        addView(header, Ui.wide(0));

        // Rest view: "Сегодня   14 МБ" + quiet subtitle
        restRow = new LinearLayout(ui.activity);
        restRow.setOrientation(VERTICAL);
        LinearLayout restTop = new LinearLayout(ui.activity);
        restTop.setOrientation(HORIZONTAL);
        restTop.setGravity(Gravity.CENTER_VERTICAL);
        TextView todayLabel = ui.type(restTop, Lang.t("ui_today"), ui.compact() ? 15 : 16, 500);
        todayLabel.setTextColor(ui.muted());
        todayLabel.setLayoutParams(new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT));
        todayValue = ui.type(restTop, Lang.t("ui_traffic_quiet"), ui.compact() ? 18 : 20, 750);
        todayValue.setFontFeatureSettings("tnum");
        LayoutParams tvp = new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        tvp.setMarginStart(ui.dp(8));
        todayValue.setLayoutParams(tvp);
        restRow.addView(restTop, Ui.wide(0));
        TextView idleHint = ui.type(restRow, Lang.t("ui_traffic_idle"), 14, 400);
        idleHint.setTextColor(ui.muted());
        idleHint.setPadding(0, ui.dp(2), 0, 0);
        header.addView(restRow, Ui.share());

        // Active view: ↓ Download + ↑ Upload + small "Сегодня · X"
        activeRow = new LinearLayout(ui.activity);
        activeRow.setOrientation(VERTICAL);
        LinearLayout speeds = new LinearLayout(ui.activity);
        boolean stack = ui.large() || (ui.compact() && ui.activity.getResources().getConfiguration().fontScale >= 1.25f);
        speeds.setOrientation(stack ? VERTICAL : HORIZONTAL);
        speeds.setBaselineAligned(false);
        downVal = speedMetric(speeds, false, stack);
        upVal = speedMetric(speeds, true, stack);
        activeRow.addView(speeds, Ui.wide(0));
        activeToday = ui.type(activeRow, "", 14, 400);
        activeToday.setTextColor(ui.muted());
        activeToday.setFontFeatureSettings("tnum");
        activeToday.setPadding(0, ui.dp(2), 0, 0);
        activeRow.setVisibility(GONE);
        header.addView(activeRow, Ui.share());

        ui.arrow(header);

        spark = new Spark(ui);
        LayoutParams sparkLp = new LayoutParams(LayoutParams.MATCH_PARENT, ui.dp(ui.compact() ? 22 : 26));
        sparkLp.topMargin = ui.dp(6);
        addView(spark, sparkLp);

        downAnim = ValueAnimator.ofFloat(0f, 0f);
        downAnim.setDuration(240);
        downAnim.setInterpolator(Ui.EASE);
        downAnim.addUpdateListener(a -> {
            shownDown = (Float) a.getAnimatedValue();
            Ui.put(downVal, formatSpeed(shownDown));
        });

        upAnim = ValueAnimator.ofFloat(0f, 0f);
        upAnim.setDuration(240);
        upAnim.setInterpolator(Ui.EASE);
        upAnim.addUpdateListener(a -> {
            shownUp = (Float) a.getAnimatedValue();
            Ui.put(upVal, formatSpeed(shownUp));
        });

        loadToday();
        updateTodayText();
    }

    private TextView speedMetric(LinearLayout parent, boolean upload, boolean stack) {
        LinearLayout col = new LinearLayout(ui.activity);
        col.setOrientation(HORIZONTAL);
        col.setGravity(Gravity.CENTER_VERTICAL);
        LayoutParams lp = stack ? Ui.wide(upload ? ui.dp(4) : 0) : Ui.share();
        if (!stack && upload) lp.setMarginStart(ui.dp(12));
        parent.addView(col, lp);
        TextView title = ui.type(col, "", 14, 500);
        title.setContentDescription(Face.word(upload ? "upload" : "download"));
        title.setCompoundDrawablesRelative(ui.icon(upload ? "up" : "down", 18, ui.emerald()), null, null, null);
        title.setLayoutParams(new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT));
        TextView value = ui.type(col, "", ui.compact() ? 17 : 19, 750);
        value.setFontFeatureSettings("tnum");
        LayoutParams vp = new LayoutParams(LayoutParams.WRAP_CONTENT, LayoutParams.WRAP_CONTENT);
        vp.setMarginStart(ui.dp(3));
        value.setLayoutParams(vp);
        return value;
    }

    private static int todayKey() {
        Calendar cal = Calendar.getInstance();
        return cal.get(Calendar.YEAR) * 1000 + cal.get(Calendar.DAY_OF_YEAR);
    }

    private void loadToday() {
        int today = todayKey();
        int savedDay = prefs.getInt(KEY_DAY, -1);
        todayBytes = savedDay == today ? Math.max(0L, prefs.getLong(KEY_TOTAL, 0L)) : 0L;
        lastUidBytes = prefs.getLong(KEY_LAST, -1L);
        savedTotalBytes = todayBytes;
        currentDay = today;
        updateTodayBytes(false);
    }

    private void updateTodayBytes(boolean forceSave) {
        int uid = Process.myUid();
        long rx = TrafficStats.getUidRxBytes(uid);
        long tx = TrafficStats.getUidTxBytes(uid);
        if (rx < 0 || tx < 0) return;
        long total = rx + tx;
        int day = todayKey();
        if (day != currentDay) {
            currentDay = day;
            todayBytes = 0L;
            savedTotalBytes = -1L;
        }
        if (lastUidBytes >= 0) {
            long delta = total >= lastUidBytes ? total - lastUidBytes : total; // reboot resets UID counter
            if (delta > 0) todayBytes += delta;
        }
        lastUidBytes = total;
        if (forceSave || Math.abs(todayBytes - savedTotalBytes) >= FLUSH_DELTA_BYTES) {
            savedTotalBytes = todayBytes;
            prefs.edit().putInt(KEY_DAY, currentDay).putLong(KEY_TOTAL, todayBytes).putLong(KEY_LAST, lastUidBytes).apply();
        }
    }

    private String formatToday(long bytes) {
        if (bytes < 1024L) return Lang.t("ui_traffic_quiet");
        if (bytes < 1L << 30) return Lang.size(bytes);
        String code = Lang.t("language_code");
        Locale loc = code.equals("ar") ? Locale.ROOT : Locale.forLanguageTag(code);
        float gb = bytes / (float) (1L << 30);
        return Lang.t("ui_size_gb", Lang.number(String.format(loc, gb < 10f ? "%.1f" : "%.0f", gb))).replace(' ', '\u00A0');
    }

    private static String formatSpeed(float bytesPerSec) {
        String code = Lang.t("language_code");
        Locale loc = code.equals("ar") ? Locale.ROOT : Locale.forLanguageTag(code);
        float value = Math.max(0f, bytesPerSec) * 8f / 1_000_000f;
        return Lang.t("rate_mbit", Lang.number(String.format(loc, value < .05f || value >= 9.95f ? "%.0f" : "%.1f", value))).replace(' ', '\u00A0');
    }

    private void updateTodayText() {
        String formatted = formatToday(todayBytes);
        Ui.put(todayValue, formatted);
        Ui.put(activeToday, Lang.t("ui_today") + " \u00B7 " + formatted);
    }

    public void sample(Rate rate) {
        updateTodayBytes(false);
        updateTodayText();
        float[] down = rate.down();
        float[] up = rate.up();
        float curDown = down[Rate.SIZE - 1];
        float curUp = up[Rate.SIZE - 1];
        boolean nowActive = curDown >= ACTIVE_BYTES_PER_SEC || curUp >= ACTIVE_BYTES_PER_SEC;
        spark.sample(down, up, rate.peak(), nowActive);

        if (!initialized || nowActive != modeActive) {
            boolean animate = initialized && Ui.motion() && isLaidOut() && isShown();
            initialized = true;
            modeActive = nowActive;
            restRow.animate().cancel();
            activeRow.animate().cancel();
            View show = nowActive ? activeRow : restRow;
            View hide = nowActive ? restRow : activeRow;
            if (animate) {
                show.setAlpha(0f);
                show.setVisibility(VISIBLE);
                show.animate().alpha(1f).setDuration(200).setInterpolator(Ui.EASE).start();
                hide.animate().alpha(0f).setDuration(180).setInterpolator(Ui.EASE)
                    .withEndAction(() -> hide.setVisibility(GONE)).start();
            } else {
                show.setAlpha(1f);
                show.setVisibility(VISIBLE);
                hide.setVisibility(GONE);
            }
        }

        if (nowActive) {
            animateSpeed(downAnim, curDown, true);
            animateSpeed(upAnim, curUp, false);
        } else {
            downAnim.cancel();
            upAnim.cancel();
            shownDown = targetDown = 0f;
            shownUp = targetUp = 0f;
        }
        String todayStr = Lang.t("ui_today") + ": " + formatToday(todayBytes);
        setContentDescription(nowActive
            ? Lang.join(todayStr, Face.word("download") + " " + formatSpeed(curDown), Face.word("upload") + " " + formatSpeed(curUp))
            : Lang.join(todayStr, Lang.t("ui_traffic_idle")));
    }

    private void animateSpeed(ValueAnimator anim, float target, boolean isDown) {
        float prevTarget = isDown ? targetDown : targetUp;
        float currentShown = isDown ? shownDown : shownUp;
        if (Math.abs(target - prevTarget) < 1f) return;
        if (isDown) targetDown = target;
        else targetUp = target;
        anim.cancel();
        if (Ui.motion() && isLaidOut() && isShown()) {
            anim.setFloatValues(currentShown, target);
            anim.start();
        } else {
            if (isDown) {
                shownDown = target;
                Ui.put(downVal, formatSpeed(target));
            } else {
                shownUp = target;
                Ui.put(upVal, formatSpeed(target));
            }
        }
    }

    public void stop() {
        updateTodayBytes(true);
        downAnim.cancel();
        upAnim.cancel();
        restRow.animate().cancel();
        activeRow.animate().cancel();
        spark.stop();
    }

    @Override protected void onDetachedFromWindow() {
        stop();
        super.onDetachedFromWindow();
    }

    /** Zero-allocation sparkline driven by the 1 Hz Rate sampler. */
    private static final class Spark extends View {
        private final Ui ui;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final Path path = new Path();
        private final float[] from = new float[Rate.SIZE], to = new float[Rate.SIZE];
        private final ValueAnimator animator = ValueAnimator.ofFloat(0f, 1f);
        private float mix = 1f;
        private boolean ready, flowing;
        private Shader shade;

        Spark(Ui ui) {
            super(ui.activity);
            this.ui = ui;
            setImportantForAccessibility(IMPORTANT_FOR_ACCESSIBILITY_NO);
            paint.setStrokeJoin(Paint.Join.ROUND);
            paint.setStrokeCap(Paint.Cap.ROUND);
            animator.setDuration(300);
            animator.setInterpolator(Ui.EASE);
            animator.addUpdateListener(a -> {
                mix = (Float) a.getAnimatedValue();
                invalidate();
            });
        }

        void sample(float[] down, float[] up, float peak, boolean active) {
            flowing = active;
            animator.cancel();
            float scale = Math.max(1f, peak);
            for (int i = 0; i < Rate.SIZE; i++) {
                from[i] += (to[i] - from[i]) * mix;
                to[i] = Math.max(down[i], up[i]) / scale;
            }
            if (ready && Ui.motion() && isShown()) animator.start();
            else {
                mix = 1f;
                invalidate();
            }
            ready = true;
        }

        void stop() { animator.cancel(); }

        @Override protected void onSizeChanged(int w, int h, int oldW, int oldH) {
            shade = new LinearGradient(0, 0, 0, h, ui.dark ? 0x6600EE88 : 0x5500C87B, 0x0000CB90, Shader.TileMode.CLAMP);
        }

        @Override protected void onDraw(Canvas canvas) {
            int w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0) return;
            float baseLine = h - ui.dp(2);
            float amp = Math.max(1f, h - ui.dp(5));
            float step = w / (float) (Rate.SIZE - 1);
            float last = baseLine;
            path.rewind();
            for (int i = 0; i < Rate.SIZE; i++) {
                float v = from[i] + (to[i] - from[i]) * mix;
                if (!flowing && v < .02f) v = .04f; // subtle calm baseline line at rest
                float y = baseLine - v * amp;
                if (i == 0) path.moveTo(0, y);
                else path.quadTo((i - 1) * step, last, (i - .5f) * step, (last + y) * .5f);
                last = y;
            }
            path.lineTo(w, last);
            paint.setStyle(Paint.Style.STROKE);
            paint.setShader(null);
            paint.setColor(ui.emerald());
            paint.setAlpha(flowing ? 255 : 150);
            paint.setStrokeWidth(ui.dp(2));
            canvas.drawPath(path, paint);
            paint.setAlpha(255);
            path.lineTo(w, h);
            path.lineTo(0, h);
            path.close();
            paint.setShader(shade);
            paint.setStyle(Paint.Style.FILL);
            canvas.drawPath(path, paint);
        }
    }
}
