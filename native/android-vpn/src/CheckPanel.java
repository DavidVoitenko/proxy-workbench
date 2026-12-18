// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.Activity;
import android.app.AlertDialog;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.View;
import android.view.WindowManager;
import android.widget.Button;
import android.widget.Toast;
import java.util.function.IntConsumer;

/** All state transitions, including cancellation and result display, run on main. */
final class CheckPanel {
    private final Activity activity;
    private final ConnectivityManager networks;
    private final Handler main = new Handler(Looper.getMainLooper());
    private AlertDialog dialog;
    private Pool.Checks checks;
    private CoreSession session;
    private ConnectivityManager.NetworkCallback callback;

    CheckPanel(Activity activity) {
        this.activity = activity;
        networks = activity.getSystemService(ConnectivityManager.class);
    }

    boolean isOpen() { return dialog != null; }

    void stop() {
        main.removeCallbacksAndMessages(null);
        if (checks != null) checks.stop();
        checks = null;
        if (session != null) session.cancel();
        session = null;
        if (callback != null) {
            try { networks.unregisterNetworkCallback(callback); }
            catch (RuntimeException ignored) { }
            callback = null;
        }
        if (dialog != null) dialog.dismiss();
        dialog = null;
    }

    private void finish(String message) {
        stop();
        Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
    }

    void open(Vault account, boolean cellularOnly, IntConsumer select) {
        if (dialog != null) return;
        dialog = new AlertDialog.Builder(activity).setTitle("Проверка пула без VPN")
            .setMessage("По одному запросу DNS по TCP через каждый сервер по порядку. "
                + (cellularOnly ? "Только через мобильную сеть. " : "Через текущую сеть. ")
                + "Возможна плата за трафик. Проверка не запустит VPN и не изменит выбор резерва.")
            .setNegativeButton("Отмена", null).setPositiveButton("Проверить все", null).create();
        AlertDialog window = dialog;
        window.setOnCancelListener(d -> { if (dialog == window) stop(); });
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.show();
        Button cancel = window.getButton(AlertDialog.BUTTON_NEGATIVE);
        cancel.setOnClickListener(v -> stop());
        Button approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
        approve.setFilterTouchesWhenObscured(true);
        approve.setOnClickListener(v -> {
            if (window != dialog || checks != null || TunnelService.active >= 0) return;
            approve.setEnabled(false);
            window.setMessage("Ожидание подтверждения сети…");
            try {
                Network network = networks.getActiveNetwork();
                if (!CoreSession.current(networks, network, cellularOnly)) {
                    finish(cellularOnly ? "Нужна основная мобильная сеть с доступом в интернет без VPN"
                        : "Нужна доступная сеть без VPN");
                    return;
                }
                checks = new Pool.Checks(account.pool.nodes.size(), SystemClock.elapsedRealtime());
                main.postDelayed(() -> finish("Время проверки истекло"), Pool.Checks.LIMIT_MS);
                callback = new Pass(network, account, cellularOnly, select);
                networks.registerDefaultNetworkCallback(callback, main);
            } catch (RuntimeException unavailable) {
                finish("Не удалось начать проверку");
            }
        });
    }

    private final class Pass extends ConnectivityManager.NetworkCallback {
        private final Network network;
        private final Vault account;
        private final boolean cellularOnly;
        private final IntConsumer select;
        private boolean started;

        Pass(Network network, Vault account, boolean cellularOnly, IntConsumer select) {
            this.network = network;
            this.account = account;
            this.cellularOnly = cellularOnly;
            this.select = select;
        }

        private void changed() {
            if (callback == this) finish("Сеть изменилась. Повторите проверку");
        }

        @Override public void onAvailable(Network current) {
            if (!network.equals(current)) changed();
        }

        @Override public void onLost(Network previous) {
            if (network.equals(previous)) changed();
        }

        @Override public void onCapabilitiesChanged(Network current, NetworkCapabilities caps) {
            if (!network.equals(current) || !CoreSession.eligible(caps, cellularOnly)) changed();
        }

        @Override public void onBlockedStatusChanged(Network current, boolean blocked) {
            if (callback != this) return;
            if (blocked || !network.equals(current)) changed();
            else if (!started) {
                started = true;
                advance();
            }
        }

        private boolean valid() {
            if (callback != this) return false;
            if (!checks.valid(SystemClock.elapsedRealtime())) {
                finish("Время проверки истекло");
                return false;
            }
            try {
                if (TunnelService.active < 0 && CoreSession.current(networks, network, cellularOnly))
                    return true;
            } catch (RuntimeException ignored) { }
            changed();
            return false;
        }

        private void advance() {
            if (!valid()) return;
            int index = checks.pending();
            if (index < 0) {
                int first = checks.firstPassed(SystemClock.elapsedRealtime());
                dialog.setMessage(checks.report() + (first < 0 ? "\n\nНет подтверждённых серверов."
                    : "\n\nВыберите первый проверенный сервер или закройте окно. VPN останется выключен."));
                dialog.getButton(AlertDialog.BUTTON_NEGATIVE).setText("Закрыть");
                Button approve = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
                if (first < 0) {
                    approve.setVisibility(View.GONE);
                    return;
                }
                approve.setText("Выбрать №" + (first + 1));
                approve.setEnabled(true);
                approve.setOnClickListener(button -> {
                    if (!valid()) return;
                    stop();
                    select.accept(first);
                });
                return;
            }
            dialog.setMessage(checks.report());
            session = new CoreSession(activity, account, index, null, network, cellularOnly, null,
                result -> {
                    if (!valid()) return;
                    session = null;
                    if (checks.record(index, result, SystemClock.elapsedRealtime())) advance();
                });
            new Thread(session, "pool-check").start();
        }
    }
}
