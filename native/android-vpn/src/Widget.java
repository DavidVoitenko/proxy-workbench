// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.KeyguardManager;
import android.app.PendingIntent;
import android.appwidget.AppWidgetManager;
import android.appwidget.AppWidgetProvider;
import android.content.ComponentName;
import android.content.Context;
import android.content.Intent;
import android.content.res.Configuration;
import android.content.res.Resources;
import android.net.VpnService;
import android.widget.RemoteViews;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Discreet;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Locales;
import org.proxyworkbench.vpn.state.PauseTimer;
import org.proxyworkbench.vpn.state.TileFace;
import org.proxyworkbench.vpn.state.WidgetFace;
import org.proxyworkbench.vpn.ui.Theme;

/** Home screen widget (2x1 and larger) sharing the same guards as QuickTile. */
public final class Widget extends AppWidgetProvider {
    static final String TOGGLE = "vpn.widget.toggle";
    private static String shown;

    @Override public void onUpdate(Context context, AppWidgetManager manager, int[] ids) {
        draw(context, manager, ids, true);
    }

    @Override public void onReceive(Context context, Intent intent) {
        if (intent != null && TOGGLE.equals(intent.getAction())) {
            Locales.load(context);
            toggle(context);
            changed(context);
            return;
        }
        super.onReceive(context, intent);
    }

    public static void changed(Context context) {
        if (context == null) return;
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        if (manager == null) return;
        int[] ids = manager.getAppWidgetIds(new ComponentName(context, Widget.class));
        if (ids == null || ids.length == 0) {
            shown = null;
            return;
        }
        draw(context, manager, ids, false);
    }

    /** Asks Android to pin this widget on the home screen. False when unsupported or refused. */
    public static boolean offer(Context context) {
        AppWidgetManager manager = AppWidgetManager.getInstance(context);
        if (manager == null || !manager.isRequestPinAppWidgetSupported()) return false;
        try {
            return manager.requestPinAppWidget(new ComponentName(context, Widget.class), null, null);
        } catch (RuntimeException refused) {
            return false;
        }
    }

    private static WidgetFace face(Context context) {
        Health quiet = AutoRun.present();
        boolean session = TunnelService.active >= 0 || TunnelService.starting();
        boolean search = AutoRun.view().running();
        boolean pool = TunnelService.active >= 0 && !TunnelService.openSession();
        Health.State state = pool ? TileFace.pool(TunnelService.phase())
            : quiet != null ? quiet.state
            : TileFace.during(search, AutoRun.view().recovering(), TunnelService.health.state);
        Exit exit = quiet != null ? AutoRun.presentExit() : TunnelService.exit;
        String code = pool || exit == null ? null : exit.country;
        String name = code == null ? null : Countries.name(code);
        boolean on = session || search;
        String pausedUntil = null;
        if (!on) {
            PauseTimer timer = PauseAlarm.peek(context);
            if (timer.paused(System.currentTimeMillis())) pausedUntil = QuickStore.formatClock(context, timer.untilMs);
        }
        boolean failed = AutoRun.view().failed() || TunnelService.neverStarted();
        return WidgetFace.of(state, on, failed, name, code, pausedUntil);
    }

    private static boolean dark(Context context) {
        int mode = Theme.mode(context);
        if (mode == Configuration.UI_MODE_NIGHT_YES) return true;
        if (mode == Configuration.UI_MODE_NIGHT_NO) return false;
        return (context.getResources().getConfiguration().uiMode & Configuration.UI_MODE_NIGHT_MASK)
            == Configuration.UI_MODE_NIGHT_YES;
    }

    private static int res(Resources r, String name, String type, String pkg) {
        return r.getIdentifier(name, type, pkg);
    }

