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
    private static final int PICK = 1, PREPARE = 2, PICK_NODES = 4;
    static final int BTN_PRIMARY = 1, BTN_SECONDARY = 2, BTN_TONAL = 3,
        BTN_DANGER_OUTLINED = 4, BTN_DANGER_FILLED = 5, BTN_WARNING_TONAL = 6;
    private static final int STATE_IDLE = 0, STATE_OK = 1, STATE_WARN = 2, STATE_ERROR = 3;
    private LinearLayout page, statusCard, openSection, connectionSection, poolSection;
    private View statusDot, serverDivider, optionsDivider;
    private TextView status, stateHint, errorBanner, emptyServersHint, selectionInfo,
        poolTitle, desktopHelp, serversLabel, dnsNote;
    private Button connect, cancelSwitch, stop, replace, forget, usb, check, promote, remove;
    AlertDialog preview;
    private int importId;
    private Recovery.Change switching;
    private CheckPanel checks;
    private UsbPanel mobile;
    private OpenPanel nodes;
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

    static String t(String russian, String english) { return Lang.t(russian, english); }

    void notice(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    int dp(int value) {
        return (int) (value * getResources().getDisplayMetrics().density);
    }

    private boolean isDark() {
        return darkSurface;
    }

    private int pageBgColor() { return isDark() ? 0xFF101318 : 0xFFF3F5F8; }
    private int cardBgColor() { return isDark() ? 0xFF1A1F27 : 0xFFFFFFFF; }
    private int cardStrokeColor() { return isDark() ? 0xFF2C3440 : 0xFFDCE2EA; }
    int primaryTextColor() { return isDark() ? 0xFFF1F4F9 : 0xFF141923; }
    int mutedColor() { return isDark() ? 0xFFB4C0D0 : 0xFF4B5565; }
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
        return t("неизвестна", "unknown");
    }

    private int statusState(String text, boolean isImporting, boolean isStarting) {
        if (isImporting || isStarting) return STATE_WARN;
        if (text == null) return STATE_IDLE;
        if (text.contains("DNS через туннель работает")) return STATE_OK;
        if (text.contains("не запущен") || text.contains("отозвал") || text.contains("Ошибка")
                || text.contains("не подтвержд") || text.contains("устарел") || text.contains("приостановлен")
                || text.contains("не найден") || text.contains("не отвечает"))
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

    Button button(LinearLayout parent, String text, Runnable action) {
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

    void styleButton(Button b, int style) {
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

    TextView label(LinearLayout parent, String text, int size) {
        TextView view = new TextView(this);
        view.setTextSize(size);
        view.setText(text);
        view.setTextColor(primaryTextColor());
        view.setLineSpacing(0f, 1.25f);
        view.setPadding(0, dp(4), 0, dp(4));
        parent.addView(view);
        return view;
    }

    TextView heading(LinearLayout parent, String text, int size) {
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

    void styleInput(EditText field) {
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

    void styleCheckBox(CheckBox box) {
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
        // The header and the open mode stay above the private pool.
        page.addView(hasVault ? connectionSection : poolSection, 2);
        page.addView(hasVault ? poolSection : connectionSection, 3);
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        TunnelService.loadLanguage(this);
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
        LinearLayout titleRow = new LinearLayout(this);
        titleRow.setGravity(Gravity.CENTER_VERTICAL);
        headerSection.addView(titleRow);
        TextView title = heading(titleRow, "Workbench VPN", 24);
        title.setPadding(0, dp(2), 0, dp(10));
        title.setLayoutParams(new LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f));
        // Each language names the other one, so the switch is readable to those who need it.
        Button language = button(titleRow, t("English", "Русский"), () -> {
            if (preview != null || checks.isOpen() || mobile.isOpen()) return;
            TunnelService.saveLanguage(this, !Lang.english);
            recreate();
        });
        language.setLayoutParams(new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT));
        styleButton(language, BTN_SECONDARY);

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

        openSection = card();
        nodes = new OpenPanel(this, openSection);

        poolSection = card();
        poolTitle = heading(poolSection, t("Импорт пула", "Import a pool"), 16);
        desktopHelp = label(poolSection,
            t("В Proxy Workbench на компьютере сохраните зашифрованный файл .pwb "
                + "и перенесите его на телефон. Нажмите «Открыть файл», "
                + "введите фразу, проверьте серверы и укажите свой публичный IPv4 DNS. Для импорта интернет не нужен.",
                "In Proxy Workbench on a computer, save an encrypted .pwb file and move it to the phone. Tap "
                    + "“Open a file”, enter the phrase, review the servers and enter your public IPv4 DNS. The "
                    + "import works offline."), 14);
        replace = button(poolSection, t("Открыть файл", "Open a file"), () -> {
            if (!idle() || importing || vaultError || preview != null) return;
            lastError = null;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*")
                .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_LOCAL_ONLY, true);
            try { startActivityForResult(i, PICK); }
            catch (Exception ex) {
                lastError = t("Нет системного приложения для открытия файла.", "There is no system app that can open a file.");
                notice(t("Нет системного приложения для открытия файла", "There is no system app that can open a file"));
                refresh();
            }
        });
        TextView poolHint = label(poolSection, t("Поддерживаются от 1 до 8 своих серверов Trojan/TLS в файле PWB или TXT. "
            + "Чтобы изменить пул, режим сети или резервирование, отключите VPN.",
            "A PWB or TXT file holds 1 to 8 of your own Trojan/TLS servers. Disconnect before you change "
                + "the pool, the network mode or the backup."), 13);
        poolHint.setTextColor(mutedColor());
        poolHint.setPadding(0, dp(8), 0, dp(4));
        promote = button(poolSection, t("Сделать первым", "Move to the top"), () -> edit(Pool.Edit.MOVE_FIRST));
        remove = button(poolSection, t("Исключить сервер", "Remove the server"), () -> edit(Pool.Edit.REMOVE));
        forget = button(poolSection, t("Удалить пул", "Delete the pool"), () -> {
            if (!idle() || importing || preview != null || (vault == null && !vaultError)) return;
            Vault original = vault;
            boolean hadError = vaultError;
            AlertDialog window = new AlertDialog.Builder(this)
                .setMessage(t("Удалить серверы и ключ шифрования на устройстве?",
                    "Delete the servers and the encryption key from this device?"))
                .setNegativeButton(t("Отмена", "Cancel"), null)
                .setPositiveButton(t("Удалить", "Delete"), null).create();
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
                    notice(t("Пул и ключ шифрования удалены", "The pool and its key are deleted"));
                } catch (Exception ex) {
                    failure = t("Не удалось удалить локальные данные. Повторите попытку.",
                        "The local data could not be deleted. Try again.");
                    notice(t("Не удалось удалить локальные данные", "The local data could not be deleted"));
                }
                load();
                if (failure != null && !vaultError) {
                    lastError = failure;
                    refresh();
                }
            });
        });

        connectionSection = card();
        heading(connectionSection, t("Сервер и подключение", "Server and connection"), 16);
        emptyServersHint = label(connectionSection, t("Список серверов появится после импорта файла.",
            "The servers appear here after you import a file."), 14);
        emptyServersHint.setTextColor(mutedColor());
        selectionInfo = label(connectionSection, "", 14);
        selectionInfo.setPadding(0, dp(6), 0, dp(4));
        stop = button(connectionSection, t("Отключить", "Disconnect"), () -> startService(
            new Intent(this, TunnelService.class).setAction(TunnelService.STOP)));
        cancelSwitch = button(connectionSection, t("Отменить переход", "Cancel the switch"), () -> {
            Recovery<?> controls = TunnelService.controls(vault);
            if (controls != null) controls.cancelManual();
        });
        connect = button(connectionSection, t("Подключить", "Connect"), this::request);
        checks = new CheckPanel(this);
        check = button(connectionSection, t("Проверить пул без VPN", "Check the pool without VPN"), () -> {
            if (vault != null && idle() && !importing && preview == null) {
                boolean mobileOnly = cellularOnly.isChecked();
                checks.open(vault, mobileOnly, index -> {
                    lastCheckedIndex = index;
                    lastCheckedCellular = mobileOnly;
                    options.check(index + 1);
                    notice(t("После проверки без VPN отмечен №", "Selected after a check without VPN: No. ") + (index + 1)
                        + t(". Для запуска нажмите «Подключить»", ". Tap “Connect” to start"));
                    refresh();
                });
            }
        });
        serverDivider = divider(connectionSection);
        serversLabel = label(connectionSection, t("Серверы пула", "Servers"), 13);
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
        backup.setText(t("Если проверка DNS не пройдёт, разрешаю пробовать другие серверы этого пула по порядку",
            "If the DNS check fails, try the other servers of this pool in order"));
        styleCheckBox(backup);
        connectionSection.addView(backup);
        cellularOnly = new CheckBox(this);
        cellularOnly.setSaveEnabled(false);
        cellularOnly.setFilterTouchesWhenObscured(true);
        cellularOnly.setText(t("Только на мобильной сети до отключения VPN. На любом Wi-Fi и других сетях "
            + "трафик приложений под VPN блокируется без выхода напрямую. Когда мобильный интернет станет основным, "
            + "VPN автоматически проверит DNS и продолжит работу. Возможна плата за трафик.",
            "Mobile data only until you disconnect. On Wi-Fi and other networks the covered apps are "
                + "blocked and never go out directly. When mobile data becomes the default network, the VPN "
                + "checks DNS and continues. Data charges may apply."));
        styleCheckBox(cellularOnly);
        connectionSection.addView(cellularOnly);
        split = new CheckBox(this);
        split.setSaveEnabled(false);
        split.setFilterTouchesWhenObscured(true);
        split.setText(t("Только выбранные приложения на этот сеанс", "Only selected apps in this session"));
        styleCheckBox(split);
        connectionSection.addView(split);
        packages = new EditText(this);
        packages.setHint(t("1–8 имён пакетов через запятую, например org.example.app",
            "1–8 package names separated by commas, for example org.example.app"));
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
        TextView trafficNote = label(connectionSection, t("По умолчанию через VPN идут IPv4 и IPv6 всех других приложений. "
            + "После отключения трафик идёт как обычно.",
            "By default the VPN carries IPv4 and IPv6 of all other apps. After you disconnect, traffic "
                + "flows as usual."), 13);
        trafficNote.setTextColor(mutedColor());
        trafficNote.setPadding(0, dp(10), 0, dp(4));
        dnsNote = label(connectionSection, t("Проверка DNS по TCP через выбранный сервер при подключении и каждые 15 минут. "
            + "При автоматическом восстановлении повтор через 15 минут или при возвращении сети. "
            + "При ручном переходе — одна попытка. До успешной проверки трафик заблокирован.",
            "DNS is checked over TCP through the selected server when you connect and every 15 minutes. "
                + "Automatic recovery tries again after 15 minutes or when the network returns. A manual "
                + "switch makes one attempt. Traffic is blocked until a check succeeds."), 13);
        dnsNote.setTextColor(mutedColor());

        LinearLayout usbSection = card();
        heading(usbSection, t("Дополнительно", "More"), 16);
        mobile = new UsbPanel(this);
        usb = button(usbSection, t("Мобильный прокси по USB", "Mobile proxy over USB"), () -> {
            if (idle() && !importing && preview == null) mobile.open();
        });
        TextView usbNote = label(usbSection, t("Для одного своего HTTPS-сервиса. Отключите VPN и используйте мобильную сеть.",
            "For one HTTPS service of your own. Disconnect the VPN and use mobile data. This screen is "
                + "in Russian."), 13);
        usbNote.setTextColor(mutedColor());

        TextView footer = label(page, "Workbench VPN " + appVersion() + " · GPL-3.0 · Mihomo 1.19.35", 13);
        footer.setGravity(Gravity.CENTER_HORIZONTAL);
        footer.setPadding(0, dp(16), 0, dp(8));
        footer.setTextColor(mutedColor());
        nodes.load();
        load();
    }

    @Override protected void onStart() {
        super.onStart();
        TunnelService.changed = this::refresh;
        TunnelService.look();
        refresh();
    }

    @Override protected void onPause() {
        importId++;
        importing = false;
        lastCheckedIndex = -1;
        dismissPreview();
        checks.stop();
        mobile.stop();
        nodes.stop();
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
            lastError = t("Сохранённый пул не читается. Нажмите «Удалить пул», затем откройте файл заново.",
                "The saved pool cannot be read. Tap “Delete the pool”, then open the file again.");
            notice(t("Пул не читается. Удалите и импортируйте заново",
                "The pool cannot be read. Delete it and import it again"));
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

    boolean idle() {
        return TunnelService.active < 0 && pending == null && !TunnelService.starting()
            && !checks.isOpen() && !mobile.isOpen() && !nodes.isBusy();
    }

    void dismissPreview() {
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
        String action = from == index ? t("Повторить №", "Retry No. ") : t("Перейти на №", "Switch to No. ");
        AlertDialog window = new AlertDialog.Builder(this).setTitle(t("Проверка сервера без отключения VPN", "Check a server without disconnecting"))
            .setMessage(t("Сейчас №", "Now No. ") + (from + 1) + "  " + vault.pool.nodes.get(from).label()
                + t("\nВыбран №", "\nSelected No. ") + (index + 1) + "  " + vault.pool.nodes.get(index).label()
                + "\nDNS  " + vault.dns + TunnelService.appDetails()
                + t("\n\nТекущие соединения закроются. Трафик останется заблокирован до успешной проверки DNS. "
                + "При ошибке или отмене после запуска нужен ручной выбор. Автоповтора не будет.",
                    "\n\nCurrent connections will close. Traffic stays blocked until DNS is checked. After an "
                        + "error or a cancellation you choose again yourself, there is no automatic retry.")
                + (controls.cellularOnly ? t("\nТолько мобильная сеть.", "\nMobile data only.") : t("\nОсновная сеть телефона.", "\nThe phone’s default network."))
                + (TunnelService.usesBackup ? t(" После успеха резерв разрешён.", " Backup servers are allowed after success.") : t(" Резерв выключен.", " Backup servers are off.")))
            .setNegativeButton(t("Отмена", "Cancel"), null).setPositiveButton(action + (index + 1), null).create();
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
                notice(t("Состояние VPN изменилось. Проверьте выбор сервера",
                    "The VPN state changed. Check the selected server"));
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
        AlertDialog window = new AlertDialog.Builder(this).setTitle(t("Изменение пула", "Change the pool"))
            .setMessage(change.preview + "\nDNS  " + original.dns
                + t("\n\nVPN останется выключен. Резерв, режим сети и приложения нужно будет выбрать заново.",
                    "\n\nThe VPN stays off. You will choose backup, network mode and apps again."))
            .setNegativeButton(t("Отмена", "Cancel"), null).setPositiveButton(t("Сохранить", "Save"), null).create();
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
                notice(t("Пул сохранён. Выбран первый сервер", "The pool is saved. The first server is selected"));
            } catch (Exception failed) {
                failure = t("Сохранение не подтверждено. Проверьте список серверов.",
                    "Saving was not confirmed. Check the list of servers.");
                notice(t("Сохранение не подтверждено. Проверьте список серверов",
                    "Saving was not confirmed. Check the list of servers"));
            }
            load();
            if (failure != null && !vaultError) {
                lastError = failure;
                refresh();
            }
        });
    }

    void refresh() {
        if (refreshing) return;
        refreshing = true;
        try {
            // An open session blocks the controls of the private pool like any other running step.
            boolean openUp = TunnelService.openSession() && TunnelService.active >= 0;
            boolean up = TunnelService.active >= 0 && !openUp;
            boolean busy = pending != null || TunnelService.starting() || importing || openUp;
            nodes.refresh(openUp, !openUp && !idle() || importing || up);
            Recovery<?> controls = TunnelService.controls(vault);
            boolean staleSwitch = switching != null && (controls == null || !controls.valid(switching));
            if (busy || staleSwitch || up && switching == null) dismissPreview();
            if (up || openUp) {
                lastError = null;
                lastCheckedIndex = -1;
            }
            orderSections(vault != null);
            boolean hasVault = vault != null;
            poolTitle.setText(hasVault ? t("Пул серверов", "Server pool") : t("Импорт пула", "Import a pool"));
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
            int shown = up ? TunnelService.active : -1;
            if (lastActive != shown) {
                lastActive = shown;
                if (up && hasVault && lastActive < vault.pool.nodes.size()) options.check(lastActive + 1);
                else if (!up) {
                    backup.setChecked(false);
                    cellularOnly.setChecked(false);
                }
            }
            int choice = options.getCheckedRadioButtonId() - 1;
            updateOptionStyles(choice, up);
            String primaryStatus = TunnelService.status == null ? "" : TunnelService.status;
            String statusDetails = (hasVault && !openUp ? "\nDNS  " + vault.dns : "") + TunnelService.appDetails();
            int state = statusState(primaryStatus, importing, pending != null || TunnelService.starting());
            primaryStatus = Lang.status(primaryStatus);
            if (openUp && !importing) {
                Health health = TunnelService.health;
                primaryStatus = health.line();
                state = health.good() ? health.cut ? STATE_WARN : STATE_OK : health.busy() || health.state == Health.State.NO_NETWORK
                    ? STATE_WARN : STATE_ERROR;
            }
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
                stateHint.setText(t("Чтение выбранного файла…", "Reading the file…"));
                stateHint.setTextColor(primaryTextColor());
            } else if (openUp) {
                stateHint.setVisibility(View.GONE);
            } else if (!up && (pending != null || TunnelService.starting())) {
                stateHint.setVisibility(View.VISIBLE);
                stateHint.setText(t("Подготовка подключения…", "Preparing the connection…"));
                stateHint.setTextColor(primaryTextColor());
            } else if (!hasVault) {
                stateHint.setVisibility(View.VISIBLE);
                stateHint.setText(t("Включите «Открытый интернет» ниже или импортируйте свой пул серверов.",
                    "Turn on the open internet mode below, or import your own pool of servers."));
                stateHint.setTextColor(mutedColor());
            } else if (!up) {
                stateHint.setVisibility(View.VISIBLE);
                stateHint.setText(t("Пул загружен (серверов: ", "Pool loaded (servers: ") + vault.pool.nodes.size()
                    + t("). Выберите сервер, при необходимости проверьте пул без VPN и нажмите «Подключить».",
                        "). Select a server, check the pool without VPN if you like, and tap “Connect”."));
                stateHint.setTextColor(mutedColor());
            } else {
                stateHint.setVisibility(View.GONE);
            }
            if (!hasVault) {
                selectionInfo.setVisibility(View.GONE);
            } else {
                selectionInfo.setVisibility(View.VISIBLE);
                if (choice < 0 || choice >= vault.pool.nodes.size()) {
                    selectionInfo.setText(t("Выберите сервер из списка.", "Select a server."));
                    selectionInfo.setTextColor(warningColor());
                } else {
                    String nodeLabel = vault.pool.nodes.get(choice).label();
                    if (up) {
                        selectionInfo.setText((choice == TunnelService.active ? t("Активный сервер: №", "Active server: No. ") : t("Для перехода выбран №", "Selected for the switch: No. "))
                            + (choice + 1) + " · " + nodeLabel);
                        selectionInfo.setTextColor(primaryTextColor());
                    } else if (lastCheckedIndex == choice && lastCheckedCellular == cellularOnly.isChecked()) {
                        selectionInfo.setText(t("Выбран №", "Selected No. ") + (choice + 1) + " · " + nodeLabel
                            + t("\nDNS подтверждён без VPN в этом сеансе. Подключение проверит DNS через туннель.",
                                "\nDNS was confirmed without VPN in this session. Connecting checks it through the tunnel."));
                        selectionInfo.setTextColor(okColor());
                    } else {
                        selectionInfo.setText(t("Выбран №", "Selected No. ") + (choice + 1) + " · " + nodeLabel);
                        selectionInfo.setTextColor(primaryTextColor());
                    }
                }
            }
            connect.setText(!up ? t("Подключить", "Connect") :
                choice == TunnelService.active ? t("Переподключить и проверить", "Reconnect and check") : t("Переключить сервер", "Switch server"));
            connect.setEnabled(choice >= 0 && hasVault && !busy && (!up || controls != null && controls.canSelect()));
            cancelSwitch.setVisibility(controls != null && controls.checkingManually() ? View.VISIBLE : View.GONE);
            stop.setVisibility(up ? View.VISIBLE : View.GONE);
            boolean multiple = hasVault && vault.pool.nodes.size() > 1;
            promote.setVisibility(multiple ? View.VISIBLE : View.GONE);
            remove.setVisibility(multiple ? View.VISIBLE : View.GONE);
            promote.setEnabled(!up && !busy && choice > 0);
            remove.setEnabled(!up && !busy && choice >= 0);
            replace.setEnabled(!up && !busy && !vaultError);
            replace.setText(hasVault ? t("Заменить пул", "Replace the pool") : t("Открыть файл", "Open a file"));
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
            packages.setError(t("Введите 1–8 разных имён доступных приложений через запятую. "
                + "Сам VPN и приложения с общим UID выбрать нельзя",
                "Enter 1–8 different names of installed apps separated by commas. This VPN and apps with a "
                    + "shared UID cannot be selected"));
            packages.requestFocus();
            return;
        }
        packages.setError(null);
        if (!request.split) {
            prepare(request);
            return;
        }
        AlertDialog window = new AlertDialog.Builder(this).setTitle(t("VPN на один сеанс", "VPN for one session"))
            .setMessage(t("Через VPN пойдут только эти приложения. Остальной трафик идёт как обычно, "
                + "без защиты и блокировки этим VPN. Подтверждение действует 5 минут.\n\n",
                "Only these apps use the VPN. Other traffic flows as usual, neither protected nor blocked by "
                    + "it. The approval is valid for 5 minutes.\n\n") + request.names()
                + t("\n\nСервер №", "\n\nServer No. ") + (index + 1) + "  " + vault.pool.nodes.get(index).label()
                + "\nDNS  " + vault.dns
                + (request.cellularOnly ? t("\nТолько мобильная сеть.", "\nMobile data only.") : t("\nОсновная сеть телефона.", "\nThe phone’s default network."))
                + (request.backup ? t(" Резерв разрешён.", " Backup servers are allowed.") : t(" Резерв выключен.", " Backup servers are off.")))
            .setNegativeButton(t("Отмена", "Cancel"), null).setPositiveButton(t("Подключить выбранные", "Connect the selected apps"), null).create();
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

    /** The panel has already confirmed the exact saved choice. */
    void start(VpnRequest request) {
        if (!idle() || importing) return;
        ask(request);
    }

    private void prepare(VpnRequest request) {
        if (!idle() || importing || vault == null) return;
        try {
            request.confirm(vault.identity(), options.getCheckedRadioButtonId() - 1, backup.isChecked(),
                cellularOnly.isChecked(), split.isChecked(), packages.getText().toString(),
                SystemClock.elapsedRealtime(), new AndroidApps(this));
        } catch (Exception stale) {
            lastError = t("Выбор устарел. Проверьте сервер и приложения заново.",
                "The selection is out of date. Check the server and the apps again.");
            notice(t("Выбор устарел. Проверьте сервер и приложения заново",
                "The selection is out of date. Check the server and the apps again"));
            refresh();
            return;
        }
        ask(request);
    }

    private void ask(VpnRequest request) {
        lastError = null;
        pending = request;
        refresh();
        try {
            Intent permission = VpnService.prepare(this);
            if (permission != null) startActivityForResult(permission, PREPARE);
            else begin();
        } catch (Exception ex) {
            pending = null;
            lastError = t("Невозможно запросить разрешение VPN.", "The VPN permission cannot be requested.");
            refresh();
            notice(t("Невозможно запросить VPN", "The VPN permission cannot be requested"));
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
            lastError = t("Не удалось запустить VPN.", "The VPN could not start.");
            notice(t("Не удалось запустить VPN", "The VPN could not start"));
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
                lastError = t("Разрешение VPN не выдано. Нажмите «Подключить» и подтвердите запрос в Android.",
                    "The VPN permission was not given. Start again and confirm the Android request.");
                notice(t("Для подключения снова нажмите кнопку и подтвердите VPN в Android",
                    "To connect, tap the button again and confirm the VPN in Android"));
                refresh();
            }
        }
        boolean links = request == PICK_NODES;
        if (request != PICK && !links || result != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        if (!"content".equals(uri.getScheme())) {
            lastError = t("Выберите локальный файл через системный проводник.",
                "Choose a local file in the system file picker.");
            notice(t("Выберите локальный файл через системный проводник",
                "Choose a local file in the system file picker"));
            refresh();
            return;
        }
        if (!idle() || importing || vaultError && !links || preview != null) return;
        Vault original = vault;
        int id = ++importId;
        importing = true;
        lastError = null;
        refresh();
        new Thread(() -> {
            try {
                PoolFile file;
                try (InputStream input = getContentResolver().openInputStream(uri)) {
                    file = new PoolFile(input, links);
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
                    if (file.open != null) nodes.review(file.open, null);
                    else if (file.plain == null) unlock(file, links);
                    else review(file.plain, false);
                });
            } catch (Exception ex) {
                runOnUiThread(() -> {
                    if (id != importId) return;
                    importing = false;
                    lastError = t("Файл не принят. Проверьте формат (.pwb или .txt), размер (до 4 КБ) и дубли серверов.",
                        "The file was not accepted. Check its format (.pwb or .txt), its size and repeated servers.");
                    refresh();
                    notice(t("Файл не принят. Проверьте формат, размер и дубли серверов",
                        "The file was not accepted. Check its format, size and repeated servers"));
                });
            }
        }).start();
    }

    void pickNodes() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*")
            .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_LOCAL_ONLY, true);
        try { startActivityForResult(i, PICK_NODES); }
        catch (Exception missing) {
            notice(t("Нет системного приложения для открытия файла", "There is no system app that can open a file"));
        }
    }

    /** A version 1 pool belongs to the private servers unless the user is adding nodes. */
    private void unlock(PoolFile file, boolean links) {
        Vault original = vault;
        EditText password = new EditText(this);
        password.setHint(t("Фраза для передачи пула", "Transfer phrase"));
        password.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_PASSWORD
            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS);
        password.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        password.setSaveEnabled(false);
        password.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        password.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
        password.setFilterTouchesWhenObscured(true);
        styleInput(password);
        AlertDialog window = new AlertDialog.Builder(this).setTitle(t("Защищённый пул", "Protected pool"))
            .setMessage(t("Введите фразу, заданную при экспорте. Затем проверьте список серверов и DNS.",
                "Enter the phrase you set during the export. Then review the servers."))
            .setView(dialogInput(password)).setNegativeButton(t("Отмена", "Cancel"), null)
            .setPositiveButton(t("Расшифровать", "Unlock"), null).create();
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
                password.setError(t("Нужно от 16 до 128 символов", "Enter 16 to 128 characters"));
                return;
            }
            char[] chars = new char[length];
            password.getText().getChars(0, length, chars, 0);
            password.getText().clear();
            password.setEnabled(false);
            open.setEnabled(false);
            open.setText(t("Проверка…", "Checking…"));
            new Thread(() -> {
                Pool result = null;
                String nodeText = null;
                try {
                    if (file.version == 2) nodeText = file.unlockOpen(chars);
                    else result = file.unlock(chars);
                } catch (Exception failed) { /* The field below reports it. */ }
                Pool pool = result;
                String text = pool != null && links ? pool.text : nodeText;
                runOnUiThread(() -> {
                    if (preview != window || !window.isShowing() || vault != original || !idle()) return;
                    if (pool == null && text == null) {
                        open.setText(t("Расшифровать", "Unlock"));
                        open.setEnabled(true);
                        password.setEnabled(true);
                        password.setError(t("Неверная фраза или файл повреждён", "Wrong phrase or damaged file"));
                    } else {
                        dismissPreview();
                        if (text != null) nodes.review(text, null);
                        else review(pool, true);
                    }
                });
            }).start();
        });
    }

    private void review(Pool pool, boolean encrypted) {
        if (isFinishing() || isDestroyed() || !idle() || preview != null) return;
        Vault original = vault;
        StringBuilder text = new StringBuilder(encrypted ? t("Защищённый файл расшифрован. ", "The protected file is unlocked. ")
            : t("Открытый TXT содержит пароли. ", "The open TXT contains passwords. "));
        text.append(t("Подтверждаю право использовать эти серверы и DNS. "
            + "Сохранённый пул будет заменён. VPN останется выключен.\n",
            "I confirm that I may use these servers and this DNS. The saved pool will be replaced. The "
                + "VPN stays off.\n"));
        for (Pool.Node n : pool.nodes) text.append("\n").append(n.label());
        EditText dns = new EditText(this);
        dns.setHint(t("Ваш DNS · публичный IPv4", "Your DNS · public IPv4"));
        dns.setInputType(InputType.TYPE_CLASS_PHONE);
        dns.setSingleLine(true);
        dns.setSaveEnabled(false);
        dns.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        dns.setFilterTouchesWhenObscured(true);
        styleInput(dns);
        if (vault != null) dns.setText(vault.dns);
        AlertDialog confirm = new AlertDialog.Builder(this).setTitle(t("Проверка серверов", "Review the servers"))
            .setMessage(text).setView(dialogInput(dns)).setNegativeButton(t("Отмена", "Cancel"), null)
            .setPositiveButton(t("Подтверждаю", "Confirm"), null).create();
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
                notice(t("Пул сохранён. Выбран первый сервер", "The pool is saved. The first server is selected"));
            } catch (IllegalArgumentException ex) {
                dns.setError(t("Нужен публичный IPv4 без порта", "Enter a public IPv4 without a port"));
                dns.requestFocus();
            } catch (Exception ex) {
                notice(t("Не удалось подтвердить сохранение пула", "Saving the pool was not confirmed"));
                load();
                if (!vaultError) {
                    lastError = t("Не удалось подтвердить сохранение пула. Проверьте список серверов.",
                        "Saving the pool was not confirmed. Check the list of servers.");
                    refresh();
                }
            }
        });
    }
}
