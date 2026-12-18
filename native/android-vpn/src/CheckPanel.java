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
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.util.concurrent.ArrayBlockingQueue;
import java.util.concurrent.ThreadPoolExecutor;
import java.util.concurrent.TimeUnit;
import java.util.function.IntConsumer;

/** Approval, network callbacks, results and cancellation are serialized on main. */
final class CheckPanel {
    // Limit live child processes across rapid cancellations and activity recreation too.
    private static final ThreadPoolExecutor WORKERS = new ThreadPoolExecutor(
        Pool.Checks.PARALLEL, Pool.Checks.PARALLEL, 30, TimeUnit.SECONDS,
        new ArrayBlockingQueue<>(Pool.Checks.PARALLEL));
    static { WORKERS.allowCoreThreadTimeOut(true); }

    private final Activity activity;
    private final ConnectivityManager networks;
    private final Handler main = new Handler(Looper.getMainLooper());
    private Pass current;

    CheckPanel(Activity activity) {
        this.activity = activity;
        networks = activity.getSystemService(ConnectivityManager.class);
    }

    boolean isOpen() { return current != null; }

    void open(Vault account, boolean cellularOnly, IntConsumer select) {
        if (current != null) return;
        current = new Pass(account, cellularOnly, select);
        current.show();
    }

    void stop() {
        Pass pass = current;
        if (pass == null) return;
        current = null;
        main.removeCallbacksAndMessages(null);
        if (pass.checks != null) pass.checks.stop();
        for (CoreSession session : pass.sessions) {
            if (session == null) continue;
            session.cancel();
            WORKERS.remove(session);
        }
        if (pass.registered) {
            try { networks.unregisterNetworkCallback(pass); }
            catch (RuntimeException ignored) { }
        }
        pass.window.dismiss();
    }

    private final class Pass extends ConnectivityManager.NetworkCallback {
        private final Vault account;
        private final boolean cellularOnly;
        private final IntConsumer select;
        private final CoreSession[] sessions;
        private final TextView message = new TextView(activity);
        private final RadioGroup rows = new RadioGroup(activity);
        private AlertDialog window;
        private Button approve, cancel;
        private Pool.Checks checks;
        private Network network;
        private boolean registered, started;

        Pass(Vault account, boolean cellularOnly, IntConsumer select) {
            this.account = account;
            this.cellularOnly = cellularOnly;
            this.select = select;
            sessions = new CoreSession[account.pool.nodes.size()];
        }

        void show() {
            ScrollView scroll = new ScrollView(activity);
            LinearLayout content = new LinearLayout(activity);
            content.setOrientation(LinearLayout.VERTICAL);
            int p = (int) (20 * activity.getResources().getDisplayMetrics().density);
            content.setPadding(p, p, p, p);
            message.setTextSize(16);
            message.setText("Серверов в пуле: " + sessions.length + ". Через каждый отправим один запрос DNS "
                + "по TCP к " + account.dns + ". Одновременно проверяем до двух серверов. "
                + (cellularOnly ? "Только через мобильную сеть. " : "Через текущую сеть. ")
                + "Возможна плата за трафик. VPN останется выключен. Выбор резерва не изменится.");
            rows.setSaveFromParentEnabled(false);
            content.addView(message);
            content.addView(rows);
            scroll.addView(content);
            window = new AlertDialog.Builder(activity).setTitle("Проверка пула без VPN")
                .setView(scroll).setNegativeButton("Отмена", null).setPositiveButton("Проверить все", null).create();
            window.setOnDismissListener(d -> { if (current == this) stop(); });
            window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
            window.show();
            cancel = window.getButton(AlertDialog.BUTTON_NEGATIVE);
            cancel.setOnClickListener(v -> { if (current == this) stop(); });
            approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
            approve.setFilterTouchesWhenObscured(true);
            approve.setOnClickListener(v -> begin());
        }

        private void finish(String reason) {
            if (current != this) return;
            stop();
            Toast.makeText(activity, reason, Toast.LENGTH_LONG).show();
        }

        private boolean reviewing() {
            if (current != this) return false;
            if (!window.isShowing() || activity.isFinishing() || activity.isDestroyed()
                    || TunnelService.active >= 0 || TunnelService.starting()) {
                stop();
                return false;
            }
            if (!account.unchanged(activity)) {
                finish("Пул изменился или недоступен. Повторите проверку");
                return false;
            }
            return true;
        }

