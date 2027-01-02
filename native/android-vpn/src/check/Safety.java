// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.PendingIntent;
import android.content.Context;
import android.content.Intent;
import android.content.SharedPreferences;
import android.os.SystemClock;
import java.util.Arrays;
import java.util.HashSet;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import org.proxyworkbench.vpn.DiscreetStore;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Verify;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.Health;
import org.proxyworkbench.vpn.state.Lang;

/**
 * Protection from the owner of a stranger's server, and what of it was really seen to work in this connection. The core
 * does the work, see engine/guard.go. The file holds parts of hashes only, which name no server.
 */
public final class Safety {
    private static final int KEPT = 400; // servers with false certificates
    private static final String FILE = "safety", BAD = "bad", ASK = "ask_own", RESUME = "resume", CHECKED_ONLY = "checked_only";
    private static final int LEFT = 6, SILENT = 7; // notifications. TunnelService has 1 to 3, AutoUpdate 4

    // ---- What was measured in this connection. Main thread, never written to a file ----

    /** Something that was seen to be so, and when: System.currentTimeMillis(). */
    private static final class Fact<T> {
        final T value;
        final long at = System.currentTimeMillis();
        Fact(T value) { this.value = value; }
    }

    private static String server;             // the key that the facts are about
    private static Fact<Proof> certificates;  // the last look
    private static Fact<List<Integer>> opened; // Health.SITES
    private static Fact<Boolean> address;     // sites see the server and not this phone
    private static Fact<Boolean> plainClosed; // the core has stopped a page without encryption, as a trial
    private static Fact<Proof> left;          // a server is closed because of this look
    private static int stopped, raised, before, beforeRaised; // of this core, and of those before it in the same connection
    private static int pages;                 // of this core: those of `stopped` that a browser was opening
    private static long stoppedAt;            // SystemClock.elapsedRealtime() of the last page, or 0
    private static Boolean lockdown;          // Android can report this setting only while the VPN is running, and Android 8 and 9 never do

    private static volatile boolean open;     // pages without encryption, until the end of the connection
    private static long connection;           // a confirmation dialog can outlive the connection that opened it
    private static volatile boolean agreed;   // to a stranger's server while the own one is silent
    private static boolean told;              // that the own server is silent
    private static volatile Set<String> bad;  // for good, as Node.place()
    private static volatile String provenCache;
    private static volatile Boolean serverChecked;
    private static final ExecutorService FILES = Executors.newSingleThreadExecutor(work -> new Thread(work, "safety-store"));
    private static final Set<String> doubtful = java.util.Collections.synchronizedSet(new java.util.LinkedHashSet<>()); // until the app ends

    private Safety() { }

    private static SharedPreferences memory(Context context) { return context.getSharedPreferences(FILE, Context.MODE_PRIVATE); }

    // ---- Servers with false certificates ----

    private static synchronized Set<String> bad(Context context) {
        Set<String> known = bad;
        if (known == null) {
            known = new LinkedHashSet<>(Arrays.asList(memory(context).getString(BAD, "").split(" ")));
            known.remove("");
            bad = known;
        }
        return known;
    }

    public static boolean any(Context context) { return !bad(context).isEmpty() || !doubtful.isEmpty(); }

    /** Any thread. The server may stand in the lists with other accounts too, so its address decides. */
    public static boolean bad(Context context, OpenNodes.Node node) {
        synchronized (doubtful) { if (Proof.bad(node, doubtful)) return true; }
        return Proof.bad(node, bad(context));
    }

    private static synchronized void condemn(Context context, String place) {
        Set<String> next = new LinkedHashSet<>(bad(context));
        next.add(place);
        while (next.size() > KEPT) next.remove(next.iterator().next());
        bad = next;
        String joined = String.join(" ", next);
        Context app = context.getApplicationContext();
        FILES.execute(() -> memory(app).edit().putString(BAD, joined).apply());
    }

    // ---- The session ----

    private static long day() { return System.currentTimeMillis() / 86_400_000; }

    /** On the thread of the session. */
    public static byte[] guarded(Context context, OpenNodes nodes, byte[] request, boolean check) {
        Set<String> closed = new HashSet<>(bad(context));
        synchronized (doubtful) { closed.addAll(doubtful); }
        // A check carries nothing of the person. Closed to it, a server that nobody has asked would stand on the page as dead.
        boolean refused = !AutoRun.strangers(context) || !check && AutoRun.asks(context, nodes);
        String proven = provenCache;
        if (proven == null) {
            proven = memory(context).getString("proven", "");
            provenCache = proven;
        }
        return Proof.guarded(request, nodes, closed, refused, proven, day(), open,
            Lang.t("safe_home_stopped"), Lang.t("safe_page_text"));
    }

