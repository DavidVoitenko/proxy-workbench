// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import android.app.Activity;
import android.app.AlertDialog;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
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
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.servers.Vault;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.LinkCallback;
import org.proxyworkbench.vpn.state.Lang;

/** Approval, network callbacks, results and cancellation are serialized on main. */
public final class CheckPanel {
    // Limit live child processes across rapid cancellations and activity recreation too.
    private static final ThreadPoolExecutor WORKERS = new ThreadPoolExecutor(
        Pool.Checks.PARALLEL, Pool.Checks.PARALLEL, 30, TimeUnit.SECONDS,
        new ArrayBlockingQueue<>(Pool.Checks.PARALLEL));
    static { WORKERS.allowCoreThreadTimeOut(true); }

    private final Activity activity;
    private final ConnectivityManager networks;
    private final Handler main = new Handler(Looper.getMainLooper());
    private Pass current;

    public CheckPanel(Activity activity) {
        this.activity = activity;
        networks = activity.getSystemService(ConnectivityManager.class);
    }

    public boolean isOpen() { return current != null; }

    public void open(Vault account, boolean cellularOnly, IntConsumer select) {
        if (current != null) return;
        current = new Pass(account, cellularOnly, select);
        current.show();
    }

    public void stop() {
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

    private final class Pass extends LinkCallback {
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
            scroll.setScrollbarFadingEnabled(false);
            LinearLayout content = new LinearLayout(activity);
            content.setOrientation(LinearLayout.VERTICAL);
            int padH = dp(activity.getResources().getConfiguration().screenWidthDp < 360 ? 16 : 20);
            int padV = dp(16);
            content.setPadding(padH, padV, padH, padV);
            message.setTextSize(16);
            message.setText(Lang.join(Lang.t("pool_check_about", sessions.length, account.dns),
                Lang.t(cellularOnly ? "pool_mode_mobile" : "pool_mode_any"), Lang.t("pool_check_cost")));
            message.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
            rows.setSaveFromParentEnabled(false);
            rows.setVisibility(View.GONE);
            LinearLayout.LayoutParams rowsParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
            rowsParams.topMargin = dp(12);
            content.addView(message);
            content.addView(rows, rowsParams);
            scroll.addView(content);
            window = new AlertDialog.Builder(activity).setTitle(Lang.t("pool_check"))
                .setView(scroll).setNegativeButton(Lang.t("cancel"), null).setPositiveButton(Lang.t("pool_check_all"), null).create();
            window.setOnDismissListener(d -> { if (current == this) stop(); });
            window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
            window.show();
            if (activity instanceof MainActivity) ((MainActivity) activity).shown(window);
            cancel = window.getButton(AlertDialog.BUTTON_NEGATIVE);
            prepareButton(cancel);
            cancel.setOnClickListener(v -> { if (current == this) stop(); });
            approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
            prepareButton(approve);
            approve.setFilterTouchesWhenObscured(true);
            approve.setOnClickListener(v -> begin());
        }

        private int dp(int value) {
            return Math.round(value * activity.getResources().getDisplayMetrics().density);
        }

        private void ensureMinHeight(TextView view) {
            int minTouch = dp(48);
            if (view.getMinimumHeight() < minTouch) view.setMinimumHeight(minTouch);
            if (view.getMinHeight() < minTouch) view.setMinHeight(minTouch);
        }

        private void prepareButton(Button button) {
            button.setHorizontallyScrolling(false);
            button.setMaxLines(Integer.MAX_VALUE);
            button.setEllipsize(null);
            ensureMinHeight(button);
            int minTouch = dp(48);
            if (button.getMinimumWidth() < minTouch) button.setMinimumWidth(minTouch);
            if (button.getMinWidth() < minTouch) button.setMinWidth(minTouch);
        }

        private void status(String text) {
            if (!text.contentEquals(message.getText())) message.setText(text);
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
                finish(Lang.t("pool_check_changed"));
                return false;
            }
            return true;
        }

        private void begin() {
            if (checks != null || !reviewing()) return;
            approve.setEnabled(false);
            status(Lang.t("pool_check_waiting"));
            try {
                network = networks.getActiveNetwork();
                if (!CoreSession.current(networks, network, cellularOnly)) {
                    finish(Lang.t(cellularOnly ? "pool_need_mobile" : "pool_need_network"));
                    return;
                }
                checks = new Pool.Checks(sessions.length, SystemClock.elapsedRealtime());
                main.postDelayed(() -> finish(Lang.t("pool_check_expired")), Pool.Checks.LIMIT_MS);
                main.postDelayed(() -> {
                    if (!started) finish(Lang.t("pool_check_no_network"));
                }, 10_000);
                networks.registerDefaultNetworkCallback(this, main);
                registered = true;
            } catch (RuntimeException unavailable) {
                finish(Lang.t("test_failed"));
            }
        }

        private void changed() { finish(Lang.t("pool_check_network")); }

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
                int rowPadV = dp(8);
                rows.setVisibility(View.VISIBLE);
                for (int i = 0; i < sessions.length; i++) {
                    RadioButton row = new RadioButton(activity);
                    row.setId(i + 1);
                    row.setEnabled(false);
                    row.setFilterTouchesWhenObscured(true);
                    row.setGravity(Gravity.START | Gravity.CENTER_VERTICAL);
                    row.setPadding(row.getPaddingLeft(), rowPadV, row.getPaddingRight(), rowPadV);
                    ensureMinHeight(row);
                    rows.addView(row, new RadioGroup.LayoutParams(
                        ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
                }
                advance();
            }
        }

        private boolean valid() {
            if (!reviewing()) return false;
            if (!checks.valid(SystemClock.elapsedRealtime())) {
                finish(Lang.t("pool_check_expired"));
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
                finish(Lang.t("test_failed"));
                return;
            }
            long now = SystemClock.elapsedRealtime();
            boolean any = false;
            for (int i = 0; i < sessions.length; i++) {
                RadioButton row = (RadioButton) rows.getChildAt(i);
                String text = checks.row(i) + "\n" + account.pool.nodes.get(i).label();
                if (!text.contentEquals(row.getText())) row.setText(text);
                boolean selectable = checks.selectable(i, now);
                if (row.isEnabled() != selectable) row.setEnabled(selectable);
                any |= selectable;
            }
            if (!checks.complete()) {
                status(Lang.t("pool_check_running"));
                return;
            }
            cancel.setText(Lang.t("close"));
            if (!any) {
                status(Lang.t("pool_check_none"));
                approve.setVisibility(View.GONE);
                return;
            }
            status(Lang.t("pool_check_choose"));
            approve.setText(Lang.t("pool_choose"));
            rows.setOnCheckedChangeListener((group, id) -> {
                if (!valid()) return;
                boolean selectable = id > 0 && checks.selectable(id - 1, SystemClock.elapsedRealtime());
                approve.setEnabled(selectable);
                approve.setText(selectable ? Lang.t("pool_choose_number", id) : Lang.t("pool_choose"));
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