        private void begin() {
            if (checks != null || !reviewing()) return;
            approve.setEnabled(false);
            message.setText("Ожидание подтверждения сети…");
            try {
                network = networks.getActiveNetwork();
                if (!CoreSession.current(networks, network, cellularOnly)) {
                    finish(cellularOnly ? "Нужна основная мобильная сеть с доступом в интернет без VPN"
                        : "Нужна доступная сеть без VPN");
                    return;
                }
                checks = new Pool.Checks(sessions.length, SystemClock.elapsedRealtime());
                main.postDelayed(() -> finish("Время проверки истекло"), Pool.Checks.LIMIT_MS);
                main.postDelayed(() -> {
                    if (!started) finish("Не удалось подтвердить сеть");
                }, 10_000);
                networks.registerDefaultNetworkCallback(this, main);
                registered = true;
            } catch (RuntimeException unavailable) {
                finish("Не удалось начать проверку");
            }
        }

        private void changed() { finish("Сеть изменилась. Повторите проверку"); }

        @Override public void onAvailable(Network other) {
            if (!network.equals(other)) changed();
        }

        @Override public void onLost(Network previous) {
            if (network.equals(previous)) changed();
        }

        @Override public void onCapabilitiesChanged(Network other, NetworkCapabilities caps) {
            if (!network.equals(other) || !CoreSession.eligible(caps, cellularOnly)) changed();
        }

        @Override public void onBlockedStatusChanged(Network other, boolean blocked) {
            if (current != this) return;
            if (blocked || !network.equals(other)) changed();
            else if (!started) {
                started = true;
                for (int i = 0; i < sessions.length; i++) {
                    RadioButton row = new RadioButton(activity);
                    row.setId(i + 1);
                    row.setEnabled(false);
                    row.setFilterTouchesWhenObscured(true);
                    rows.addView(row);
                }
                advance();
            }
        }

        private boolean valid() {
            if (!reviewing()) return false;
            if (!checks.valid(SystemClock.elapsedRealtime())) {
                finish("Время проверки истекло");
                return false;
            }
            try {
                if (CoreSession.current(networks, network, cellularOnly)) return true;
            } catch (RuntimeException ignored) { }
            changed();
            return false;
        }

        private void advance() {
            if (!valid()) return;
            try {
                while (true) {
                    int index = checks.claim(SystemClock.elapsedRealtime());
                    if (index < 0) break;
                    sessions[index] = new CoreSession(activity, account, index, network, cellularOnly,
                        checks.deadline(), result -> {
                            if (!valid() || !checks.record(index, result, SystemClock.elapsedRealtime())) return;
                            sessions[index] = null;
                            advance();
                        });
                    WORKERS.execute(sessions[index]);
                }
            } catch (RuntimeException unavailable) {
                finish("Не удалось запустить проверку");
                return;
            }
            long now = SystemClock.elapsedRealtime();
            boolean any = false;
            for (int i = 0; i < sessions.length; i++) {
                RadioButton row = (RadioButton) rows.getChildAt(i);
                row.setText(checks.row(i) + "\n" + account.pool.nodes.get(i).label());
                row.setEnabled(checks.selectable(i, now));
                any |= row.isEnabled();
            }
            if (!checks.complete()) {
                message.setText("Проверяем DNS. Время каждой проверки указано в миллисекундах.");
                return;
            }
            cancel.setText("Закрыть");
            if (!any) {
                message.setText("Нет подтверждённых серверов. Выбор не изменён.");
                approve.setVisibility(View.GONE);
                return;
            }
            message.setText("Отметьте сервер с ответом DNS и подтвердите выбор. VPN останется выключен.");
            approve.setText("Выбрать");
            rows.setOnCheckedChangeListener((group, id) -> {
                if (!valid()) return;
                approve.setEnabled(checks.selectable(id - 1, SystemClock.elapsedRealtime()));
                approve.setText("Выбрать №" + id);
            });
            approve.setOnClickListener(v -> {
                int index = rows.getCheckedRadioButtonId() - 1;
                if (!valid() || !checks.selectable(index, SystemClock.elapsedRealtime())) return;
                stop();
                select.accept(index);
            });
        }
    }
}