    /** Another core starts, and it counts from zero. */
    public static void begins() {
        about(""); // a new core or network needs its own measurements even at the same server
        before += stopped;
        beforeRaised += raised;
        stopped = raised = pages = 0;
    }

    private static void about(String key) {
        if (key.equals(server)) return;
        server = key;
        certificates = null;
        opened = null;
        address = plainClosed = null;
        serverChecked = null;
    }

    public static void state(Context context, Health health, Boolean locked) {
        lockdown = locked;
        if (health.state != Health.State.CONNECTED) return;
        // The next loss of the own server is asked about again. While a search with strangers runs beside it, the answer counts.
        if (health.stranger || !AutoRun.view().running()) agreed = health.stranger;
        // A saved choice alone proves no consent. Remember only a connection that actually worked, until it ends.
        String resume = health.stranger && server != null && !server.isEmpty() && AutoRun.strangers(context) ? server.substring(0, 16) : "";
        if (!resume.equals(memory(context).getString(RESUME, ""))) memory(context).edit().putString(RESUME, resume).apply();
        untell(context);
    }

    public static void ended(Context context) {
        lockdown = null; // Android can change it while no VPN is running
        connection++;
        memory(context).edit().remove(RESUME).apply();
        untell(context);
        server = null;
        about("");
        left = null;
        open = agreed = false;
        stopped = raised = pages = before = beforeRaised = 0;
        stoppedAt = 0;
    }

    public static void heard(Context context, OpenNodes nodes, OpenNodes.Report report) {
        if (report.pages > pages) stoppedAt = SystemClock.elapsedRealtime();
        stopped = report.stopped;
        pages = report.pages;
        raised = report.raised;
        List<OpenNodes.Node> used = nodes.used(); // Tor stands in no list
        if (report.now >= 0 && report.now < used.size()) {
            about(used.get(report.now).key);
            serverChecked = Verify.checked(used.get(report.now));
            Boolean hidden = report.exit == null ? null : report.exit.hidden;
            if (hidden != null && (address == null || !address.value.equals(hidden))) address = new Fact<>(hidden);
        }
        Proof proof = report.proof;
        if (proof == null || proof.at < 0 || proof.at >= used.size()) return;
        OpenNodes.Node node = used.get(proof.at);
        String currentProven = provenCache;
        if (currentProven == null) currentProven = memory(context).getString("proven", "");
        String nextProven = proof.proven(currentProven, day());
        if (!nextProven.equals(currentProven)) {
            provenCache = nextProven;
            Context app = context.getApplicationContext();
            FILES.execute(() -> memory(app).edit().putString("proven", nextProven).apply());
        }
        if (!proof.over()) {
            if (!node.key.equals(server)) return;
            // A false certificate that was seen once does not become a tick again, whatever this server shows later.
            if (certificates == null || !certificates.value.word.equals("unclear") || proof.word.equals("unclear")) certificates = new Fact<>(proof);
            if (proof.first) opened = new Fact<>(proof.opened);
            plainClosed = new Fact<>(proof.closed);
            return;
        }
        left = new Fact<>(proof);
        // The next connection through Tor ends at another station, so there is nobody to keep in mind.
        if (node == OpenNodes.TOR) tell(context, LEFT, Lang.t("safe_left"), Lang.t("safe_left_more"));
        else if (proof.forged()) {
            condemn(context, node.place());
            tell(context, LEFT, Lang.t("safe_left"), Lang.t("safe_left_more"));
        } else {
            synchronized (doubtful) {
                while (doubtful.size() >= KEPT && !doubtful.contains(node.place())) {
                    java.util.Iterator<String> it = doubtful.iterator();
                    if (it.hasNext()) { it.next(); it.remove(); }
                }
                doubtful.add(node.place());
            }
        }
        AutoRun.betrayed();
    }

