// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.content.res.ColorStateList;
import android.graphics.Color;
import android.graphics.Insets;
import android.graphics.Typeface;
import android.graphics.drawable.GradientDrawable;
import android.graphics.drawable.RippleDrawable;
import android.net.Uri;
import android.net.VpnService;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputType;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.text.style.RelativeSizeSpan;
import android.text.style.StyleSpan;
import android.view.DisplayCutout;
import android.view.Gravity;
import android.view.View;
import android.view.WindowInsets;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.InputStream;

public final class MainActivity extends Activity {
    private static final int PICK = 1, PREPARE = 2;
    private static final int BTN_PRIMARY = 1, BTN_SECONDARY = 2, BTN_TONAL = 3,
        BTN_DANGER_OUTLINED = 4, BTN_DANGER_FILLED = 5, BTN_WARNING_TONAL = 6;
    private static final int STATE_IDLE = 0, STATE_OK = 1, STATE_WARN = 2, STATE_ERROR = 3;
    private LinearLayout page, statusCard, connectionSection, poolSection;
    private View statusDot, serverDivider, optionsDivider;
    private TextView status, stateHint, errorBanner, emptyServersHint, selectionInfo,
        poolTitle, desktopHelp, serversLabel, dnsNote;
    private Button connect, cancelSwitch, stop, replace, forget, usb, check, promote, remove;
    private AlertDialog preview;
    private int importId;
    private Recovery.Change switching;
    private CheckPanel checks;
    private UsbPanel mobile;
    private RadioGroup options;
    private Vault vault;
    private int lastActive = -1;
    private int lastCheckedIndex = -1;
    private boolean lastCheckedCellular;
    private int sectionOrder = -1;
    private boolean darkSurface;
    private boolean vaultError, importing, refreshing;
    private String lastError;
    private VpnRequest pending;
    private CheckBox backup, cellularOnly, split;
    private EditText packages;

    private void notice(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private int dp(int value) {
        return (int) (value * getResources().getDisplayMetrics().density);
    }

    private boolean isDark() {
        return darkSurface;
    }

    private int pageBgColor() { return isDark() ? 0xFF101318 : 0xFFF3F5F8; }
    private int cardBgColor() { return isDark() ? 0xFF1A1F27 : 0xFFFFFFFF; }
    private int cardStrokeColor() { return isDark() ? 0xFF2C3440 : 0xFFDCE2EA; }
    private int primaryTextColor() { return isDark() ? 0xFFF1F4F9 : 0xFF141923; }
    private int mutedColor() { return isDark() ? 0xFFB4C0D0 : 0xFF4B5565; }
    private int disabledTextColor() { return isDark() ? 0xFF7D899C : 0xFF687385; }
    private int dividerColor() { return isDark() ? 0xFF2A313C : 0xFFE5E9F0; }
    private int accentColor() { return isDark() ? 0xFF7CACF8 : 0xFF0B57D0; }
    private int errorColor() { return isDark() ? 0xFFF2B8B5 : 0xFFB3261E; }
    private int errorSurfaceColor() { return isDark() ? 0xFF2D1918 : 0xFFFCEEEE; }
    private int errorBorderColor() { return isDark() ? 0xFF6E3430 : 0xFFEAB7B4; }
    private int warningColor() { return isDark() ? 0xFFFFCA6A : 0xFF8A5300; }
    private int okColor() { return isDark() ? 0xFF8BD8A4 : 0xFF1B6B3A; }

    private GradientDrawable roundedBox(int fill, int stroke, int radiusDp) {
        GradientDrawable bg = new GradientDrawable();
        bg.setCornerRadius(dp(radiusDp));
        bg.setColor(fill);
        if (stroke != 0) bg.setStroke(Math.max(1, dp(1)), stroke);
        return bg;
    }

    private String appVersion() {
        try {
            String version = getPackageManager().getPackageInfo(getPackageName(), 0).versionName;
            if (version != null && !version.trim().isEmpty()) return version.trim();
        } catch (Exception ignored) { }
        return "неизвестна";
    }

    private int statusState(String text, boolean isImporting, boolean isStarting) {
        if (isImporting || isStarting) return STATE_WARN;
        if (text == null) return STATE_IDLE;
        if (text.contains("DNS через туннель работает")) return STATE_OK;
        if (text.contains("не запущен") || text.contains("отозвал") || text.contains("Ошибка")
                || text.contains("не подтвержд") || text.contains("устарел") || text.contains("приостановлен"))
            return STATE_ERROR;
        if (text.contains("Проверка") || text.contains("заблокирован")
                || text.contains("Ожидание") || text.contains("Пауза"))
            return STATE_WARN;
        return STATE_IDLE;
    }

    private int stateColor(int state) {
        if (state == STATE_OK) return okColor();
        if (state == STATE_ERROR) return errorColor();
        if (state == STATE_WARN) return warningColor();
        return primaryTextColor();
    }

    private void updateStatusCard(int state) {
        Object tag = statusCard.getTag();
        if (tag instanceof Integer && (Integer) tag == state) return;
        statusCard.setTag(state);
        int fill, stroke, dot;
        if (state == STATE_OK) {
            fill = isDark() ? 0xFF15271D : 0xFFEDF7F0;
            stroke = isDark() ? 0xFF28523A : 0xFFBCE0C6;
            dot = okColor();
        } else if (state == STATE_WARN) {
            fill = isDark() ? 0xFF2B2213 : 0xFFFEF6E7;
            stroke = isDark() ? 0xFF5E471F : 0xFFF0D5A0;
            dot = warningColor();
        } else if (state == STATE_ERROR) {
            fill = errorSurfaceColor();
            stroke = errorBorderColor();
            dot = errorColor();
        } else {
            fill = cardBgColor();
            stroke = cardStrokeColor();
            dot = mutedColor();
        }
        statusCard.setBackground(roundedBox(fill, stroke, 14));
        GradientDrawable circle = new GradientDrawable();
        circle.setShape(GradientDrawable.OVAL);
        circle.setColor(dot);
        statusDot.setBackground(circle);
    }

    private LinearLayout card() {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(16), dp(16), dp(16), dp(16));
        box.setBackground(roundedBox(cardBgColor(), cardStrokeColor(), 14));
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(12);
        box.setLayoutParams(params);
        page.addView(box);
        return box;
    }