    private static void draw(Context context, AppWidgetManager manager, int[] ids, boolean force) {
        Locales.load(context);
        WidgetFace face = face(context);
        boolean dark = dark(context);
        Discreet.Appearance appearance = DiscreetStore.appearance(context);
        boolean quiet = appearance.disguised();
        String label = quiet ? Lang.t(Discreet.neutralWidgetKey(face.kind)) : face.label;
        String actionKey = quiet ? Discreet.neutralWidgetActionKey(face.on) : face.actionKey;
        String key = appearance.id + ":" + dark + ":" + Lang.t("language_code") + ":" + face.kind + ":" + face.lit + ":" + label
            + ":" + face.countryCode + ":" + actionKey + ":" + java.util.Arrays.toString(ids);
        if (!force && key.equals(shown)) return;
        Resources r = context.getResources();
        String pkg = context.getPackageName();
        int layoutId = res(r, "widget_vpn", "layout", pkg);
        int rootId = res(r, "widget_root", "id", pkg);
        int flagId = res(r, "widget_flag", "id", pkg);
        int stateId = res(r, "widget_state", "id", pkg);
        int buttonId = res(r, "widget_button", "id", pkg);
        if (layoutId == 0 || rootId == 0 || flagId == 0 || stateId == 0 || buttonId == 0) return;
        shown = key;

        String bgName = dark ? "widget_bg_dark" : "widget_bg_light";
        String btnName = face.lit
            ? (dark ? "widget_btn_on_dark" : "widget_btn_on_light")
            : face.kind == WidgetFace.Kind.PAUSED
                ? (dark ? "widget_btn_pause_dark" : "widget_btn_pause_light")
                : (dark ? "widget_btn_off_dark" : "widget_btn_off_light");
        int bgId = res(r, bgName, "drawable", pkg);
        int btnBgId = res(r, btnName, "drawable", pkg);
        int textColor = dark ? 0xFFF9FCFB : 0xFF102320;
        int iconColor = face.lit ? (dark ? 0xFF021612 : 0xFFFFFFFF)
            : face.kind == WidgetFace.Kind.PAUSED ? (dark ? 0xFFFFD993 : 0xFF6B3F00)
            : (dark ? 0xFFD0DBDA : 0xFF304F47);

        PendingIntent openApp = PendingIntent.getActivity(context, 4,
            new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
        PendingIntent toggleIntent = PendingIntent.getBroadcast(context, 5,
            new Intent(context, Widget.class).setAction(TOGGLE),
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);

        android.graphics.Bitmap flag = quiet ? DiscreetStore.widgetIcon(context, dark) : WidgetFlag.draw(context, face.countryCode, dark);
        String rootDesc = quiet ? Lang.join(DiscreetStore.appLabel(context), label)
            : Lang.join("Workbench VPN", label, Lang.t("quick_widget_desc"));
        for (int id : ids) {
            RemoteViews views = new RemoteViews(pkg, layoutId);
            if (bgId != 0) views.setInt(rootId, "setBackgroundResource", bgId);
            if (btnBgId != 0) views.setInt(buttonId, "setBackgroundResource", btnBgId);
            views.setImageViewBitmap(flagId, flag);
            views.setTextViewText(stateId, label);
            views.setTextColor(stateId, textColor);
            views.setInt(buttonId, "setColorFilter", iconColor);
            views.setContentDescription(rootId, rootDesc);
            views.setContentDescription(buttonId, Lang.t(actionKey));
            views.setOnClickPendingIntent(rootId, openApp);
            views.setOnClickPendingIntent(buttonId, toggleIntent);
            manager.updateAppWidget(id, views);
        }
    }

    private static void toggle(Context context) {
        act(context, false);
    }

    static void connectOnly(Context context) {
        act(context, true);
    }

    private static void act(Context context, boolean shortcut) {
        WidgetFace face = face(context);
        boolean asked = AutoRun.asked(context);
        // Same rule as QuickTile: prepare() is only called when no other VPN runs.
        boolean permitted;
        try { permitted = !face.on && asked && !"vpn".equals(Look.link(context)) && VpnService.prepare(context) == null; }
        catch (RuntimeException unavailable) { permitted = false; }
        boolean saved = permitted && TunnelService.startable(context);
        switch (shortcut ? face.shortcut(asked, permitted, saved) : face.tap(asked, permitted, saved)) {
            case STOP:
                KeyguardManager keys = context.getSystemService(KeyguardManager.class);
                if (keys != null && keys.isKeyguardLocked()) {
                    open(context);
                } else {
                    PauseAlarm.cancel(context);
                    AutoRun.halt();
                    if (TunnelService.active >= 0 || TunnelService.starting()) {
                        try { context.startService(new Intent(context, TunnelService.class).setAction(TunnelService.STOP)); }
                        catch (RuntimeException refused) { open(context); }
                    }
                }
                break;
            case RESUME:
                PauseAlarm.cancel(context);
                start(context);
                break;
            case START:
                PauseAlarm.clearPauseIfPaused(context);
                start(context);
                break;
            default:
                open(context);
        }
    }

    private static void start(Context context) {
        AutoRun.searchNext(context);
        try {
            context.startForegroundService(new Intent(context, TunnelService.class).setAction(TunnelService.AGAIN));
        } catch (RuntimeException refused) {
            open(context);
        }
    }

    private static void open(Context context) {
        Intent window = new Intent(context, MainActivity.class).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
        try { context.startActivity(window); }
        catch (RuntimeException ignored) { /* launcher blocks start */ }
    }
}
