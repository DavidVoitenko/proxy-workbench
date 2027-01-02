// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.graphics.Typeface;
import android.net.ConnectivityManager;
import android.net.NetworkCapabilities;
import android.os.Build;
import android.os.PowerManager;
import android.os.StatFs;
import android.provider.Settings;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.Checkup;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.SelfCheck;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.settings.AutoScreen;
import org.proxyworkbench.vpn.screens.settings.UpdateScreen;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.Known;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.state.Crash;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** Runs local and safe network checks in order and offers one button where the app can help. */
public final class HealthScreen extends Screen {
    private boolean running;
    private boolean checkingNetwork;
    private SelfCheck.Input lastInput;
    private SelfCheck.Report report;

    @Override public String title() { return t("health_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        p.lead(page, t("health_lead"), false);
        if (running || checkingNetwork) {
            p.busy(page, t("health_running"), () -> {
                leave();
                redraw();
            });
            return;
        }
        p.main(page, t("health_run"), this::startChecks);
        if (report == null) {
            p.note(page, t("polish_health_next"));
            HelpTreeScreen.offer(p, p.group(page));
            return;
        }

        LinearLayout list = p.group(page);
        for (SelfCheck.Row row : report.rows) {
            LinearLayout item = p.tall(p.bare(list, null));
            p.tile(item, icon(row.level), tint(row.level), p.large() ? 36 : Parts.TILE);
            LinearLayout text = p.text(item, row.title, row.message);
            if (row.action != SelfCheck.Action.NONE) {
                p.second(text, row.actionLabel, () -> perform(row.action));
            }
        }

        p.hint(page, icon(report.overall), report.summary, tint(report.overall));
        HelpTreeScreen.offer(p, p.group(page));
        p.second(page, t("health_copy"), () -> app.copy(report.plainText));
        p.quiet(page, t("write_button"), () -> app.open(new WriteScreen(null, "health", report)));

        LinearLayout more = p.details(page, false);
        p.note(more, t("health_report_note"));
        LinearLayout box = p.card(more);
        TextView raw = p.words(box, "", 13, 400, ui.text());
        raw.setTypeface(Typeface.MONOSPACE);
        raw.setTextDirection(android.view.View.TEXT_DIRECTION_LTR);
        raw.setTextAlignment(android.view.View.TEXT_ALIGNMENT_VIEW_START);
        raw.setText(report.plainText.trim());
    }

    private static String icon(SelfCheck.Level level) {
        switch (level) {
            case OK: return "check";
            case ATTENTION: return "warned";
            default: return "close";
        }
    }

    private static int tint(SelfCheck.Level level) {
        switch (level) {
            case OK: return Parts.GREEN;
            case ATTENTION: return Parts.AMBER;
            default: return Parts.RED;
        }
    }

    private void startChecks() {
        if (running || checkingNetwork) return;
        running = true;
        if (TunnelService.openSession() && TunnelService.health.good()) TunnelService.look();
        SelfCheck.Input input = snapshot(new SelfCheck.Input());
        input.allowedProbed = false;
        input.allowedClockWrong = false;
        input.allowedHasAnswer = false;
        input.directSkippedForPrivacy = false;
        MainActivity owner = app;
        redraw();
        run(() -> Known.listsStatus(owner), null, new Look.Answer<Known.ListsStatus>() {
            @Override public void done(Known.ListsStatus status) {
                input.catalogReadable = status.readable;
                input.listsCount = status.count;
                input.listsUpdatedAtMs = status.updatedAtMs;
                input.listsSource = status.source;
                checkEngine(input);
            }
            @Override public void failed(String code) {
                input.catalogReadable = false;
                input.listsCount = 0;
                input.listsUpdatedAtMs = 0L;
                checkEngine(input);
            }
        });
    }

    private void checkEngine(SelfCheck.Input input) {
        if (app == null || app.top() != this || !running) return;
        ask(Look.engine(app, new Look.Answer<Boolean>() {
            @Override public void done(Boolean ok) {
                answered();
                input.engineOk = Boolean.TRUE.equals(ok);
                maybeCheckNetwork(input);
            }
            @Override public void failed(String code) {
                answered();
                input.engineOk = false;
                maybeCheckNetwork(input);
            }
        }));
    }

    private void maybeCheckNetwork(SelfCheck.Input input) {
        if (app == null || app.top() != this || !running) return;
        snapshot(input);
        applyAllowed(input, WhyScreen.lastAllowed(app));
        if (input.link == null || "vpn".equals(input.link) || input.portal) {
            finish(input);
            return;
        }
        if (WhyScreen.directWouldShow(app)) {
            input.directSkippedForPrivacy = true;
            finish(input);
            return;
        }
        WhyScreen.checkAllowed(app, this, () -> { }, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                applyAllowed(input, result);
                input.directSkippedForPrivacy = false;
                finish(input);
            }
            @Override public void failed(String code) {
                input.allowedProbed = true;
                input.allowedHasAnswer = false;
                finish(input);
            }
        });
    }

    private void checkNetworkNow() {
        if (running || checkingNetwork) return;
        SelfCheck.Input input = lastInput != null ? snapshot(lastInput) : snapshot(new SelfCheck.Input());
        WhyScreen.checkAllowed(app, this, () -> {
            checkingNetwork = true;
            redraw();
        }, new Look.Answer<SiteCheck.Allowed>() {
            @Override public void done(SiteCheck.Allowed result) {
                checkingNetwork = false;
                input.directSkippedForPrivacy = false;
                applyAllowed(input, result);
                finish(input);
            }
            @Override public void failed(String code) {
                checkingNetwork = false;
                input.allowedProbed = true;
                input.allowedHasAnswer = false;
                finish(input);
                app.say(Problem.text(code), Ui.BAD);
            }
        });
    }

    private void applyAllowed(SelfCheck.Input input, SiteCheck.Allowed allowed) {
        if (allowed == null) return;
        input.allowedProbed = true;
        input.allowedClockWrong = allowed.clock;
        input.allowedHasAnswer = allowed.active != null || allowed.clock;
    }

    private void finish(SelfCheck.Input input) {
        running = false;
        checkingNetwork = false;
        snapshot(input);
        lastInput = input;
        report = SelfCheck.evaluate(input);
        redraw();
    }

    private SelfCheck.Input snapshot(SelfCheck.Input input) {
        input.nowMs = System.currentTimeMillis();
        input.appVersion = app.version();
        input.androidRelease = Build.VERSION.RELEASE;
        ConnectivityManager networks = app.getSystemService(ConnectivityManager.class);
        NetworkCapabilities caps = networks == null ? null : networks.getNetworkCapabilities(networks.getActiveNetwork());
        input.link = Look.link(app);
        input.validated = caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_VALIDATED);
        input.portal = Look.portal(app);
        input.netKind = ClosedNetScreen.networkState(app);
        input.vpnActive = TunnelService.active >= 0;
        input.openSession = TunnelService.openSession();
        input.healthState = TunnelService.health.state;
        input.healthCut = TunnelService.health.cut;
        input.poolWorks = TunnelService.phase() == Recovery.Phase.WORKS;
        input.starting = app.starting();
        input.lastFailed = !app.failure.isEmpty();
        Checkup.Result checked = Checkup.result(app);
        input.checkupBadHere = checked != null && checked.here() && checked.bad();
        input.vpnPermitted = app.permitted();
        input.vpnLocked = app.locked;
        input.vpnRefused = !app.failure.isEmpty();
        input.storeReadable = app.store != null;
        input.othersAllowed = Model.others(app);
        input.ownServers = Model.ownServers(app);
        ReserveKeeper.Status reserve = ReserveKeeper.status(app);
        input.reserveCount = reserve.count;
        input.reserveAtSeconds = reserve.at;
        input.reserveRunning = reserve.running;
        input.doubled = Shield.doubled(app) && !Shield.sealed(app); // sealed protection does collect spare servers, see ReserveKeeper
        PowerManager power = app.getSystemService(PowerManager.class);
        input.ignoringBattery = power == null || power.isIgnoringBatteryOptimizations(app.getPackageName());
        input.powerSave = power != null && power.isPowerSaveMode();
        input.restrictedBackground = networks != null
            && networks.getRestrictBackgroundStatus() == ConnectivityManager.RESTRICT_BACKGROUND_STATUS_ENABLED;
        input.notificationsEnabled = TunnelService.tells(app);
        input.freeBytes = availableBytes();
        input.updateReady = AutoUpdate.ready(app);
        input.updateKnown = AutoUpdate.known(app);
        input.autoUpdateOn = AutoUpdate.on(app);
        input.updateSource = AutoUpdate.lastSource(app);
        input.hasCrash = !Crash.text(app).isEmpty();
        return input;
    }

    private long availableBytes() {
        try {
            return new StatFs(app.getNoBackupFilesDir().getPath()).getAvailableBytes();
        } catch (RuntimeException unavailable) {
            return -1L;
        }
    }

    private void perform(SelfCheck.Action action) {
        switch (action) {
            case OPEN_NETWORKS:
                app.networks();
                break;
            case OPEN_SIGN_IN:
                app.open(new SignInScreen());
                break;
            case OPEN_DATE:
                Model.take(app, Trouble.Help.DATE);
                break;
            case OPEN_CLOSED_NET:
                app.open(new ClosedNetScreen());
                break;
            case CHECK_NETWORK:
                checkNetworkNow();
                break;
            case OPEN_VPN_SETTINGS:
                app.vpnSettings();
                break;
            case CONNECT:
                app.home("", Ui.IDLE);
                if (app.idle() && !AutoRun.view().running()) HomeScreen.press(app);
                break;
            case OPEN_KEYS:
                app.open(new KeysScreen());
                break;
            case OPEN_COUNTRIES:
                app.tab(1);
                break;
            case OPEN_ADD_SERVER:
                app.open(new AddScreen());
                break;
            case OPEN_CHECK:
                app.open(new ConnectionScreen());
                break;
            case GO_HOME:
                app.home("", Ui.IDLE);
                break;
            case OPEN_BATTERY:
                app.launch(new Intent(Settings.ACTION_IGNORE_BATTERY_OPTIMIZATION_SETTINGS), -1, "error_generic");
                break;
            case OPEN_AUTO:
                app.open(new AutoScreen());
                break;
            case OPEN_NOTIFICATIONS:
                app.launch(new Intent(Settings.ACTION_APP_NOTIFICATION_SETTINGS)
                    .putExtra(Settings.EXTRA_APP_PACKAGE, app.getPackageName()), -1, "error_generic");
                break;
            case OPEN_STORAGE:
                app.launch(new Intent(Settings.ACTION_INTERNAL_STORAGE_SETTINGS), -1, "error_generic");
                break;
            case OPEN_UPDATE:
                app.open(new UpdateScreen());
                break;
            case SHOW_CRASH:
                Crash.show(app);
                break;
            default:
                break;
        }
    }

    @Override public boolean working() { return running || checkingNetwork; }

    @Override public void resumed() {
        if (!running && !checkingNetwork && lastInput != null) {
            snapshot(lastInput);
            applyAllowed(lastInput, WhyScreen.lastAllowed(app));
            report = SelfCheck.evaluate(lastInput);
            redrawHere();
        }
    }

    @Override public void leave() {
        running = false;
        checkingNetwork = false;
        super.leave();
    }
}
