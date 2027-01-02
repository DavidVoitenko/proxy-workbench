// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.InetAddresses;
import android.net.Network;
import android.net.NetworkCapabilities;
import android.net.Uri;
import android.os.Build;
import android.os.Handler;
import android.os.Looper;
import android.system.Os;
import android.system.OsConstants;
import android.view.ViewGroup;
import android.webkit.CookieManager;
import android.webkit.RenderProcessGoneDetail;
import android.webkit.WebResourceRequest;
import android.webkit.WebResourceResponse;
import android.webkit.WebSettings;
import android.webkit.WebStorage;
import android.webkit.WebView;
import android.webkit.WebViewClient;
import android.widget.FrameLayout;
import android.widget.LinearLayout;
import java.io.ByteArrayInputStream;
import java.net.InetAddress;
import java.util.Collections;
import java.util.Locale;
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
        HomeNetwork.warn(p);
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
        CookieManager.getInstance().setAcceptThirdPartyCookies(view, false);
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
                return blocked(request.getUrl());
            }
            /** Block non-HTTP(S) schemes and loopback, unspecified or core fake-IP subresources. */
            @Override public WebResourceResponse shouldInterceptRequest(WebView from, WebResourceRequest request) {
                if (blocked(request.getUrl())) {
                    return new WebResourceResponse("text/plain", "utf-8", 403, "Forbidden",
                        Collections.emptyMap(), new ByteArrayInputStream(new byte[0]));
                }
                return null;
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

    @Override public void resumed() {
        if (HomeNetwork.resumed(this) && !HomeNetwork.closed(app) && web != null) web.loadUrl(CHECK);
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

    // Interception sees only the first URL of a redirect chain.
    private static boolean blocked(Uri uri) {
        String scheme = uri.getScheme();
        return (!"http".equalsIgnoreCase(scheme) && !"https".equalsIgnoreCase(scheme)) || blockedHost(uri.getHost());
    }

    private static boolean blockedHost(String rawHost) {
        if (rawHost == null || rawHost.isEmpty() || rawHost.length() > 255) return true;
        String host = rawHost.toLowerCase(Locale.ROOT);
        if (host.startsWith("[") && host.endsWith("]")) host = host.substring(1, host.length() - 1);
        while (host.endsWith(".")) host = host.substring(0, host.length() - 1);
        if (host.isEmpty() || host.equals("localhost") || host.endsWith(".localhost")) return true;
        // Browsers also accept short, octal and hexadecimal forms. Never resolve a name here.
        if (host.indexOf(':') < 0 && !host.matches("(?:[0-9]+|0x[0-9a-f]*)(?:\\.(?:[0-9]+|0x[0-9a-f]*)){0,3}")) return false;
        try {
            byte[] addr = literal(host).getAddress();
            if (addr.length == 16) {
                boolean mapped = true;
                for (int i = 0; i < 10; i++) if (addr[i] != 0) mapped = false;
                if (mapped && addr[10] == (byte) 0xFF && addr[11] == (byte) 0xFF) {
                    addr = new byte[]{addr[12], addr[13], addr[14], addr[15]};
                } else {
                    boolean allZero = true;
                    for (int i = 0; i < 15; i++) if (addr[i] != 0) allZero = false;
                    return allZero && (addr[15] == 0 || addr[15] == 1);
                }
            }
            if (addr.length == 4) {
                int a = addr[0] & 0xFF, b = addr[1] & 0xFF;
                return a == 127 || a == 0 || (a == 198 && (b == 18 || b == 19));
            }
        } catch (IllegalArgumentException invalid) {
            return true;
        }
        return false;
    }

    /** An address in digits. Neither of the two asks a resolver, and both refuse every short or octal form. */
    private static InetAddress literal(String host) {
        if (Build.VERSION.SDK_INT >= 29) return InetAddresses.parseNumericAddress(host);
        InetAddress found = Os.inet_pton(host.indexOf(':') < 0 ? OsConstants.AF_INET : OsConstants.AF_INET6, host);
        if (found == null) throw new IllegalArgumentException();
        return found;
    }

    /** Nothing of such a page stays on the phone. */
    private static void forgetPages(WebView view) {
        view.clearCache(true);
        view.clearFormData();
        CookieManager.getInstance().removeAllCookies(null);
        WebStorage.getInstance().deleteAllData();
    }
}
