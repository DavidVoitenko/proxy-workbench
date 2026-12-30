// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.usb;

import android.app.Activity;
import android.app.AlertDialog;
import android.graphics.Typeface;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.Editable;
import android.text.InputType;
import android.text.Layout;
import android.text.TextWatcher;
import android.util.TypedValue;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityNodeInfo;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import android.widget.Toast;
import java.io.IOException;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.session.CoreSession;
import org.proxyworkbench.vpn.session.LinkCallback;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Ui;

/** Owned by MainActivity. No background service, permission prompt, network request or saved state. */
public final class UsbPanel {
    private static final long REVIEW_MS = 5 * 60_000L;
    private final Activity activity;
    private final Handler main = new Handler(Looper.getMainLooper());
    private final ConnectivityManager networks;
    private AlertDialog dialog;
    private UsbProxy proxy;
    private ConnectivityManager.NetworkCallback callback;
    private String lastMessage;

    public UsbPanel(Activity activity) {
        this.activity = activity;
        networks = activity.getSystemService(ConnectivityManager.class);
    }

    boolean isOpen() { return dialog != null; }

    public void stop() {
        main.removeCallbacksAndMessages(null);
        lastMessage = null;
        if (proxy != null) proxy.close();
        proxy = null;
        if (callback != null) {
            try { networks.unregisterNetworkCallback(callback); }
            catch (RuntimeException ignored) { }
            callback = null;
        }
        AlertDialog current = dialog;
        dialog = null;
        if (current != null) {
            try { current.dismiss(); }
            catch (IllegalArgumentException ignored) { }
        }
    }

    private void finish(String reason) {
        stop();
        Toast.makeText(activity, reason, Toast.LENGTH_LONG).show();
    }

    private int dp(int value) {
        return Math.round(value * activity.getResources().getDisplayMetrics().density);
    }

    private void configureButton(Button button) {
        if (button == null) return;
        button.setSingleLine(false);
        button.setMaxLines(4);
        button.setEllipsize(null);
        button.setMinHeight(dp(48));
    }

    private void setDialogMessage(AlertDialog target, String text) {
        if (text.equals(lastMessage)) return;
        lastMessage = text;
        target.setMessage(text);
    }

    private boolean show(AlertDialog.Builder builder) {
        if (activity.isFinishing() || activity.isDestroyed()) return false;
        lastMessage = null;
        AlertDialog window = builder.setOnDismissListener(d -> { if (d == dialog) stop(); }).create();
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        dialog = window;
        try {
            window.show();
            if (activity instanceof MainActivity) ((MainActivity) activity).shown(window);
        } catch (WindowManager.BadTokenException detached) {
            if (dialog == window) dialog = null;
            return false;
        }
        int titleId = activity.getResources().getIdentifier("alertTitle", "id", "android");
        if (titleId != 0) {
            TextView title = window.findViewById(titleId);
            if (title != null) {
                title.setSingleLine(false);
                title.setMaxLines(3);
                title.setEllipsize(null);
            }
        }
        TextView message = window.findViewById(android.R.id.message);
        if (message != null) message.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        Button negative = window.getButton(AlertDialog.BUTTON_NEGATIVE);
        if (negative != null) {
            configureButton(negative);
            negative.setOnClickListener(v -> {
                if (dialog == window) stop();
            });
        }
        configureButton(window.getButton(AlertDialog.BUTTON_POSITIVE));
        return true;
    }

    private Button approve() {
        Button button = dialog.getButton(AlertDialog.BUTTON_POSITIVE);
        button.setFilterTouchesWhenObscured(true);
        return button;
    }

    private EditText field(LinearLayout form, String labelText, int type, int imeAction) {
        TextView label = new TextView(activity);
        label.setText(labelText);
        label.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        label.setPadding(0, dp(6), 0, 0);
        EditText field = new EditText(activity);
        int id = View.generateViewId();
        field.setId(id);
        label.setLabelFor(id);
        field.setSingleLine(true);
        field.setInputType(type);
        field.setTextDirection(View.TEXT_DIRECTION_LTR);
        field.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        field.setImeOptions(imeAction);
        field.setMinHeight(dp(48));
        field.setSaveEnabled(false);
        form.addView(label);
        form.addView(field);
        return field;
    }

