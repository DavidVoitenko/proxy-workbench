// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Handler;
import android.os.Looper;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebSettings;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/**
 * The page on which a hotel, a cafe or a train wants a sign-in. A browser is inside the VPN, and no server can be reached
 * before the sign-in. This app is outside of its own VPN, so this one page goes past it and all others stay closed.
 */
public final class SignInScreen extends Screen {
    /** Answers without encryption, so that the network can put its own page there. Android asks the same address. */
    private static final String CHECK = "http://connectivitycheck.gstatic.com/generate_204";

    private final Handler main = new Handler(Looper.getMainLooper());
    private ConnectivityManager.NetworkCallback watcher;
    private WebView web;

    @Override public String title() { return t("help_sign_in"); }

    @Override public String saved() { return null; }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.hint(page, "globe", t("sign_in_past"), Parts.AMBER);
        if (web == null) {
            try { web = fresh(); }
            catch (RuntimeException none) { // a phone without the WebView of Android
                page.post(() -> {
                    if (app.top() != this) return;
                    app.onBackPressed();
                    app.launch(new Intent(Intent.ACTION_VIEW, Uri.parse(CHECK)), -1, "error_generic");
                });
                return;
            }
            web.loadUrl(CHECK);
        } else if (web.getParent() != null) ((ViewGroup) web.getParent()).removeView(web); // drawn again, the page stays
        // The rest of the screen, however long the page is. It moves by itself inside.
        FrameLayout frame = new FrameLayout(app) {
            @Override protected void onMeasure(int width, int height) {
                super.onMeasure(width, MeasureSpec.getMode(height) == MeasureSpec.EXACTLY ? height : MeasureSpec.makeMeasureSpec(ui.dp(220), MeasureSpec.EXACTLY));
            }
        };
        frame.addView(web, new FrameLayout.LayoutParams(-1, -1));
        LinearLayout.LayoutParams rest = new LinearLayout.LayoutParams(-1, 0, 1);
        rest.topMargin = ui.dp(12);
        page.addView(frame, rest);
        if (watcher == null) watch();
    }

    private WebView fresh() {
        WebView view = new WebView(app);
        forgetPages(view);
        WebSettings settings = view.getSettings();
        settings.setJavaScriptEnabled(true); // hardly any such page works without it
        settings.setDomStorageEnabled(true);
        settings.setCacheMode(WebSettings.LOAD_NO_CACHE);
        settings.setAllowFileAccess(false);
        settings.setAllowContentAccess(false);
        settings.setGeolocationEnabled(false);
        view.setWebViewClient(new WebViewClient() {
            /** Only pages. No other app opens from here. */
            @Override public boolean shouldOverrideUrlLoading(WebView from, WebResourceRequest request) {
                String scheme = request.getUrl().getScheme();
                return !"http".equals(scheme) && !"https".equals(scheme);
            }
            /** Android itself looks again only after minutes, and learns of the sign-in only when it is asked to look. */
            @Override public void onPageFinished(WebView from, String address) {
                ConnectivityManager networks = app.getSystemService(ConnectivityManager.class);
                Network network = networks.getActiveNetwork();
                if (network != null && Look.portal(app)) networks.reportNetworkConnectivity(network, true);
            }
            @Override public boolean onRenderProcessGone(WebView from, RenderProcessGoneDetail detail) {
                main.post(() -> { if (web == from) end(t("error_generic"), Ui.BAD); });
                return true; // the page is lost, not the app
            }
        });
        return view;
    }

    /** Closes the page as soon as Android sees the open internet. */
    private void watch() {
        ConnectivityManager.NetworkCallback mine = new ConnectivityManager.NetworkCallback() {
            @Override public void onCapabilitiesChanged(Network network, NetworkCapabilities caps) {
                if (caps.hasTransport(NetworkCapabilities.TRANSPORT_VPN) || !caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED)
                    || caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_CAPTIVE_PORTAL)) return;
                if (watcher == this) end("", Ui.IDLE); // the search sees the same and goes on by itself
            }
        };
        try { app.getSystemService(ConnectivityManager.class).registerDefaultNetworkCallback(mine, main); }
        catch (RuntimeException full) { return; } // the person goes back alone
        watcher = mine;
    }

    private void end(String text, int tone) {
        MainActivity window = app;
        closed();
        if (window.top() == this) window.home(text, tone);
    }

    /** Neither the code from a message nor the page is lost when the person looks into another app. */
    @Override public void closed() {
        main.removeCallbacksAndMessages(null);
        if (watcher != null) app.getSystemService(ConnectivityManager.class).unregisterNetworkCallback(watcher);
        watcher = null;
        if (web == null) return;
        WebView old = web;
        web = null;
        if (old.getParent() != null) ((ViewGroup) old.getParent()).removeView(old);
        old.stopLoading();
        forgetPages(old);
        old.destroy();
    }

    /** Nothing of such a page stays on the phone. */
    private static void forgetPages(WebView view) {
        view.clearCache(true);
        view.clearFormData();
        CookieManager.getInstance().removeAllCookies(null);
        WebStorage.getInstance().deleteAllData();
    }
}