    /** Nobody may be looking at the page when it happens. */
    private static void tell(Context context, int id, String title, String text) {
        NotificationManager manager = context.getSystemService(NotificationManager.class);
        boolean quiet = DiscreetStore.disguised(context);
        if (quiet) { title = DiscreetStore.appLabel(context); text = Lang.t("discreet_note_check"); }
        NotificationChannel channel = new NotificationChannel(FILE, Lang.t(quiet ? "discreet_channel" : "safe_title"), NotificationManager.IMPORTANCE_DEFAULT);
        if (quiet) channel.setLockscreenVisibility(Notification.VISIBILITY_SECRET);
        manager.createNotificationChannel(channel);
        manager.notify(id, new Notification.Builder(context, FILE).setSmallIcon(TunnelService.icon(context)).setAutoCancel(true)
            .setVisibility(quiet ? Notification.VISIBILITY_SECRET : Notification.VISIBILITY_PRIVATE)
            .setContentTitle(title).setContentText(text).setStyle(new Notification.BigTextStyle().bigText(text))
            .setContentIntent(PendingIntent.getActivity(context, 0, new Intent(context, MainActivity.class), PendingIntent.FLAG_IMMUTABLE)).build());
    }

    /** The own server answers again, or nobody waits for it any more. */
    private static void untell(Context context) {
        if (told) context.getSystemService(NotificationManager.class).cancel(SILENT);
        told = false;
    }

    // ---- Choices of the person ----

    /** Whether a stranger's server has to wait for an answer, because the person has one of their own. */
    public static boolean asks(Context context, OpenNodes state) {
        return !agreed && AutoWay.hasOwn(state) && asking(context); // the saved choice may be a stranger's server of the last connection
    }

    public static boolean asking(Context context) { return memory(context).getBoolean(ASK, true); }

    public static void asking(Context context, boolean on) { memory(context).edit().putBoolean(ASK, on).apply(); }

    /** Off by default: only connect to servers whose identity is checked (fewer servers). */
    public static boolean checkedOnly(Context context) { return memory(context).getBoolean(CHECKED_ONLY, false); }

    public static void checkedOnly(Context context, boolean on) { memory(context).edit().putBoolean(CHECKED_ONLY, on).apply(); }

    /** Whether the outer server of the current connection has a checked identity, or null if unknown. */
    public static Boolean serverChecked() { return serverChecked; }

    /** For this connection. */
    public static void agree() { agreed = true; }

    public static boolean continuing(Context context, OpenNodes state) {
        return AutoRun.strangers(context) && state.picked != null && state.picked.substring(0, 16).equals(memory(context).getString(RESUME, ""));
    }

    public static void revoked(Context context) {
        over();
        memory(context).edit().remove(RESUME).apply();
        if (open) plain(false);
    }

    /** Android or an update has interrupted a connection, and it goes on without a press. The answer of that time still counts. */
    public static void resumed(OpenNodes state) {
        if (state.mode == OpenNodes.Mode.PICKED && state.strangers.contains(state.picked)) agree();
    }

    /** The search has ended without a connection or on the own server, so the next one asks again. */
    public static void over() { agreed = false; }

    /** In split mode ordinary sites can still open directly while the person decides. */
    public static void silent(Context context, boolean everything) {
        boolean first = !told;
        told = true;
        if (first && TunnelService.changed == null) tell(context, SILENT, Lang.t("safe_own_silent"),
            Lang.t(everything ? "safe_own_silent_more" : "health_ordinary_open"));
    }

    /** Pages without encryption through a stranger's server, until the end of the connection. */
    public static void plain(boolean opened) {
        open = opened;
        plainClosed = null;
        TunnelService.plain(opened);
    }

    // ---- For the page ----

    public static boolean plain() { return open; }
    public static long connection() { return connection; }
    public static Boolean lockdown() { return lockdown; }
    public static int stopped() { return before + stopped; }
    /**
     * What the main page has to say, or null: a page was stopped a moment ago, and somebody may be looking for the reason (only
     * pages of a browser count, not what apps ask in the background), or nobody knows whether this server shows genuine sites.
     */
    public static String notice() {
        if (stoppedAt > 0 && SystemClock.elapsedRealtime() - stoppedAt < 120_000) return Lang.t("safe_home_stopped");
        Health health = TunnelService.health;
        return health.state == Health.State.CONNECTED && health.stranger && certificates != null && !certificates.value.genuine()
            ? Lang.t("safe_home_unclear") : null;
    }
    public static int raised() { return beforeRaised + raised; }
    public static int condemned(Context context) { return bad(context).size(); }

    /** One line of "What is protected now". */
    public static final class Line {
        public static final int GOOD = 0, WAIT = 1, BAD = 2;
        public final int kind;
        public final String title, hint;
        Line(int kind, String title, String hint) {
            this.kind = kind;
            this.title = title;
            this.hint = hint;
        }
    }