    private Button button(LinearLayout parent, String text, Runnable action) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setFilterTouchesWhenObscured(true);
        b.setStateListAnimator(null);
        b.setElevation(0f);
        b.setMinHeight(dp(48));
        b.setMinimumHeight(dp(48));
        b.setPadding(dp(16), dp(12), dp(16), dp(12));
        b.setTextSize(15);
        b.setLineSpacing(0f, 1.15f);
        b.setGravity(Gravity.CENTER);
        b.setOnClickListener(v -> action.run());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(8);
        b.setLayoutParams(params);
        parent.addView(b);
        return b;
    }

    private void styleButton(Button b, int style) {
        boolean enabled = b.isEnabled();
        int key = style * 2 + (enabled ? 1 : 0);
        Object tag = b.getTag();
        if (tag instanceof Integer && (Integer) tag == key) return;
        b.setTag(key);
        int fill, stroke, text, ripple;
        boolean bold = true;
        if (!enabled) {
            fill = isDark() ? 0xFF232933 : 0xFFE8ECF1;
            stroke = isDark() ? 0xFF323B48 : 0xFFD5DCE6;
            text = disabledTextColor();
            ripple = 0;
        } else if (style == BTN_PRIMARY) {
            fill = accentColor();
            stroke = 0;
            text = isDark() ? 0xFF062E6F : 0xFFFFFFFF;
            ripple = isDark() ? 0x33000000 : 0x33FFFFFF;
        } else if (style == BTN_TONAL) {
            fill = isDark() ? 0xFF1E2D45 : 0xFFE8F0FE;
            stroke = isDark() ? 0xFF34507A : 0xFFC6DAF8;
            text = isDark() ? 0xFFA8C7FA : 0xFF0B57D0;
            ripple = isDark() ? 0x26A8C7FA : 0x1F0B57D0;
        } else if (style == BTN_DANGER_OUTLINED) {
            fill = cardBgColor();
            stroke = isDark() ? 0xFF6E3430 : 0xFFE5B4B0;
            text = errorColor();
            ripple = isDark() ? 0x26F2B8B5 : 0x1AB3261E;
        } else if (style == BTN_DANGER_FILLED) {
            fill = errorColor();
            stroke = 0;
            text = isDark() ? 0xFF601410 : 0xFFFFFFFF;
            ripple = isDark() ? 0x33000000 : 0x33FFFFFF;
        } else if (style == BTN_WARNING_TONAL) {
            fill = isDark() ? 0xFF2C2211 : 0xFFFEF5E4;
            stroke = isDark() ? 0xFF664B1A : 0xFFE8C67D;
            text = isDark() ? 0xFFFFD993 : 0xFF6B3F00;
            ripple = isDark() ? 0x26FFD993 : 0x1F8A5300;
        } else {
            fill = cardBgColor();
            stroke = isDark() ? 0xFF3C4656 : 0xFFC4CEDB;
            text = primaryTextColor();
            ripple = isDark() ? 0x22FFFFFF : 0x14000000;
        }
        GradientDrawable bg = roundedBox(fill, stroke, 10);
        b.setBackground(enabled ? new RippleDrawable(ColorStateList.valueOf(ripple), bg, null) : bg);
        b.setTextColor(text);
        b.setTypeface(Typeface.DEFAULT, bold ? Typeface.BOLD : Typeface.NORMAL);
    }

    private TextView label(LinearLayout parent, String text, int size) {
        TextView view = new TextView(this);
        view.setTextSize(size);
        view.setText(text);
        view.setTextColor(primaryTextColor());
        view.setLineSpacing(0f, 1.25f);
        view.setPadding(0, dp(4), 0, dp(4));
        parent.addView(view);
        return view;
    }

    private TextView heading(LinearLayout parent, String text, int size) {
        TextView view = label(parent, text, size);
        view.setTypeface(view.getTypeface(), Typeface.BOLD);
        view.setLineSpacing(0f, 1.15f);
        view.setAccessibilityHeading(true);
        return view;
    }

    private View divider(LinearLayout parent) {
        View line = new View(this);
        line.setBackgroundColor(dividerColor());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, Math.max(1, dp(1)));
        params.topMargin = dp(12);
        params.bottomMargin = dp(8);
        line.setLayoutParams(params);
        parent.addView(line);
        return line;
    }

    private void styleInput(EditText field) {
        field.setMinHeight(dp(48));
        field.setMinimumHeight(dp(48));
        field.setPadding(dp(12), dp(10), dp(12), dp(10));
        field.setTextSize(15);
        field.setTextColor(primaryTextColor());
        field.setHintTextColor(mutedColor());
        field.setBackground(roundedBox(cardBgColor(), cardStrokeColor(), 10));
    }

    private LinearLayout dialogInput(EditText field) {
        LinearLayout box = new LinearLayout(this);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(dp(24), dp(12), dp(24), dp(4));
        box.addView(field, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        return box;
    }

    private void styleCheckBox(CheckBox box) {
        box.setMinHeight(dp(48));
        box.setMinimumHeight(dp(48));
        box.setPadding(dp(8), dp(10), dp(8), dp(10));
        box.setTextSize(14);
        box.setLineSpacing(0f, 1.25f);
        box.setTextColor(primaryTextColor());
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.topMargin = dp(4);
        box.setLayoutParams(params);
    }

    private void updateOptionStyles(int choice, boolean up) {
        for (int i = 0; i < options.getChildCount(); i++) {
            View child = options.getChildAt(i);
            if (!(child instanceof RadioButton)) continue;
            RadioButton row = (RadioButton) child;
            boolean selected = i == choice;
            boolean enabled = row.isEnabled();
            row.setTextColor(enabled ? primaryTextColor() : disabledTextColor());
            row.setTypeface(Typeface.DEFAULT, selected ? Typeface.BOLD : Typeface.NORMAL);
            int key = (selected ? 4 : 0) + (up ? 2 : 0) + (enabled ? 1 : 0);
            Object tag = row.getTag();
            if (tag instanceof Integer && (Integer) tag == key) continue;
            row.setTag(key);
            int fill, stroke;
            if (selected) {
                if (up) {
                    fill = isDark() ? 0xFF15271D : 0xFFEDF7F0;
                    stroke = isDark() ? 0xFF2E6B47 : 0xFF8CCAA0;
                } else {
                    fill = isDark() ? 0xFF1C2B42 : 0xFFEEF4FE;
                    stroke = isDark() ? 0xFF4A72B0 : 0xFFA4C2F4;
                }
            } else {
                fill = isDark() ? 0xFF202630 : 0xFFF6F8FB;
                stroke = dividerColor();
            }
            row.setBackground(roundedBox(fill, stroke, 10));
        }
    }

    private void orderSections(boolean hasVault) {
        int target = hasVault ? 1 : 0;
        if (sectionOrder == target) return;
        sectionOrder = target;
        page.removeView(connectionSection);
        page.removeView(poolSection);
        if (hasVault) {
            page.addView(connectionSection, 1);
            page.addView(poolSection, 2);
        } else {
            page.addView(poolSection, 1);
            page.addView(connectionSection, 2);
        }
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        darkSurface = Color.luminance(new TextView(this).getCurrentTextColor()) >= 0.5f;
        ScrollView scroll = new ScrollView(this);
        scroll.setBackgroundColor(pageBgColor());
        scroll.setFillViewport(true);
        scroll.setClipToPadding(false);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        page.setPadding(dp(16), dp(16), dp(16), dp(24));
        scroll.addView(page);
        scroll.setOnApplyWindowInsetsListener((v, insets) -> {
            int left, top, right, bottom;
            if (Build.VERSION.SDK_INT >= 30) {
                Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout() | WindowInsets.Type.ime());
                left = bars.left;
                top = bars.top;
                right = bars.right;
                bottom = bars.bottom;
            } else {
                left = insets.getSystemWindowInsetLeft();
                top = insets.getSystemWindowInsetTop();
                right = insets.getSystemWindowInsetRight();
                bottom = insets.getSystemWindowInsetBottom();
                DisplayCutout cutout = insets.getDisplayCutout();
                if (cutout != null) {
                    left = Math.max(left, cutout.getSafeInsetLeft());
                    top = Math.max(top, cutout.getSafeInsetTop());
                    right = Math.max(right, cutout.getSafeInsetRight());
                    bottom = Math.max(bottom, cutout.getSafeInsetBottom());
                }
            }
            v.setPadding(left, top, right, bottom);
            return insets;
        });
        setContentView(scroll);

        LinearLayout headerSection = new LinearLayout(this);
        headerSection.setOrientation(LinearLayout.VERTICAL);
        page.addView(headerSection);
        TextView title = heading(headerSection, "Личные серверы", 24);
        title.setPadding(0, dp(2), 0, dp(10));

        statusCard = new LinearLayout(this);
        statusCard.setOrientation(LinearLayout.VERTICAL);
        statusCard.setPadding(dp(16), dp(14), dp(16), dp(14));
        headerSection.addView(statusCard, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        LinearLayout statusRow = new LinearLayout(this);
        statusRow.setOrientation(LinearLayout.HORIZONTAL);
        statusRow.setGravity(Gravity.CENTER_VERTICAL);
        statusCard.addView(statusRow, new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        statusDot = new View(this);
        statusDot.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        LinearLayout.LayoutParams dotParams = new LinearLayout.LayoutParams(dp(10), dp(10));
        dotParams.rightMargin = dp(10);
        statusRow.addView(statusDot, dotParams);
        status = new TextView(this);
        status.setTextSize(16);
        status.setLineSpacing(0f, 1.25f);
        status.setTextColor(primaryTextColor());
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        statusRow.addView(status, new LinearLayout.LayoutParams(
            0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        stateHint = label(statusCard, "", 14);
        stateHint.setPadding(0, dp(6), 0, 0);
        stateHint.setTextColor(mutedColor());

        errorBanner = new TextView(this);
        errorBanner.setTextSize(14);
        errorBanner.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        errorBanner.setLineSpacing(0f, 1.25f);
        errorBanner.setTextColor(errorColor());
        errorBanner.setPadding(dp(14), dp(12), dp(14), dp(12));
        errorBanner.setBackground(roundedBox(errorSurfaceColor(), errorBorderColor(), 10));
        errorBanner.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        errorBanner.setVisibility(View.GONE);
        LinearLayout.LayoutParams errorParams = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        errorParams.topMargin = dp(10);
        headerSection.addView(errorBanner, errorParams);
        updateStatusCard(STATE_IDLE);

        poolSection = card();
        poolTitle = heading(poolSection, "Импорт пула", 16);
        desktopHelp = label(poolSection,
            "В Proxy Workbench на компьютере сохраните зашифрованный файл .pwb "
                + "и перенесите его на телефон. Нажмите «Открыть файл», "
                + "введите фразу, проверьте серверы и укажите свой публичный IPv4 DNS. Для импорта интернет не нужен.", 14);
        replace = button(poolSection, "Открыть файл", () -> {
            if (!idle() || importing || vaultError || preview != null) return;
            lastError = null;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*")
                .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_LOCAL_ONLY, true);
            try { startActivityForResult(i, PICK); }
            catch (Exception ex) {
                lastError = "Нет системного приложения для открытия файла.";
                notice("Нет системного приложения для открытия файла");
                refresh();
            }
        });
        TextView poolHint = label(poolSection, "Поддерживаются от 1 до 8 своих серверов Trojan/TLS в файле PWB или TXT. "
            + "Чтобы изменить пул, режим сети или резервирование, отключите VPN.", 13);
        poolHint.setTextColor(mutedColor());
        poolHint.setPadding(0, dp(8), 0, dp(4));
        promote = button(poolSection, "Сделать первым", () -> edit(Pool.Edit.MOVE_FIRST));
        remove = button(poolSection, "Исключить сервер", () -> edit(Pool.Edit.REMOVE));
        forget = button(poolSection, "Удалить пул", () -> {
            if (!idle() || importing || preview != null || (vault == null && !vaultError)) return;
            Vault original = vault;
            boolean hadError = vaultError;
            AlertDialog window = new AlertDialog.Builder(this)
                .setMessage("Удалить серверы и ключ шифрования на устройстве?")
                .setNegativeButton("Отмена", null)
                .setPositiveButton("Удалить", null).create();
            preview = window;
            window.setOnDismissListener(d -> { if (preview == window) preview = null; });
            window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
            window.show();
            window.getButton(AlertDialog.BUTTON_NEGATIVE).setFilterTouchesWhenObscured(true);
            Button approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
            approve.setFilterTouchesWhenObscured(true);
            approve.setOnClickListener(v -> {
                if (preview != window || !window.isShowing() || !idle() || importing
                        || vault != original || vaultError != hadError) return;
                dismissPreview();
                String failure = null;
                try {
                    Vault.clear(this);
                    notice("Пул и ключ шифрования удалены");
                } catch (Exception ex) {
                    failure = "Не удалось удалить локальные данные. Повторите попытку.";
                    notice("Не удалось удалить локальные данные");
                }
                load();
                if (failure != null && !vaultError) {
                    lastError = failure;
                    refresh();
                }
            });
        });

        connectionSection = card();
        heading(connectionSection, "Сервер и подключение", 16);
        emptyServersHint = label(connectionSection, "Список серверов появится после импорта файла.", 14);
        emptyServersHint.setTextColor(mutedColor());
        selectionInfo = label(connectionSection, "", 14);
        selectionInfo.setPadding(0, dp(6), 0, dp(4));
        stop = button(connectionSection, "Отключить", () -> startService(
            new Intent(this, TunnelService.class).setAction(TunnelService.STOP)));
        cancelSwitch = button(connectionSection, "Отменить переход", () -> {
            Recovery<?> controls = TunnelService.controls(vault);
            if (controls != null) controls.cancelManual();
        });
        connect = button(connectionSection, "Подключить", this::request);
        checks = new CheckPanel(this);
        check = button(connectionSection, "Проверить пул без VPN", () -> {
            if (vault != null && idle() && !importing && preview == null) {
                boolean mobileOnly = cellularOnly.isChecked();
                checks.open(vault, mobileOnly, index -> {
                    lastCheckedIndex = index;
                    lastCheckedCellular = mobileOnly;
                    options.check(index + 1);
                    notice("После проверки без VPN отмечен №" + (index + 1)
                        + ". Для запуска нажмите «Подключить»");
                    refresh();
                });
            }
        });
        serverDivider = divider(connectionSection);
        serversLabel = label(connectionSection, "Серверы пула", 13);
        serversLabel.setTypeface(Typeface.DEFAULT, Typeface.BOLD);
        serversLabel.setTextColor(mutedColor());
        serversLabel.setAccessibilityHeading(true);
        options = new RadioGroup(this);
        options.setSaveFromParentEnabled(false);
        options.setOnCheckedChangeListener((group, id) -> {
            if (!refreshing) refresh();
        });
        connectionSection.addView(options);
        optionsDivider = divider(connectionSection);
        backup = new CheckBox(this);
        backup.setSaveEnabled(false);
        backup.setFilterTouchesWhenObscured(true);
        backup.setText("Если проверка DNS не пройдёт, разрешаю пробовать другие серверы этого пула по порядку");
        styleCheckBox(backup);
        connectionSection.addView(backup);
        cellularOnly = new CheckBox(this);
        cellularOnly.setSaveEnabled(false);
        cellularOnly.setFilterTouchesWhenObscured(true);
        cellularOnly.setText("Только на мобильной сети до отключения VPN. На любом Wi-Fi и других сетях "
            + "трафик приложений под VPN блокируется без выхода напрямую. Когда мобильный интернет станет основным, "
            + "VPN автоматически проверит DNS и продолжит работу. Возможна плата за трафик.");
        styleCheckBox(cellularOnly);
        connectionSection.addView(cellularOnly);
        split = new CheckBox(this);
        split.setSaveEnabled(false);
        split.setFilterTouchesWhenObscured(true);
        split.setText("Только выбранные приложения на этот сеанс");
        styleCheckBox(split);
        connectionSection.addView(split);
        packages = new EditText(this);
        packages.setHint("1–8 имён пакетов через запятую, например org.example.app");
        packages.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            | InputType.TYPE_TEXT_VARIATION_URI);
        packages.setSaveEnabled(false);
        packages.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        packages.setFilterTouchesWhenObscured(true);
        styleInput(packages);
        LinearLayout.LayoutParams pkgParams = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        pkgParams.topMargin = dp(6);
        packages.setLayoutParams(pkgParams);
        packages.setVisibility(View.GONE);
        connectionSection.addView(packages);
        split.setOnCheckedChangeListener((box, selected) -> {
            if (!selected) {
                packages.setError(null);
                packages.setText("");
            }
            packages.setVisibility(selected ? View.VISIBLE : View.GONE);
        });
        cellularOnly.setOnCheckedChangeListener((box, selected) -> {
            checks.stop();
            if (lastCheckedIndex >= 0 && lastCheckedCellular != selected) lastCheckedIndex = -1;
            if (!refreshing) refresh();
        });
        TextView trafficNote = label(connectionSection, "По умолчанию через VPN идут IPv4 и IPv6 всех других приложений. "
            + "После отключения трафик идёт как обычно.", 13);
        trafficNote.setTextColor(mutedColor());
        trafficNote.setPadding(0, dp(10), 0, dp(4));
        dnsNote = label(connectionSection, "Проверка DNS по TCP через выбранный сервер при подключении и каждые 15 минут. "
            + "При автоматическом восстановлении повтор через 15 минут или при возвращении сети. "
            + "При ручном переходе — одна попытка. До успешной проверки трафик заблокирован.", 13);
        dnsNote.setTextColor(mutedColor());

        LinearLayout usbSection = card();
        heading(usbSection, "Дополнительно", 16);
        mobile = new UsbPanel(this);
        usb = button(usbSection, "Мобильный прокси по USB", () -> {
            if (idle() && !importing && preview == null) mobile.open();
        });
        TextView usbNote = label(usbSection, "Для одного своего HTTPS-сервиса. Отключите VPN и используйте мобильную сеть.", 13);
        usbNote.setTextColor(mutedColor());

        TextView footer = label(page, "Workbench VPN " + appVersion() + " · GPL-3.0 · Mihomo 1.19.35", 13);
        footer.setGravity(Gravity.CENTER_HORIZONTAL);
        footer.setPadding(0, dp(16), 0, dp(8));
        footer.setTextColor(mutedColor());
        load();
    }

    @Override protected void onStart() {
        super.onStart();
        TunnelService.changed = this::refresh;
        refresh();
    }

    @Override protected void onPause() {
        importId++;
        importing = false;
        lastCheckedIndex = -1;
        dismissPreview();
        checks.stop();
        mobile.stop();
        super.onPause();
    }

    @Override protected void onStop() {
        TunnelService.changed = null;
        super.onStop();
    }

    private void load() {
        dismissPreview();
        checks.stop();
        vault = null;
        vaultError = false;
        lastError = null;
        lastCheckedIndex = -1;
        refreshing = true;
        backup.setChecked(false);
        cellularOnly.setChecked(false);
        split.setChecked(false);
        options.clearCheck();
        options.removeAllViews();
        refreshing = false;
        try { vault = Vault.load(this); }
        catch (Exception ex) {
            vaultError = true;
            lastError = "Сохранённый пул не читается. Нажмите «Удалить пул», затем откройте файл заново.";
            notice("Пул не читается. Удалите и импортируйте заново");
        }
        if (vault != null) {
            for (int i = 0; i < vault.pool.nodes.size(); i++) {
                RadioButton b = new RadioButton(this);
                b.setId(i + 1);
                b.setText((i + 1) + ". " + vault.pool.nodes.get(i).label());
                b.setFilterTouchesWhenObscured(true);
                b.setMinHeight(dp(48));
                b.setMinimumHeight(dp(48));
                b.setPadding(dp(10), dp(10), dp(12), dp(10));
                b.setTextSize(15);
                b.setLineSpacing(0f, 1.2f);
                b.setTextColor(primaryTextColor());
                RadioGroup.LayoutParams params = new RadioGroup.LayoutParams(
                    RadioGroup.LayoutParams.MATCH_PARENT, RadioGroup.LayoutParams.WRAP_CONTENT);
                params.topMargin = dp(6);
                b.setLayoutParams(params);
                options.addView(b);
            }
            if (!vault.pool.nodes.isEmpty()) {
                int initial = TunnelService.active >= 0 && TunnelService.active < vault.pool.nodes.size()
                    ? TunnelService.active : 0;
                refreshing = true;
                options.check(initial + 1);
                refreshing = false;
            }
        }
        refresh();
    }

    private boolean idle() {
        return TunnelService.active < 0 && pending == null && !TunnelService.starting()
            && !checks.isOpen() && !mobile.isOpen();
    }

    private void dismissPreview() {
        if (preview != null) preview.dismiss();
        preview = null;
        switching = null;
    }

    private void reviewSwitch(int index) {
        Recovery<?> controls = TunnelService.controls(vault);
        Recovery.Change change = controls == null ? null : controls.review(index);
        if (change == null) {
            refresh();
            return;
        }
        int from = change.from.index;
        String action = from == index ? "Повторить №" : "Перейти на №";
        AlertDialog window = new AlertDialog.Builder(this).setTitle("Проверка сервера без отключения VPN")
            .setMessage("Сейчас №" + (from + 1) + "  " + vault.pool.nodes.get(from).label()
                + "\nВыбран №" + (index + 1) + "  " + vault.pool.nodes.get(index).label()
                + "\nDNS  " + vault.dns + TunnelService.appDetails()
                + "\n\nТекущие соединения закроются. Трафик останется заблокирован до успешной проверки DNS. "
                + "При ошибке или отмене после запуска нужен ручной выбор. Автоповтора не будет."
                + (controls.cellularOnly ? "\nТолько мобильная сеть." : "\nОсновная сеть телефона.")
                + (TunnelService.usesBackup ? " После успеха резерв разрешён." : " Резерв выключен."))
            .setNegativeButton("Отмена", null).setPositiveButton(action + (index + 1), null).create();
        switching = change;
        preview = window;
        window.setOnDismissListener(d -> {
            if (preview == window) {
                preview = null;
                switching = null;
            }
        });
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.show();
        Button approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
        approve.setFilterTouchesWhenObscured(true);
        approve.setOnClickListener(v -> {
            if (preview != window || !window.isShowing() || switching != change) return;
            dismissPreview();
            if (TunnelService.controls(vault) != controls || options.getCheckedRadioButtonId() != index + 1
                    || !controls.confirm(change)) {
                refresh();
                notice("Состояние VPN изменилось. Проверьте выбор сервера");
            }
        });
    }

    private void edit(Pool.Edit action) {
        if (!idle() || importing || vault == null || preview != null) return;
        int index = options.getCheckedRadioButtonId() - 1;
        Vault original = vault;
        Pool.Change change;
        try { change = original.pool.new Change(index, action); }
        catch (IllegalArgumentException invalid) { return; }
        AlertDialog window = new AlertDialog.Builder(this).setTitle("Изменение пула")
            .setMessage(change.preview + "\nDNS  " + original.dns
                + "\n\nVPN останется выключен. Резерв, режим сети и приложения нужно будет выбрать заново.")
            .setNegativeButton("Отмена", null).setPositiveButton("Сохранить", null).create();
        preview = window;
        window.setOnDismissListener(d -> { if (preview == window) preview = null; });
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.show();
        Button approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
        approve.setFilterTouchesWhenObscured(true);
        approve.setOnClickListener(v -> {
            if (preview != window || !window.isShowing() || vault != original || !idle()) return;
            dismissPreview();
            String failure = null;
            try {
                Vault.save(this, original, change.result, original.dns);
                notice("Пул сохранён. Выбран первый сервер");
            } catch (Exception failed) {
                failure = "Сохранение не подтверждено. Проверьте список серверов.";
                notice("Сохранение не подтверждено. Проверьте список серверов");
            }
            load();
            if (failure != null && !vaultError) {
                lastError = failure;
                refresh();
            }
        });
    }

    private void refresh() {
        if (refreshing) return;
        refreshing = true;
        try {
            boolean up = TunnelService.active >= 0;
            boolean busy = pending != null || TunnelService.starting() || importing;
            Recovery<?> controls = TunnelService.controls(vault);
            boolean staleSwitch = switching != null && (controls == null || !controls.valid(switching));
            if (busy || staleSwitch || up && switching == null) dismissPreview();
            if (up) {
                lastError = null;
                lastCheckedIndex = -1;
            }
            orderSections(vault != null);
            boolean hasVault = vault != null;
            poolTitle.setText(hasVault ? "Пул серверов" : "Импорт пула");
            desktopHelp.setTextColor(hasVault ? mutedColor() : primaryTextColor());
            emptyServersHint.setVisibility(hasVault ? View.GONE : View.VISIBLE);
            serverDivider.setVisibility(hasVault ? View.VISIBLE : View.GONE);
            serversLabel.setVisibility(hasVault ? View.VISIBLE : View.GONE);
            optionsDivider.setVisibility(hasVault ? View.VISIBLE : View.GONE);
            dnsNote.setVisibility(hasVault ? View.VISIBLE : View.GONE);
            check.setVisibility(!up && hasVault ? View.VISIBLE : View.GONE);
            check.setEnabled(!busy);
            if (up || busy) checks.stop();
            usb.setEnabled(!up && !busy);
            if (!usb.isEnabled()) mobile.stop();
            backup.setVisibility(hasVault && vault.pool.nodes.size() > 1 ? View.VISIBLE : View.GONE);
            backup.setEnabled(!up && !busy);
            backup.setTextColor(backup.isEnabled() ? primaryTextColor() : disabledTextColor());
            if (up) backup.setChecked(TunnelService.usesBackup);
            cellularOnly.setVisibility(hasVault ? View.VISIBLE : View.GONE);
            cellularOnly.setEnabled(!up && !busy);
            cellularOnly.setTextColor(cellularOnly.isEnabled() ? primaryTextColor() : disabledTextColor());
            if (up) cellularOnly.setChecked(TunnelService.usesCellularOnly);
            if (up) split.setChecked(false);
            split.setVisibility(!up && hasVault ? View.VISIBLE : View.GONE);
            split.setEnabled(!busy);
            split.setTextColor(split.isEnabled() ? primaryTextColor() : disabledTextColor());
            packages.setVisibility(split.isChecked() && !up ? View.VISIBLE : View.GONE);
            packages.setEnabled(!busy);
            for (int i = 0; i < options.getChildCount(); i++) options.getChildAt(i).setEnabled(!busy);
            if (lastActive != TunnelService.active) {
                lastActive = TunnelService.active;
                if (up && hasVault && lastActive < vault.pool.nodes.size()) options.check(lastActive + 1);
                else if (!up) {
                    backup.setChecked(false);
                    cellularOnly.setChecked(false);
                }
            }
            int choice = options.getCheckedRadioButtonId() - 1;
            updateOptionStyles(choice, up);
            String primaryStatus = TunnelService.status == null ? "" : TunnelService.status;
            String statusDetails = (hasVault ? "\nDNS  " + vault.dns : "") + TunnelService.appDetails();
            int state = statusState(primaryStatus, importing, pending != null || TunnelService.starting());
            updateStatusCard(state);
            SpannableStringBuilder formatted = new SpannableStringBuilder(primaryStatus);
            if (primaryStatus.length() > 0) {
                formatted.setSpan(new StyleSpan(Typeface.BOLD), 0, primaryStatus.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                formatted.setSpan(new ForegroundColorSpan(stateColor(state)), 0, primaryStatus.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            if (statusDetails.length() > 0) {
                int start = formatted.length();
                formatted.append(statusDetails);
                formatted.setSpan(new RelativeSizeSpan(0.86f), start, formatted.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
                formatted.setSpan(new ForegroundColorSpan(mutedColor()), start, formatted.length(),
                    Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            }
            status.setText(formatted);
            boolean showError = !importing && lastError != null;
            errorBanner.setVisibility(showError ? View.VISIBLE : View.GONE);
            if (showError) errorBanner.setText(lastError);
            if (importing) {
                stateHint.setVisibility(View.VISIBLE);
                stateHint.setText("Чтение выбранного файла…");
                stateHint.setTextColor(primaryTextColor());
            } else if (!up && (pending != null || TunnelService.starting())) {
                stateHint.setVisibility(View.VISIBLE);
                stateHint.setText("Подготовка подключения…");
                stateHint.setTextColor(primaryTextColor());
            } else if (!hasVault) {
                stateHint.setVisibility(View.VISIBLE);
                stateHint.setText("Серверы ещё не добавлены.\n"
                    + "1. Откройте файл пула (.pwb или .txt).\n"
                    + "2. Проверьте серверы и выберите свой.\n"
                    + "3. Нажмите «Подключить».");
                stateHint.setTextColor(mutedColor());
            } else if (!up) {
                stateHint.setVisibility(View.VISIBLE);
                stateHint.setText("Пул загружен (серверов: " + vault.pool.nodes.size()
                    + "). Выберите сервер, при необходимости проверьте пул без VPN и нажмите «Подключить».");
                stateHint.setTextColor(mutedColor());
            } else {
                stateHint.setVisibility(View.GONE);
            }
            if (!hasVault) {
                selectionInfo.setVisibility(View.GONE);
            } else {
                selectionInfo.setVisibility(View.VISIBLE);
                if (choice < 0 || choice >= vault.pool.nodes.size()) {
                    selectionInfo.setText("Выберите сервер из списка.");
                    selectionInfo.setTextColor(warningColor());
                } else {
                    String nodeLabel = vault.pool.nodes.get(choice).label();
                    if (up) {
                        selectionInfo.setText((choice == TunnelService.active ? "Активный сервер: №" : "Для перехода выбран №")
                            + (choice + 1) + " · " + nodeLabel);
                        selectionInfo.setTextColor(primaryTextColor());
                    } else if (lastCheckedIndex == choice && lastCheckedCellular == cellularOnly.isChecked()) {
                        selectionInfo.setText("Выбран №" + (choice + 1) + " · " + nodeLabel
                            + "\nDNS подтверждён без VPN в этом сеансе. Подключение проверит DNS через туннель.");
                        selectionInfo.setTextColor(okColor());
                    } else {
                        selectionInfo.setText("Выбран №" + (choice + 1) + " · " + nodeLabel);
                        selectionInfo.setTextColor(primaryTextColor());
                    }
                }
            }
            connect.setText(!up ? "Подключить" :
                choice == TunnelService.active ? "Переподключить и проверить" : "Переключить сервер");
            connect.setEnabled(choice >= 0 && hasVault && !busy && (!up || controls != null && controls.canSelect()));
            cancelSwitch.setVisibility(controls != null && controls.checkingManually() ? View.VISIBLE : View.GONE);
            stop.setVisibility(up ? View.VISIBLE : View.GONE);
            boolean multiple = hasVault && vault.pool.nodes.size() > 1;
            promote.setVisibility(multiple ? View.VISIBLE : View.GONE);
            remove.setVisibility(multiple ? View.VISIBLE : View.GONE);
            promote.setEnabled(!up && !busy && choice > 0);
            remove.setEnabled(!up && !busy && choice >= 0);
            replace.setEnabled(!up && !busy && !vaultError);
            replace.setText(hasVault ? "Заменить пул" : "Открыть файл");
            forget.setVisibility(hasVault || vaultError ? View.VISIBLE : View.GONE);
            forget.setEnabled(!up && !busy && (hasVault || vaultError));
            styleButton(replace, !hasVault && !vaultError ? BTN_PRIMARY : BTN_SECONDARY);
            styleButton(connect, !up && hasVault ? BTN_PRIMARY : (up ? BTN_TONAL : BTN_SECONDARY));
            styleButton(stop, BTN_DANGER_FILLED);
            styleButton(cancelSwitch, BTN_WARNING_TONAL);
            styleButton(check, BTN_SECONDARY);
            styleButton(promote, BTN_SECONDARY);
            styleButton(remove, BTN_DANGER_OUTLINED);
            styleButton(forget, vaultError ? BTN_DANGER_FILLED : BTN_DANGER_OUTLINED);
            styleButton(usb, BTN_SECONDARY);
        } finally {
            refreshing = false;
        }
    }

    private void request() {
        if (vault == null || pending != null || TunnelService.starting() || preview != null) return;
        int index = options.getCheckedRadioButtonId() - 1;
        if (index < 0 || index >= vault.pool.nodes.size()) return;
        if (TunnelService.active >= 0) {
            reviewSwitch(index);
            return;
        }
        if (!idle()) return;
        VpnRequest request;
        try {
            request = new VpnRequest(vault.identity(), index, backup.isChecked(), cellularOnly.isChecked(),
                split.isChecked(), packages.getText().toString(), getPackageName(), android.os.Process.myUid(),
                new AndroidApps(this), SystemClock.elapsedRealtime());
        } catch (Exception invalid) {
            packages.setError("Введите 1–8 разных имён доступных приложений через запятую. "
                + "Сам VPN и приложения с общим UID выбрать нельзя");
            packages.requestFocus();
            return;
        }
        packages.setError(null);
        if (!request.split) {
            prepare(request);
            return;
        }
        AlertDialog window = new AlertDialog.Builder(this).setTitle("VPN на один сеанс")
            .setMessage("Через VPN пойдут только эти приложения. Остальной трафик идёт как обычно, "
                + "без защиты и блокировки этим VPN. Подтверждение действует 5 минут.\n\n" + request.names()
                + "\n\nСервер №" + (index + 1) + "  " + vault.pool.nodes.get(index).label()
                + "\nDNS  " + vault.dns
                + (request.cellularOnly ? "\nТолько мобильная сеть." : "\nОсновная сеть телефона.")
                + (request.backup ? " Резерв разрешён." : " Резерв выключен."))
            .setNegativeButton("Отмена", null).setPositiveButton("Подключить выбранные", null).create();
        preview = window;
        window.setOnDismissListener(d -> { if (preview == window) preview = null; });
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.show();
        Button approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
        approve.setFilterTouchesWhenObscured(true);
        approve.setOnClickListener(v -> {
            if (preview != window || !window.isShowing()) return;
            dismissPreview();
            prepare(request);
        });
    }

    private void prepare(VpnRequest request) {
        if (!idle() || importing || vault == null) return;
        try {
            request.confirm(vault.identity(), options.getCheckedRadioButtonId() - 1, backup.isChecked(),
                cellularOnly.isChecked(), split.isChecked(), packages.getText().toString(),
                SystemClock.elapsedRealtime(), new AndroidApps(this));
        } catch (Exception stale) {
            lastError = "Выбор устарел. Проверьте сервер и приложения заново.";
            notice("Выбор устарел. Проверьте сервер и приложения заново");
            refresh();
            return;
        }
        lastError = null;
        pending = request;
        refresh();
        try {
            Intent permission = VpnService.prepare(this);
            if (permission != null) startActivityForResult(permission, PREPARE);
            else begin();
        } catch (Exception ex) {
            pending = null;
            lastError = "Невозможно запросить разрешение VPN.";
            refresh();
            notice("Невозможно запросить VPN");
        }
    }

    private void begin() {
        if (pending == null) return;
        try {
            TunnelService.enqueue(this, pending);
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS")
                    != PackageManager.PERMISSION_GRANTED)
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 3);
        } catch (Exception ex) {
            lastError = "Не удалось запустить VPN.";
            notice("Не удалось запустить VPN");
        }
        pending = null;
        refresh();
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PREPARE) {
            if (result == RESULT_OK && pending != null) begin();
            else {
                pending = null;
                lastError = "Разрешение VPN не выдано. Нажмите «Подключить» и подтвердите запрос в Android.";
                notice("Для подключения снова нажмите кнопку и подтвердите VPN в Android");
                refresh();
            }
        }
        if (request != PICK || result != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        if (!"content".equals(uri.getScheme())) {
            lastError = "Выберите локальный файл через системный проводник.";
            notice("Выберите локальный файл через системный проводник");
            refresh();
            return;
        }
        if (!idle() || importing || vaultError || preview != null) return;
        Vault original = vault;
        int id = ++importId;
        importing = true;
        lastError = null;
        refresh();
        new Thread(() -> {
            try {
                PoolFile file;
                try (InputStream input = getContentResolver().openInputStream(uri)) {
                    file = new PoolFile(input);
                }
                runOnUiThread(() -> {
                    if (id != importId) return;
                    importing = false;
                    if (vault != original || !idle() || preview != null
                            || isFinishing() || isDestroyed()) {
                        refresh();
                        return;
                    }
                    refresh();
                    if (file.plain == null) unlock(file);
                    else review(file.plain, false);
                });
            } catch (Exception ex) {
                runOnUiThread(() -> {
                    if (id != importId) return;
                    importing = false;
                    lastError = "Файл не принят. Проверьте формат (.pwb или .txt), размер (до 4 КБ) и дубли серверов.";
                    refresh();
                    notice("Файл не принят. Проверьте формат, размер и дубли серверов");
                });
            }
        }).start();
    }

    private void unlock(PoolFile file) {
        Vault original = vault;
        EditText password = new EditText(this);
        password.setHint("Фраза для передачи пула");
        password.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        password.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        password.setSaveEnabled(false);
        password.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        password.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
        password.setFilterTouchesWhenObscured(true);
        styleInput(password);
        AlertDialog window = new AlertDialog.Builder(this).setTitle("Защищённый пул")
            .setMessage("Введите фразу, заданную при экспорте. Затем проверьте список серверов и DNS.")
            .setView(dialogInput(password)).setNegativeButton("Отмена", null)
            .setPositiveButton("Расшифровать", null).create();
        preview = window;
        window.setOnDismissListener(d -> {
            password.getText().clear();
            if (preview == window) preview = null;
        });
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.show();
        Button open = window.getButton(AlertDialog.BUTTON_POSITIVE);
        open.setFilterTouchesWhenObscured(true);
        open.setOnClickListener(v -> {
            if (preview != window || !window.isShowing() || vault != original || !idle() || !open.isEnabled()) return;
            int length = password.length();
            int count = Character.codePointCount(password.getText(), 0, length);
            if (count < 16 || count > 128) {
                password.setError("Нужно от 16 до 128 символов");
                return;
            }
            char[] chars = new char[length];
            password.getText().getChars(0, length, chars, 0);
            password.getText().clear();
            password.setEnabled(false);
            open.setEnabled(false);
            open.setText("Проверка…");
            new Thread(() -> {
                Pool result;
                try { result = file.unlock(chars); }
                catch (Exception failed) { result = null; }
                Pool pool = result;
                runOnUiThread(() -> {
                    if (preview != window || !window.isShowing() || vault != original || !idle()) return;
                    if (pool == null) {
                        open.setText("Расшифровать");
                        open.setEnabled(true);
                        password.setEnabled(true);
                        password.setError("Неверная фраза или файл повреждён");
                    } else {
                        dismissPreview();
                        review(pool, true);
                    }
                });
            }).start();
        });
    }

    private void review(Pool pool, boolean encrypted) {
        if (isFinishing() || isDestroyed() || !idle() || preview != null) return;
        Vault original = vault;
        StringBuilder text = new StringBuilder(encrypted ? "Защищённый файл расшифрован. "
            : "Открытый TXT содержит пароли. ");
        text.append("Подтверждаю право использовать эти серверы и DNS. "
            + "Сохранённый пул будет заменён. VPN останется выключен.\n");
        for (Pool.Node n : pool.nodes) text.append("\n").append(n.label());
        EditText dns = new EditText(this);
        dns.setHint("Ваш DNS · публичный IPv4");
        dns.setInputType(InputType.TYPE_CLASS_PHONE);
        dns.setSingleLine(true);
        dns.setSaveEnabled(false);
        dns.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        dns.setFilterTouchesWhenObscured(true);
        styleInput(dns);
        if (vault != null) dns.setText(vault.dns);
        AlertDialog confirm = new AlertDialog.Builder(this).setTitle("Проверка серверов")
            .setMessage(text).setView(dialogInput(dns)).setNegativeButton("Отмена", null)
            .setPositiveButton("Подтверждаю", null).create();
        preview = confirm;
        confirm.setOnDismissListener(d -> { if (preview == confirm) preview = null; });
        confirm.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        confirm.show();
        Button approve = confirm.getButton(AlertDialog.BUTTON_POSITIVE);
        approve.setFilterTouchesWhenObscured(true);
        approve.setOnClickListener(v -> {
            if (vault != original || !idle() || preview != confirm || !confirm.isShowing()) return;
            dns.setError(null);
            try {
                Vault.save(this, original, pool, dns.getText().toString());
                load();
                notice("Пул сохранён. Выбран первый сервер");
            } catch (IllegalArgumentException ex) {
                dns.setError("Нужен публичный IPv4 без порта");
                dns.requestFocus();
            } catch (Exception ex) {
                notice("Не удалось подтвердить сохранение пула");
                load();
                if (!vaultError) {
                    lastError = "Не удалось подтвердить сохранение пула. Проверьте список серверов.";
                    refresh();
                }
            }
        });
    }
}
