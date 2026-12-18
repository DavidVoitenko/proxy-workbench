// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Typeface;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.InputType;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;

/** Owned by MainActivity. No background service, permission prompt, network request or saved state. */
final class UsbPanel {
    private final Activity activity;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ConnectivityManager networks;
    private AlertDialog dialog;
    private UsbProxy proxy;
    private ConnectivityManager.NetworkCallback callback;

    UsbPanel(Activity activity) {
        this.activity = activity;
        networks = activity.getSystemService(ConnectivityManager.class);
    }

    boolean isOpen() { return dialog != null; }

    void stop() {
        main.removeCallbacksAndMessages(null);
        if (proxy != null) proxy.close();
        proxy = null;
        if (callback != null) {
            try { networks.unregisterNetworkCallback(callback); }
            catch (RuntimeException ignored) { }
            callback = null;
        }
        if (dialog != null) dialog.dismiss();
        dialog = null;
    }

    private void finish(String reason) {
        stop();
        Toast.makeText(activity, reason, Toast.LENGTH_LONG).show();
    }

    private void show(AlertDialog.Builder builder) {
        dialog = builder.setOnDismissListener(d -> { if (d == dialog) stop(); }).create();
        dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog.show();
        AlertDialog window = dialog;
        window.getButton(AlertDialog.BUTTON_NEGATIVE).setOnClickListener(v -> {
            if (dialog == window) stop();
        });
    }

    private Button approve() {
        Button button = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        button.setFilterTouchesWhenObscured(true);
        return button;
    }

    private EditText field(LinearLayout form, String hint, int type) {
        EditText field = new EditText(activity);
        field.setSingleLine(true);
        field.setHint(hint);
        field.setInputType(type);
        field.setSaveEnabled(false);
        form.addView(field);
        return field;
    }

    void open() {
        if (dialog != null || TunnelService.active >= 0) return;
        LinearLayout form = new LinearLayout(activity);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad = (int) (20 * activity.getResources().getDisplayMetrics().density);
        form.setPadding(pad, 0, pad, 0);
        EditText name = field(form, "Домен без https://", InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI);
        EditText ip = field(form, "Публичный IPv4 сервера", InputType.TYPE_CLASS_PHONE);
        show(new AlertDialog.Builder(activity).setTitle("Мобильный прокси по USB")
            .setMessage("Подключите свой телефон кабелем к доверенному ПК с ADB. "
                + "Разрешите отладку только ему. Основной сетью должна быть мобильная, без VPN.")
            .setView(form).setNegativeButton("Отмена", null).setPositiveButton("Проверить", null));
        AlertDialog entry = dialog;
        approve().setOnClickListener(v -> {
            if (dialog != entry || !entry.isShowing()) return;
            UsbProtocol target;
            try { target = new UsbProtocol(name.getText().toString(), ip.getText().toString()); }
            catch (IllegalArgumentException e) {
                Toast.makeText(activity, "Нужны домен строчными латинскими буквами и публичный IPv4 без порта",
                    Toast.LENGTH_LONG).show();
                return;
            }
            dialog.dismiss();
            show(new AlertDialog.Builder(activity).setTitle("Проверка назначения")
                .setMessage("Подтверждаю, что это мой телефон и мой HTTPS-сервис\n\n"
                    + target.host + "\n" + target.address + ":443\n\n"
                    + "Разрешаю трафик по мобильной сети до 8 МиБ за 5 минут. Оператор может списать плату. "
                    + "Прокси остановится при сворачивании или потере сети.")
                .setNegativeButton("Отмена", null).setPositiveButton("Подтверждаю и запускаю", null));
            AlertDialog review = dialog;
            approve().setOnClickListener(button -> {
                if (dialog == review && review.isShowing()) start(target);
            });
        });
    }

    private void start(UsbProtocol target) {
        dialog.dismiss();
        try {
            Network selected = networks.getActiveNetwork();
            if (TunnelService.active >= 0 || TunnelService.starting() || !CoreSession.current(networks, selected, true)) {
                finish("Нужна основная мобильная сеть с доступом в интернет без VPN");
                return;
            }
            proxy = new UsbProxy(target, (socket, destination) -> {
                if (!CoreSession.current(networks, selected, true)) throw new IOException();
                selected.bindSocket(socket);
                if (!CoreSession.current(networks, selected, true)) throw new IOException();
                socket.connect(destination, 8000);
                if (!CoreSession.current(networks, selected, true)) throw new IOException();
            }, UsbProxy.SECONDS, UsbProxy.MAX_BYTES);
            UsbSession<Network> session = new UsbSession<>(proxy, selected,
                () -> TunnelService.active < 0 && !TunnelService.starting()
                    && CoreSession.current(networks, selected, true), SystemClock::elapsedRealtime);
            callback = new ConnectivityManager.NetworkCallback() {
                @Override public void onAvailable(Network current) {
                    session.available(current);
                }
                @Override public void onLost(Network previous) {
                    session.lost(previous);
                }
                @Override public void onCapabilitiesChanged(Network current, NetworkCapabilities caps) {
                    session.capabilities(current, CoreSession.eligible(caps, true));
                }
                @Override public void onBlockedStatusChanged(Network current, boolean blocked) {
                    session.blocked(current, blocked);
                }
            };
            networks.registerDefaultNetworkCallback(callback, main);
            show(new AlertDialog.Builder(activity).setTitle("Мобильный прокси по USB")
                .setMessage("Ожидание подтверждения мобильной сети…").setNegativeButton("Остановить", null));
            dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            TextView status = dialog.findViewById(android.R.id.message);
            status.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
            status.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
            status.setSaveEnabled(false);
            status.setTypeface(Typeface.MONOSPACE);
            update(target, session);
        } catch (RuntimeException unavailable) {
            finish("Не удалось запустить прокси");
        }
    }

    private void update(UsbProtocol target, UsbSession<Network> session) {
        if (proxy != session.proxy) return;
        if (!dialog.isShowing()) {
            stop();
            return;
        }
        session.tick();
        if (proxy.closed) {
            if (session.failure() == UsbSession.Failure.TIMEOUT)
                finish("Android не подтвердил доступ к мобильной сети за 10 секунд");
            else if (session.failure() == UsbSession.Failure.NETWORK)
                finish("Прокси остановлен. Мобильная сеть изменилась или недоступна");
            else if (proxy.trafficLimit) finish("Прокси остановлен по лимиту трафика");
            else if (proxy.secondsLeft() <= 0) finish("Время истекло");
            else finish("Прокси остановлен. Проверьте мобильную сеть и сервер");
            return;
        }
        if (proxy.port > 0) {
            dialog.setMessage(target.host + "\n" + target.address + ":443\n"
                + "Осталось " + proxy.secondsLeft() + " с · " + proxy.remaining + " байт\n\n"
                + "На ПК подставьте серийный номер USB вместо SERIAL\n"
                + "adb -s SERIAL forward tcp:0 tcp:" + proxy.port
                + "\n\nHTTP-прокси на ПК\n127.0.0.1:ПОРТ\nПОРТ выдаст ADB.\n"
                + "Логин workbench\nПароль на сеанс\n" + proxy.password
                + "\n\nПосле остановки уберите порт на ПК\nadb -s SERIAL forward --remove tcp:ПОРТ");
        }
        main.postDelayed(() -> update(target, session), session.starting() ? 100 : 1000);
    }
}