    private static String names(List<Integer> sites, String[] all) {
        StringBuilder names = new StringBuilder();
        for (int site : sites) if (site < all.length) names.append(names.length() == 0 ? "" : ", ").append(all[site]);
        return names.toString();
    }

    private static String at(Context context, String more, long time) { return Lang.join(more, at(context, time)); }

    private static String at(Context context, long time) {
        return Lang.t("safe_at", android.text.format.DateFormat.getTimeFormat(context).format(new java.util.Date(time)));
    }

    /** Nothing here is a promise: a tick stands only for something that was seen in this connection. Empty without one. */
    public static List<Line> lines(Context context, boolean everything) {
        List<Line> lines = new java.util.ArrayList<>();
        Health health = TunnelService.health;
        if (left != null) lines.add(new Line(Line.BAD, Lang.t(left.value.forged() ? "safe_left" : left.value.mute() ? "safe_left_mute" : "safe_left_doubt"),
            Lang.t(left.value.forged() ? "safe_left_more" : "safe_left_doubt_more")));
        if (health.state != Health.State.CONNECTED) return lines;
        Exit exit = TunnelService.exit;
        if (address == null && health.pair && health.stranger) lines.add(new Line(Line.WAIT, Lang.t("safe_address_pair"), ""));
        else if (address == null && exit != null && exit.settled) lines.add(new Line(Line.BAD, Lang.t("safe_address_unknown"), Lang.t("home_sees", Lang.quoted(exit.address))));
        else if (address == null) lines.add(new Line(Line.WAIT, Lang.t("safe_address_wait"), ""));
        else if (!address.value) lines.add(new Line(Line.BAD, Lang.t("safe_address_bad"), at(context, address.at)));
        else {
            int apart = TunnelService.apart();
            String exceptions = apart == 0 ? "" : Lang.t("pool_apps_outside") + " (" + Lang.number(apart) + ").";
            String more = Lang.join(everything ? "" : Lang.t("safe_address_some_more"), exceptions);
            lines.add(new Line(Line.GOOD, Lang.t(everything ? "safe_address" : "safe_address_some"), at(context, more, address.at)));
        }
        if (serverChecked != null) {
            lines.add(serverChecked
                ? new Line(Line.GOOD, Lang.t("seal_id_checked"), Lang.t("seal_id_checked_hint"))
                : new Line(Line.BAD, Lang.t("seal_id_unchecked"), Lang.t("seal_id_unchecked_hint")));
        }
        if (health.sealed) {
            lines.add(new Line(Line.GOOD, Lang.t("seal_guard_line"), Lang.t("seal_guard_line_hint")));
        }
        if (!health.stranger) return lines; // the rest is about servers of strangers
        if (certificates == null) lines.add(new Line(Line.WAIT, Lang.t("safe_certificates_wait"), ""));
        else if (certificates.value.genuine()) lines.add(new Line(Line.GOOD, Lang.t("safe_certificates"), at(context, names(certificates.value.sites, Proof.WATCHED) + ".", certificates.at)));
        else lines.add(new Line(Line.BAD, Lang.t("safe_certificates_unclear"), at(context, Lang.t("safe_browser"), certificates.at)));
        if (open) lines.add(new Line(Line.BAD, Lang.t("safe_plain_open"), Lang.t("safe_plain_open_more")));
        else if (plainClosed != null && plainClosed.value) lines.add(new Line(Line.GOOD, Lang.t("safe_plain_closed"), at(context, plainClosed.at)));
        else lines.add(new Line(plainClosed == null ? Line.WAIT : Line.BAD, Lang.t(plainClosed == null ? "safe_plain_wait" : "safe_plain_unproven"), ""));
        if (opened != null) {
            String names = names(opened.value, Health.SITES);
            lines.add(names.isEmpty() ? new Line(Line.BAD, Lang.t("safe_sites_none"), at(context, opened.at))
                : new Line(Line.GOOD, Lang.t("safe_sites", names), at(context, opened.at)));
        }
        return lines;
    }

    /** Changes with everything that the rows say. */
    public static String version(Context context) {
        StringBuilder text = new StringBuilder();
        for (Line line : lines(context, true)) text.append(line.kind).append(line.title).append(line.hint);
        return text.append(stopped()).append(':').append(raised()).append(open).append(lockdown).append(condemned(context))
            .append(serverChecked).append(checkedOnly(context)).append(TunnelService.health.state).toString();
    }
}
