// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.AlarmManager;
import android.app.PendingIntent;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.state.Locales;
import org.proxyworkbench.vpn.state.PauseTimer;

/**
 * Schedules timed pause resume and auto turn-off using AlarmManager.setAndAllowWhileIdle.
 * No extra dangerous or exact-alarm permission is required.
 */
public final class PauseAlarm extends BroadcastReceiver {
    public static final String RESUME = "vpn.pause.resume";
    public static final String AUTO_OFF = "vpn.pause.off";
    public static final String ASK_PAUSE = "vpn.pause.ask";

    private static PendingIntent pending(Context context, String action, int requestCode) {
        Intent intent = new Intent(context, PauseAlarm.class).setAction(action);
        return PendingIntent.getBroadcast(context, requestCode, intent,
            PendingIntent.FLAG_UPDATE_CURRENT | PendingIntent.FLAG_IMMUTABLE);
    }

    private static void arm(Context context, String action, int requestCode, long untilMs) {
        AlarmManager alarms = context.getSystemService(AlarmManager.class);
        if (alarms == null) return;
        alarms.setAndAllowWhileIdle(AlarmManager.RTC_WAKEUP, untilMs, pending(context, action, requestCode));
    }

    private static void disarm(Context context) {
        AlarmManager alarms = context.getSystemService(AlarmManager.class);
        if (alarms == null) return;
        alarms.cancel(pending(context, RESUME, 10));
        alarms.cancel(pending(context, AUTO_OFF, 11));
    }

    private static void stopService(Context context, String action) {
        if (TunnelService.active >= 0 || TunnelService.starting()) {
            try { context.startService(new Intent(context, TunnelService.class).setAction(action)); }
            catch (RuntimeException ignored) { /* already stopped */ }
        }
    }

    public static void pause(Context context, long durationMs) {
        if (!PauseTimer.canPause(TunnelService.active >= 0 && TunnelService.health.good(), TunnelService.openSession(), TunnelService.lockdown()))
            return;
        disarm(context);
        PauseTimer timer = PauseTimer.start(PauseTimer.Kind.PAUSE, System.currentTimeMillis(), durationMs);
        QuickStore.timer(context, timer);
        arm(context, RESUME, 10, timer.untilMs);
        AutoRun.halt(false);
        stopService(context, TunnelService.STOP_PAUSED);
        if (TunnelService.changed != null) TunnelService.changed.run();
        Widget.changed(context);
    }

    public static void autoOff(Context context, long durationMs) {
        if (!PauseTimer.canPause(TunnelService.active >= 0 && TunnelService.health.good(), TunnelService.openSession(), TunnelService.lockdown()))
            return;
        disarm(context);
        PauseTimer timer = PauseTimer.start(PauseTimer.Kind.AUTO_OFF, System.currentTimeMillis(), durationMs);
        QuickStore.timer(context, timer);
        arm(context, AUTO_OFF, 11, timer.untilMs);
        if (TunnelService.changed != null) TunnelService.changed.run();
        Widget.changed(context);
    }

    public static void cancel(Context context) {
        disarm(context);
        QuickStore.clearTimer(context);
        Widget.changed(context);
    }

    private static void finishAutoOff(Context context) {
        // The alarm can wake a dead process before Android restarts its sticky service.
        // For a live session the service checks lockdown and newer requests before stopping.
        if (TunnelService.active < 0 && !TunnelService.starting()) {
            TunnelService.clearSavedOn(context);
            AutoNetWatch.manualOff(context);
        }
        cancel(context);
    }

    public static void clearPauseIfPaused(Context context) {
        if (QuickStore.timer(context).kind == PauseTimer.Kind.PAUSE) cancel(context);
    }

    /** Side-effect-free read of the currently active timer for UI rendering. */
    public static PauseTimer peek(Context context) {
        PauseTimer timer = QuickStore.timer(context);
        return timer.active(System.currentTimeMillis()) ? timer : PauseTimer.NONE;
    }

    /** Returns the active timer, handling expired entries immediately so UI never gets stuck. */
    public static PauseTimer current(Context context) {
        PauseTimer timer = QuickStore.timer(context);
        long now = System.currentTimeMillis();
        if (timer.kind == PauseTimer.Kind.NONE) return PauseTimer.NONE;
        if (timer.expired(now)) {
            if (timer.kind == PauseTimer.Kind.PAUSE) resumeNow(context);
            else {
                finishAutoOff(context);
                stopService(context, AUTO_OFF);
            }
            return PauseTimer.NONE;
        }
        if (!timer.active(now)) {
            cancel(context);
            return PauseTimer.NONE;
        }
        return timer;
    }

    public static void resumeNow(Context context) {
        cancel(context);
        Locales.load(context);
        if (TunnelService.active >= 0 || TunnelService.starting()) return;
        if ("vpn".equals(Look.link(context)) || !TunnelService.startable(context)) {
            TunnelService.pauseMissed(context);
            return;
        }
        try {
            if (context.startForegroundService(new Intent(context, TunnelService.class).setAction(TunnelService.AGAIN)
                    .putExtra(AutoNetWatch.EXTRA_AUTO, AutoNetStore.autoStarted(context))) == null) {
                TunnelService.pauseMissed(context);
                return;
            }
            AutoRun.searchNext(context);
        } catch (RuntimeException refused) {
            TunnelService.pauseMissed(context);
        }
    }

    @Override public void onReceive(Context context, Intent intent) {
        if (intent == null || intent.getAction() == null) return;
        Locales.load(context);
        String action = intent.getAction();
        PauseTimer timer = QuickStore.timer(context);
        if (!timer.expired(System.currentTimeMillis())) return; // A newer timer may have replaced this alarm.
        if (RESUME.equals(action) && timer.kind == PauseTimer.Kind.PAUSE) {
            resumeNow(context);
        } else if (AUTO_OFF.equals(action) && timer.kind == PauseTimer.Kind.AUTO_OFF) {
            finishAutoOff(context);
            stopService(context, AUTO_OFF);
        }
    }

    /** Called after phone restart or app update. Returns true when normal restart logic should stand aside. */
    static boolean boot(Context context) {
        PauseTimer timer = QuickStore.timer(context);
        PauseTimer.BootAction action = timer.onBoot(System.currentTimeMillis());
        switch (action) {
            case RESUME_NOW:
                resumeNow(context);
                return true;
            case REARM_PAUSE:
                arm(context, RESUME, 10, timer.untilMs);
                Widget.changed(context);
                return true;
            case STAY_OFF:
                finishAutoOff(context);
                return true;
            case REARM_AUTO_OFF:
                arm(context, AUTO_OFF, 11, timer.untilMs);
                Widget.changed(context);
                return false;
            default:
                Widget.changed(context);
                return false;
        }
    }
}
