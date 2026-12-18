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
import android.text.InputType;
import android.view.View;
import android.view.WindowManager;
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
    private Recovery.Change switching;
    private CheckPanel checks;
    private UsbPanel mobile;
    private RadioGroup options;
    private Vault vault;
    private int pending = -1, lastActive = -1;
    private boolean pendingBackup, pendingCellular;
    private byte[] reviewed;
    private CheckBox backup, cellularOnly;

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
        label("Через выбранный сервер пойдёт IPv4 и IPv6 трафик других приложений. "
            + "Если остановить службу, Android вернётся к обычной сети.", 15);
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
        checks = new CheckPanel(this);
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
        label("Только свои серверы Trojan TLS. Импортируйте локальный TXT с 1–8 строками. "
            + "Чтобы изменить пул, режим сети или резервирование, отключите VPN.", 15);
        promote = button("Сделать первым", () -> edit(Pool.Edit.MOVE_FIRST));
        remove = button("Исключить сервер", () -> edit(Pool.Edit.REMOVE));
        replace = button("Открыть файл", () -> {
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
        return TunnelService.active < 0 && pending < 0 && !TunnelService.starting()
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
                + "\nDNS  " + vault.dns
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
                + "\n\nVPN останется выключен. Резерв и режим мобильной сети нужно будет выбрать заново.")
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
        boolean busy = pending >= 0 || TunnelService.starting();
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
        if (lastActive != TunnelService.active) {
            lastActive = TunnelService.active;
            if (up) options.check(lastActive + 1);
            else {
                backup.setChecked(false);
                cellularOnly.setChecked(false);
            }
        }
        int choice = options.getCheckedRadioButtonId() - 1;
        status.setText(TunnelService.status + (vault == null ? "" : "\nDNS  " + vault.dns));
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
        if (vault == null || pending >= 0 || TunnelService.starting() || preview != null) return;
        int index = options.getCheckedRadioButtonId() - 1;
        if (index < 0 || index >= vault.pool.nodes.size()) return;
        if (TunnelService.active >= 0) {
            reviewSwitch(index);
            return;
        }
        pending = index;
        reviewed = vault.identity();
        pendingBackup = backup.isChecked() && vault.pool.nodes.size() > 1;
        pendingCellular = cellularOnly.isChecked();
        refresh();
        try {
            Intent permission = VpnService.prepare(this);
            if (permission != null) startActivityForResult(permission, PREPARE);
            else begin();
        } catch (Exception ex) {
            pending = -1;
            refresh();
            notice("Невозможно запросить VPN");
        }
    }

    private void begin() {
        if (pending < 0) return;
        try {
            TunnelService.enqueue(this, new Intent(this, TunnelService.class)
                .setAction(TunnelService.CONNECT).putExtra(TunnelService.INDEX, pending)
                .putExtra(TunnelService.IDENTITY, reviewed).putExtra(TunnelService.BACKUP, pendingBackup)
                .putExtra(TunnelService.CELLULAR_ONLY, pendingCellular));
            if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission("android.permission.POST_NOTIFICATIONS")
                    != PackageManager.PERMISSION_GRANTED)
                requestPermissions(new String[]{"android.permission.POST_NOTIFICATIONS"}, 3);
        } catch (Exception ex) { notice("Не удалось запустить VPN"); }
        pending = -1;
        refresh();
    }

    @Override protected void onActivityResult(int request, int result, Intent data) {
        super.onActivityResult(request, result, data);
        if (request == PREPARE) {
            if (result == RESULT_OK && pending >= 0) begin();
            else {
                pending = -1;
                notice("Для подключения снова нажмите кнопку и подтвердите VPN в Android");
                refresh();
            }
        }
        if (request != PICK || result != RESULT_OK || data == null || data.getData() == null) return;
        Uri uri = data.getData();
        if (!"content".equals(uri.getScheme())) return;
        Vault original = vault;
        new Thread(() -> {
            try (InputStream input = getContentResolver().openInputStream(uri)) {
                Pool pool = Pool.read(input);
                runOnUiThread(() -> { if (vault == original) review(pool); });
            } catch (Exception ex) {
                runOnUiThread(() -> notice("Файл не принят. Проверьте формат, размер и дубли серверов"));
            }
        }).start();
    }

    private void review(Pool pool) {
        if (isFinishing() || isDestroyed() || !idle() || preview != null) return;
        Vault original = vault;
        StringBuilder text = new StringBuilder("Подтверждаю право использовать эти серверы и DNS. "
            + "Сохранённый пул будет заменён.\n");
        for (Pool.Node n : pool.nodes) text.append("\n").append(n.label());
        EditText dns = new EditText(this);
        dns.setHint("Ваш DNS · публичный IPv4");
        dns.setInputType(InputType.TYPE_CLASS_PHONE);
        dns.setSingleLine(true);
        if (vault != null) dns.setText(vault.dns);
        AlertDialog confirm = new AlertDialog.Builder(this).setTitle("Проверка серверов")
            .setMessage(text).setView(dns).setNegativeButton("Отмена", null)
            .setPositiveButton("Подтверждаю", null).show();
        Button approve = confirm.getButton(AlertDialog.BUTTON_POSITIVE);
        approve.setFilterTouchesWhenObscured(true);
        approve.setOnClickListener(v -> {
            if (vault != original || !idle() || preview != null || !confirm.isShowing()) return;
            try {
                Vault.save(this, original, pool, dns.getText().toString());
                confirm.dismiss();
                load();
            } catch (IllegalArgumentException ex) {
                dns.setError("Нужен публичный IPv4 без порта");
            } catch (Exception ex) {
                confirm.dismiss();
                notice("Не удалось подтвердить сохранение пула");
                load();
            }
        });
    }
}
