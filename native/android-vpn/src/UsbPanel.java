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
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;

/** Owned by MainActivity. No background service, permission prompt, network request or saved state. */
final class UsbPanel {
    private static final long REVIEW_MS = 5 * 60_000L;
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
        EditText kib = field(form, "Лимит, КиБ (1–8192)", InputType.TYPE_CLASS_TEXT);
        EditText seconds = field(form, "Время, с (1–300)", InputType.TYPE_CLASS_TEXT);
        // Request a numeric keyboard without silently discarding pasted signs or punctuation.
        kib.setRawInputType(InputType.TYPE_CLASS_NUMBER);
        seconds.setRawInputType(InputType.TYPE_CLASS_NUMBER);
        ScrollView scroll = new ScrollView(activity);
        scroll.addView(form);
        show(new AlertDialog.Builder(activity).setTitle("Мобильный прокси по USB")
            .setMessage("Подключите свой телефон кабелем к доверенному ПК с ADB. "
                + "Разрешите отладку только ему. Основной сетью должна быть мобильная, без VPN. "
                + "Пустые поля лимитов означают 8 МиБ и 5 минут.")
            .setView(scroll).setNegativeButton("Отмена", null).setPositiveButton("Проверить", null));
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
            UsbBudget budget;
            try {
                budget = UsbBudget.parse(target, kib.getText().toString(), seconds.getText().toString(),
                    SystemClock::elapsedRealtime);
            } catch (IllegalArgumentException invalid) {
                Toast.makeText(activity, "Введите целые числа от 1 до 8192 КиБ и от 1 до 300 секунд",
                    Toast.LENGTH_LONG).show();
                return;
            }
            review(budget, null);
        });
    }

    private void review(UsbBudget budget, String interruption) {
        stop();
        boolean retry = interruption != null;
        boolean carry = retry && budget.restricted();
        long deadline = SystemClock.elapsedRealtime() + REVIEW_MS;
        String reminder = retry ? interruption + "\nУберите ручной проброс ADB на ПК. "
            + "Когда мобильная сеть вернётся, подтвердите новый сеанс. Пароль изменится.\n\n" : "";
        String limits = budget.restricted()
            ? "До " + budget.bytes / 1024 + " КиБ за " + budget.seconds + " с. "
                + "Повторное подтверждение сохраняет остаток трафика и исходный срок."
            : "До 8 МиБ за 5 минут на каждый подтверждённый сеанс.";
        String message = reminder + "Подтверждаю, что это мой телефон и мой HTTPS-сервис\n\n"
            + budget.target.host + "\n" + budget.target.address + ":443\n\n"
            + "Разрешаю мобильный TLS-трафик в обе стороны. " + limits
            + " Оператор может учесть больше трафика и списать плату. "
            + "Прокси остановится при сворачивании или потере сети.";
        show(new AlertDialog.Builder(activity).setTitle(retry ? "Прокси остановлен" : "Проверка назначения")
            .setMessage(message).setNegativeButton("Отмена", null)
            .setPositiveButton(retry ? "Подтверждаю новый сеанс" : "Подтверждаю и запускаю", null));
        AlertDialog review = dialog;
        approve().setOnClickListener(button -> {
            if (dialog != review || !review.isShowing()) return;
            if (SystemClock.elapsedRealtime() >= deadline || (carry && budget.millisLeft() == 0)) stop();
            else start(budget, retry);
        });
        if (carry) updateReview(review, message, budget);
        else main.postDelayed(() -> { if (dialog == review) stop(); }, REVIEW_MS);
    }

    private void updateReview(AlertDialog review, String message, UsbBudget budget) {
        if (dialog != review) return;
        long left = budget.millisLeft();
        if (left == 0) {
            finish("Время истекло");
            return;
        }
        review.setMessage(budget.usage() + "\n\n" + message);
        main.postDelayed(() -> updateReview(review, message, budget), Math.min(1000, left));
    }

    private void start(UsbBudget budget, boolean retry) {
        try {
            Network selected = networks.getActiveNetwork();
            if (TunnelService.active >= 0 || TunnelService.starting() || !CoreSession.current(networks, selected, true)) {
                if (!retry) stop();
                Toast.makeText(activity, "Нужна основная мобильная сеть с доступом в интернет без VPN",
                    Toast.LENGTH_LONG).show();
                return;
            }
            stop();
            proxy = new UsbProxy(budget, (socket, destination) -> {
                if (!CoreSession.current(networks, selected, true)) throw new IOException();
                selected.bindSocket(socket);
                if (!CoreSession.current(networks, selected, true)) throw new IOException();
                socket.connect(destination, 8000);
                if (!CoreSession.current(networks, selected, true)) throw new IOException();
            });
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
            update(session);
        } catch (RuntimeException unavailable) {
            finish("Не удалось запустить прокси");
        }
    }

    private void update(UsbSession<Network> session) {
        if (proxy != session.proxy) return;
        if (!dialog.isShowing()) {
            stop();
            return;
        }
        UsbBudget budget = proxy.budget;
        UsbProtocol target = budget.target;
        session.tick();
        if (proxy.closed) {
            if (proxy.trafficLimit) finish("Прокси остановлен по лимиту трафика");
            else if (budget.millisLeft() == 0) finish("Время истекло");
            else if (session.failure() == UsbSession.Failure.TIMEOUT)
                review(budget.forReview(), "Android не подтвердил доступ к мобильной сети за 10 секунд.");
            else if (session.failure() == UsbSession.Failure.NETWORK)
                review(budget.forReview(), "Мобильная сеть изменилась или недоступна.");
            else review(budget.forReview(), "Проверьте мобильную сеть и сервер.");
            return;
        }
        if (proxy.port > 0) {
            dialog.setMessage(target.host + "\n" + target.address + ":443\n"
                + budget.usage() + "\n\n"
                + "Порт телефона для проверки на ПК\n--phone-port " + proxy.port
                + "\nПароль на сеанс\n" + proxy.password
                + "\n\nДля ручного проброса вместо SERIAL укажите серийный номер USB\n"
                + "adb -s SERIAL forward tcp:0 tcp:" + proxy.port
                + "\n\nHTTP-прокси на ПК\n127.0.0.1:ПОРТ\nПОРТ выдаст ADB.\n"
                + "Логин workbench"
                + "\n\nПосле остановки уберите порт на ПК\nadb -s SERIAL forward --remove tcp:ПОРТ");
        } else {
            dialog.setMessage("Ожидание подтверждения мобильной сети…\n" + budget.usage());
        }
        main.postDelayed(() -> update(session), Math.min(budget.millisLeft(), session.starting() ? 100 : 1000));
    }
}