    private void showFormError(ScrollView scroll, TextView error, String message) {
        boolean wasVisible = error.getVisibility() == View.VISIBLE;
        error.setText(message);
        error.setVisibility(View.VISIBLE);
        if (wasVisible && error.isLaidOut()) {
            if (Ui.motion()) scroll.smoothScrollTo(0, error.getBottom());
            else scroll.scrollTo(0, error.getBottom());
        } else {
            error.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
                @Override public void onLayoutChange(View v, int left, int top, int right, int bottom,
                        int oldLeft, int oldTop, int oldRight, int oldBottom) {
                    error.removeOnLayoutChangeListener(this);
                    if (Ui.motion()) scroll.smoothScrollTo(0, bottom);
                    else scroll.scrollTo(0, bottom);
                }
            });
        }
        Toast.makeText(activity, message, Toast.LENGTH_LONG).show();
    }

    public void open() {
        if (dialog != null || TunnelService.active >= 0) return;
        LinearLayout form = new LinearLayout(activity);
        form.setOrientation(LinearLayout.VERTICAL);
        int pad = dp(20);
        form.setPadding(pad, dp(8), pad, dp(8));
        TextView intro = new TextView(activity);
        intro.setText(Lang.t("usb_intro"));
        intro.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        intro.setPadding(0, 0, 0, dp(8));
        form.addView(intro);
        EditText name = field(form, Lang.t("usb_domain"),
            InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_VARIATION_URI, EditorInfo.IME_ACTION_NEXT);
        EditText ip = field(form, Lang.t("usb_address"), InputType.TYPE_CLASS_PHONE, EditorInfo.IME_ACTION_NEXT);
        EditText kib = field(form, Lang.t("usb_limit"), InputType.TYPE_CLASS_TEXT, EditorInfo.IME_ACTION_NEXT);
        EditText seconds = field(form, Lang.t("usb_time"), InputType.TYPE_CLASS_TEXT, EditorInfo.IME_ACTION_DONE);
        // Request a numeric keyboard without silently discarding pasted signs or punctuation.
        kib.setRawInputType(InputType.TYPE_CLASS_NUMBER);
        seconds.setRawInputType(InputType.TYPE_CLASS_NUMBER);
        TextView error = new TextView(activity);
        error.setVisibility(View.GONE);
        error.setPadding(0, dp(8), 0, 0);
        error.setHyphenationFrequency(Layout.HYPHENATION_FREQUENCY_NONE);
        error.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        TypedValue tv = new TypedValue();
        if (activity.getTheme().resolveAttribute(android.R.attr.colorError, tv, true)) {
            if (tv.resourceId != 0) error.setTextColor(activity.getColorStateList(tv.resourceId));
            else if (tv.type >= TypedValue.TYPE_FIRST_COLOR_INT && tv.type <= TypedValue.TYPE_LAST_COLOR_INT) {
                error.setTextColor(tv.data);
            }
        }
        form.addView(error);
        TextWatcher clearError = new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) {
                if (error.getVisibility() != View.GONE) {
                    error.setVisibility(View.GONE);
                    error.setText("");
                }
            }
            @Override public void afterTextChanged(Editable s) { }
        };
        name.addTextChangedListener(clearError);
        ip.addTextChangedListener(clearError);
        kib.addTextChangedListener(clearError);
        seconds.addTextChangedListener(clearError);
        ScrollView scroll = new ScrollView(activity);
        scroll.setScrollbarFadingEnabled(false);
        scroll.addView(form);
        if (!show(new AlertDialog.Builder(activity).setTitle(Lang.t("usb_title"))
            .setView(scroll).setNegativeButton(Lang.t("cancel"), null).setPositiveButton(Lang.t("check"), null))) {
            return;
        }
        AlertDialog entry = dialog;
        approve().setOnClickListener(v -> {
            if (dialog != entry || !entry.isShowing()) return;
            UsbProtocol target;
            try { target = new UsbProtocol(name.getText().toString(), ip.getText().toString()); }
            catch (IllegalArgumentException e) {
                showFormError(scroll, error,
                    Lang.t("usb_bad_target"));
                return;
            }
            UsbBudget budget;
            try {
                budget = UsbBudget.parse(target, kib.getText().toString(), seconds.getText().toString(),
                    SystemClock::elapsedRealtime);
            } catch (IllegalArgumentException invalid) {
                showFormError(scroll, error,
                    Lang.t("usb_bad_limits"));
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
        String reminder = retry ? interruption + "\n" + Lang.t("usb_reminder") + "\n\n" : "";
        String limits = budget.restricted() ? Lang.t("usb_limits_own", budget.bytes / 1024, budget.seconds) : Lang.t("usb_limits_full");
        String message = reminder + Lang.t("usb_owner") + "\n\n"
            + budget.target.host + "\n" + budget.target.address + ":443\n\n"
            + Lang.join(Lang.t("usb_allow"), limits, Lang.t("usb_cost"));
        if (!show(new AlertDialog.Builder(activity).setTitle(Lang.t(retry ? "usb_stopped" : "usb_review"))
            .setMessage(message).setNegativeButton(Lang.t("cancel"), null)
            .setPositiveButton(Lang.t(retry ? "usb_confirm_again" : "usb_confirm"), null))) {
            return;
        }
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
        if (!review.isShowing()) {
            stop();
            return;
        }
        long left = budget.millisLeft();
        if (left == 0) {
            finish(Lang.t("usb_expired"));
            return;
        }
        setDialogMessage(review, budget.usage() + "\n\n" + message);
        main.postDelayed(() -> updateReview(review, message, budget), Math.max(10L, Math.min(1000L, left)));
    }

    private void start(UsbBudget budget, boolean retry) {
        if (activity.isFinishing() || activity.isDestroyed()) {
            stop();
            return;
        }
        try {
            Network selected = networks.getActiveNetwork();
            if (TunnelService.active >= 0 || TunnelService.starting() || !CoreSession.current(networks, selected, true)) {
                if (!retry) stop();
                Toast.makeText(activity, Lang.t("pool_need_mobile"),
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
            callback = new LinkCallback() {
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
            if (!show(new AlertDialog.Builder(activity).setTitle(Lang.t("usb_title"))
                .setMessage(Lang.t("usb_waiting")).setNegativeButton(Lang.t("usb_stop"), null))) {
                stop();
                return;
            }
            dialog.getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
            TextView status = dialog.findViewById(android.R.id.message);
            if (status == null) {
                finish(Lang.t("usb_not_started"));
                return;
            }
            Ui.secret(status);
            // Only announce the non-secret status when the user requests it.
            status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_NONE);
            status.setAccessibilityDelegate(new View.AccessibilityDelegate() {
                @Override public void onInitializeAccessibilityNodeInfo(View host, AccessibilityNodeInfo info) {
                    super.onInitializeAccessibilityNodeInfo(host, info);
                    info.setText(proxy == null || proxy.password == null ? null :
                        status.getText().toString().replace(proxy.password, Lang.t("usb_hidden")));
                }
                @Override public void onPopulateAccessibilityEvent(View host, AccessibilityEvent event) { }
                @Override public boolean dispatchPopulateAccessibilityEvent(View host, AccessibilityEvent event) {
                    return false;
                }
                @Override public void sendAccessibilityEvent(View host, int eventType) { }
                @Override public void sendAccessibilityEventUnchecked(View host, AccessibilityEvent event) { }
            });
            status.setSaveEnabled(false);
            status.setTypeface(Typeface.MONOSPACE);
            status.setTextDirection(View.TEXT_DIRECTION_LTR);
            status.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
            update(session);
        } catch (RuntimeException unavailable) {
            finish(Lang.t("usb_not_started"));
        }
    }

    private void update(UsbSession<Network> session) {
        if (proxy != session.proxy) return;
        if (dialog == null || !dialog.isShowing()) {
            stop();
            return;
        }
        UsbBudget budget = proxy.budget;
        UsbProtocol target = budget.target;
        session.tick();
        if (proxy.closed) {
            if (proxy.trafficLimit) finish(Lang.t("usb_traffic_end"));
            else if (budget.millisLeft() == 0) finish(Lang.t("usb_expired"));
            else if (session.failure() == UsbSession.Failure.TIMEOUT)
                review(budget.forReview(), Lang.t("usb_no_answer"));
            else if (session.failure() == UsbSession.Failure.NETWORK)
                review(budget.forReview(), Lang.t("usb_network_lost"));
            else review(budget.forReview(), Lang.t("usb_check_server"));
            return;
        }
        if (proxy.port > 0) {
            setDialogMessage(dialog, target.host + "\n" + target.address + ":443\n" + budget.usage() + "\n\n"
                + Lang.t("usb_phone_port") + "\n--phone-port " + proxy.port
                + "\n" + Lang.t("usb_password") + "\n" + proxy.password
                + "\n\n" + Lang.t("usb_forward") + "\nadb -s SERIAL forward tcp:0 tcp:" + proxy.port
                + "\n\n" + Lang.t("usb_proxy") + "\n127.0.0.1:PORT\n" + Lang.t("usb_login", "workbench")
                + "\n\n" + Lang.t("usb_forward_remove") + "\nadb -s SERIAL forward --remove tcp:PORT");
        } else {
            setDialogMessage(dialog, Lang.t("usb_waiting") + "\n" + budget.usage());
        }
        main.postDelayed(() -> update(session),
            Math.max(10L, Math.min(budget.millisLeft(), session.starting() ? 100L : 1000L)));
    }
}
