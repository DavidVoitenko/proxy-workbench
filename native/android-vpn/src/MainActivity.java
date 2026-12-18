// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.AlertDialog;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.net.VpnService;
import android.os.Build;
import android.os.Bundle;
import android.os.SystemClock;
import android.text.InputType;
import android.view.View;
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
    private LinearLayout page;
    private TextView status;
    private Button connect, cancelSwitch, stop, replace, forget, usb, check, promote, remove;
    private AlertDialog preview;
    private int importId;
    private Recovery.Change switching;
    private CheckPanel checks;
    private UsbPanel mobile;
    private RadioGroup options;
    private Vault vault;
    private int lastActive = -1;
    private VpnRequest pending;
    private CheckBox backup, cellularOnly, split;
    private EditText packages;

    private void notice(String message) {
        Toast.makeText(this, message, Toast.LENGTH_LONG).show();
    }

    private Button button(String text, Runnable action) {
        Button b = new Button(this);
        b.setText(text);
        b.setAllCaps(false);
        b.setFilterTouchesWhenObscured(true);
        b.setOnClickListener(v -> action.run());
        page.addView(b);
        return b;
    }

    private TextView label(String text, int size) {
        TextView view = new TextView(this);
        view.setTextSize(size);
        view.setText(text);
        view.setPadding(0, 12, 0, 12);
        page.addView(view);
        return view;
    }

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        ScrollView scroll = new ScrollView(this);
        page = new LinearLayout(this);
        page.setOrientation(LinearLayout.VERTICAL);
        int p = (int) (20 * getResources().getDisplayMetrics().density);
        page.setPadding(p, p, p, p);
        scroll.addView(page);
        scroll.setOnApplyWindowInsetsListener((v, insets) -> {
            v.setPadding(insets.getSystemWindowInsetLeft(), insets.getSystemWindowInsetTop(),
                insets.getSystemWindowInsetRight(), insets.getSystemWindowInsetBottom());
            return insets;
        });
        setContentView(scroll);
        label("Личные серверы", 26);
        status = label("", 17);
        label("По умолчанию через VPN идут IPv4 и IPv6 всех других приложений. "
            + "После отключения трафик идёт как обычно.", 15);
        options = new RadioGroup(this);
        options.setSaveFromParentEnabled(false);
        options.setOnCheckedChangeListener((group, id) -> refresh());
        page.addView(options);
        backup = new CheckBox(this);
        backup.setSaveEnabled(false);
        backup.setFilterTouchesWhenObscured(true);
        backup.setText("Если проверка DNS не пройдёт, разрешаю пробовать другие серверы этого пула по порядку");
        page.addView(backup);
        cellularOnly = new CheckBox(this);
        cellularOnly.setSaveEnabled(false);
        cellularOnly.setFilterTouchesWhenObscured(true);
        cellularOnly.setText("Только на мобильной сети до отключения VPN. На любом Wi-Fi и других сетях "
            + "трафик приложений под VPN блокируется без выхода напрямую. Когда мобильный интернет станет основным, "
            + "VPN автоматически проверит DNS и продолжит работу. Возможна плата за трафик.");
        page.addView(cellularOnly);
        split = new CheckBox(this);
        split.setSaveEnabled(false);
        split.setFilterTouchesWhenObscured(true);
        split.setText("Только выбранные приложения на этот сеанс");
        page.addView(split);
        packages = new EditText(this);
        packages.setHint("1–8 имён пакетов через запятую, например org.example.app");
        packages.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            | InputType.TYPE_TEXT_VARIATION_URI);
        packages.setSaveEnabled(false);
        packages.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        packages.setFilterTouchesWhenObscured(true);
        page.addView(packages);
        split.setOnCheckedChangeListener((box, selected) -> {
            if (!selected) {
                packages.setError(null);
                packages.setText("");
            }
            packages.setVisibility(selected ? View.VISIBLE : View.GONE);
        });
        checks = new CheckPanel(this);
        cellularOnly.setOnCheckedChangeListener((box, selected) -> checks.stop());
        check = button("Проверить пул без VPN", () -> {
            if (vault != null && idle() && preview == null)
                checks.open(vault, cellularOnly.isChecked(), index -> options.check(index + 1));
        });
        connect = button("Подключить", this::request);
        cancelSwitch = button("Отменить переход", () -> {
            Recovery<?> controls = TunnelService.controls(vault);
            if (controls != null) controls.cancelManual();
        });
        stop = button("Отключить", () -> startService(
            new Intent(this, TunnelService.class).setAction(TunnelService.STOP)));
        label("Только свои серверы Trojan TLS. Импортируйте защищённый PWB или открытый TXT с 1–8 строками. "
            + "Чтобы изменить пул, режим сети или резервирование, отключите VPN.", 15);
        promote = button("Сделать первым", () -> edit(Pool.Edit.MOVE_FIRST));
        remove = button("Исключить сервер", () -> edit(Pool.Edit.REMOVE));
        replace = button("Открыть файл", () -> {
            if (!idle() || preview != null) return;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).setType("*/*")
                .addCategory(Intent.CATEGORY_OPENABLE).putExtra(Intent.EXTRA_LOCAL_ONLY, true);
            try { startActivityForResult(i, PICK); }
            catch (Exception ex) { notice("Нет системного приложения для открытия файла"); }
        });
        forget = button("Удалить пул", () -> new AlertDialog.Builder(this)
            .setMessage("Удалить серверы и ключ шифрования на устройстве?")
            .setNegativeButton("Отмена", null)
            .setPositiveButton("Удалить", (dialog, id) -> {
                if (!idle() || preview != null) return;
                try { Vault.clear(this); }
                catch (Exception ex) { notice("Не удалось удалить локальные данные"); }
                load();
            }).show());
        label("Проверка DNS по TCP через выбранный сервер при подключении и каждые 15 минут. "
            + "При автоматическом восстановлении повтор через 15 минут или при возвращении сети. "
            + "При ручном переходе — одна попытка. До успешной проверки трафик заблокирован.", 14);
        mobile = new UsbPanel(this);
        usb = button("Мобильный прокси по USB", () -> {
            if (idle() && preview == null) mobile.open();
        });
        label("Для одного своего HTTPS-сервиса. Отключите VPN и используйте мобильную сеть.", 14);
        label("Workbench VPN 0.1 · GPL-3.0 · Mihomo 1.19.35", 13);
        load();
    }

    @Override protected void onStart() {
        super.onStart();
        TunnelService.changed = this::refresh;
        refresh();
    }

    @Override protected void onPause() {
        importId++;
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
        backup.setChecked(false);
        cellularOnly.setChecked(false);
        split.setChecked(false);
        options.clearCheck();
        options.removeAllViews();
        try { vault = Vault.load(this); }
        catch (Exception ex) { notice("Пул не читается. Удалите и импортируйте заново"); }
        if (vault != null) {
            for (int i = 0; i < vault.pool.nodes.size(); i++) {
                RadioButton b = new RadioButton(this);
                b.setId(i + 1);
                b.setText((i + 1) + ". " + vault.pool.nodes.get(i).label());
                b.setFilterTouchesWhenObscured(true);
                options.addView(b);
            }
            options.check(Math.max(0, TunnelService.active) + 1);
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
        if (!idle() || vault == null || preview != null) return;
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
            try {
                Vault.save(this, original, change.result, original.dns);
                notice("Пул сохранён. Выбран первый сервер");
            } catch (Exception failed) {
                notice("Сохранение не подтверждено. Проверьте список серверов");
            }
            load();
        });
    }

    private void refresh() {
        boolean up = TunnelService.active >= 0;
        boolean busy = pending != null || TunnelService.starting();
        Recovery<?> controls = TunnelService.controls(vault);
        boolean staleSwitch = switching != null && (controls == null || !controls.valid(switching));
        if (busy || staleSwitch || up && switching == null) dismissPreview();
        check.setVisibility(!up && vault != null ? View.VISIBLE : View.GONE);
        check.setEnabled(!busy);
        if (up || busy) checks.stop();
        usb.setEnabled(!up && !busy);
        if (!usb.isEnabled()) mobile.stop();
        backup.setVisibility(vault != null && vault.pool.nodes.size() > 1 ? View.VISIBLE : View.GONE);
        backup.setEnabled(!up && !busy);
        if (up) backup.setChecked(TunnelService.usesBackup);
        cellularOnly.setVisibility(vault != null ? View.VISIBLE : View.GONE);
        cellularOnly.setEnabled(!up && !busy);
        if (up) cellularOnly.setChecked(TunnelService.usesCellularOnly);
        if (up) split.setChecked(false);
        split.setVisibility(!up && vault != null ? View.VISIBLE : View.GONE);
        split.setEnabled(!busy);
        packages.setVisibility(split.isChecked() && !up ? View.VISIBLE : View.GONE);
        packages.setEnabled(!busy);
        for (int i = 0; i < options.getChildCount(); i++) options.getChildAt(i).setEnabled(!busy);
        if (lastActive != TunnelService.active) {
            lastActive = TunnelService.active;
            if (up) options.check(lastActive + 1);
            else {
                backup.setChecked(false);
                cellularOnly.setChecked(false);
            }
        }
        int choice = options.getCheckedRadioButtonId() - 1;
        status.setText(TunnelService.status + (vault == null ? "" : "\nDNS  " + vault.dns) + TunnelService.appDetails());
        connect.setText(!up ? "Подключить" :
            choice == TunnelService.active ? "Переподключить и проверить" : "Переключить сервер");
        connect.setEnabled(choice >= 0 && vault != null && !busy && (!up || controls != null && controls.canSelect()));
        cancelSwitch.setVisibility(controls != null && controls.checkingManually() ? View.VISIBLE : View.GONE);
        stop.setVisibility(up ? View.VISIBLE : View.GONE);
        boolean multiple = vault != null && vault.pool.nodes.size() > 1;
        promote.setVisibility(multiple ? View.VISIBLE : View.GONE);
        remove.setVisibility(multiple ? View.VISIBLE : View.GONE);
        promote.setEnabled(!up && !busy && choice > 0);
        remove.setEnabled(!up && !busy && choice >= 0);
        replace.setEnabled(!up && !busy);
        replace.setText(vault == null ? "Открыть файл" : "Заменить пул");
        forget.setEnabled(!up && !busy);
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
        if (!idle() || vault == null) return;
        try {
            request.confirm(vault.identity(), options.getCheckedRadioButtonId() - 1, backup.isChecked(),
                cellularOnly.isChecked(), split.isChecked(), packages.getText().toString(),
                SystemClock.elapsedRealtime(), new AndroidApps(this));
        } catch (Exception stale) {
            notice("Выбор устарел. Проверьте сервер и приложения заново");
            return;
        }
        pending = request;
        refresh();
        try {
            Intent permission = VpnService.prepare(this);
            if (permission != null) startActivityForResult(permission, PREPARE);
            else begin();
        } catch (Exception ex) {
            pending = null;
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
        } catch (Exception ex) { notice("Не удалось запустить VPN"); }
        pending = null;
        refresh();
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PREPARE) {
            if (result == RESULT_OK && pending != null) begin();
            else {
                pending = null;
                notice("Для подключения снова нажмите кнопку и подтвердите VPN в Android");
                refresh();
            }
        }
        if (request != PICK || result != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        if (!"content".equals(uri.getScheme()) || !idle() || preview != null) return;
        Vault original = vault;
        int id = ++importId;
        new Thread(() -> {
            try {
                PoolFile file;
                try (InputStream input = getContentResolver().openInputStream(uri)) {
                    file = new PoolFile(input);
                }
                runOnUiThread(() -> {
                    if (id != importId || vault != original || !idle() || preview != null
                            || isFinishing() || isDestroyed()) return;
                    if (file.plain == null) unlock(file);
                    else review(file.plain, false);
                });
            } catch (Exception ex) {
                runOnUiThread(() -> {
                    if (id == importId) notice("Файл не принят. Проверьте формат, размер и дубли серверов");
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
        AlertDialog window = new AlertDialog.Builder(this).setTitle("Защищённый пул")
            .setMessage("Введите фразу, заданную при экспорте. Затем проверьте список серверов и DNS.")
            .setView(password).setNegativeButton("Отмена", null)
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
        if (vault != null) dns.setText(vault.dns);
        AlertDialog confirm = new AlertDialog.Builder(this).setTitle("Проверка серверов")
            .setMessage(text).setView(dns).setNegativeButton("Отмена", null)
            .setPositiveButton("Подтверждаю", null).create();
        preview = confirm;
        confirm.setOnDismissListener(d -> { if (preview == confirm) preview = null; });
        confirm.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        confirm.show();
        Button approve = confirm.getButton(AlertDialog.BUTTON_POSITIVE);
        approve.setFilterTouchesWhenObscured(true);
        approve.setOnClickListener(v -> {
            if (vault != original || !idle() || preview != confirm || !confirm.isShowing()) return;
            try {
                Vault.save(this, original, pool, dns.getText().toString());
                load();
            } catch (IllegalArgumentException ex) {
                dns.setError("Нужен публичный IPv4 без порта");
            } catch (Exception ex) {
                notice("Не удалось подтвердить сохранение пула");
                load();
            }
        });
    }
}
