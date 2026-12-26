// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Calendar;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.TimeZone;

/** Pure decision logic and labels for automatic VPN connection on unfamiliar networks. No Android imports. */
public final class AutoNet {
    public static final int MAX_HOMES = 32;

    public enum HomeAction {
        NOTHING,
        TURN_OFF_AUTO;

        public static HomeAction actionOf(String name) {
            if (TURN_OFF_AUTO.name().equals(name)) return TURN_OFF_AUTO;
            return NOTHING;
        }
    }

    public enum NetKind { NONE, WIFI, MOBILE, OTHER, FOREIGN_VPN }

    public enum Action { NONE, CONNECT, NOTIFY_CONNECT, DISCONNECT_AUTO }

    public static final class Home {
        public final String id;
        public final long addedMs;

        public Home(String id, long addedMs) {
            this.id = id;
            this.addedMs = addedMs;
        }
    }

    public static final class Config {
        public static final Config DEFAULT = new Config(false, false, HomeAction.NOTHING, Collections.<Home>emptyList());

        public final boolean wifiStrange;
        public final boolean mobile;
        public final HomeAction homeAction;
        public final List<Home> homes;

        public Config(boolean wifiStrange, boolean mobile, HomeAction homeAction, List<Home> homes) {
            this.wifiStrange = wifiStrange;
            this.mobile = mobile;
            this.homeAction = homeAction == null ? HomeAction.NOTHING : homeAction;
            this.homes = homes == null
                ? Collections.<Home>emptyList()
                : Collections.unmodifiableList(new ArrayList<>(homes));
        }

        public boolean enabled() {
            return wifiStrange || mobile;
        }
    }

    public static final class Input {
        public final NetKind kind;
        public final String netId;
        public final boolean portal;
        public final boolean vpnRunning;
        public final boolean poolActive;
        public final boolean alwaysOn;
        public final boolean lockdown;
        public final boolean paused;
        public final boolean vpnPrepared;
        public final boolean asked;
        public final boolean startable;
        public final boolean autoStarted;
        public final String manualOffNetId;
        public final String notifiedNetId;

        public Input(NetKind kind, String netId, boolean portal, boolean vpnRunning, boolean poolActive,
                     boolean alwaysOn, boolean lockdown, boolean paused, boolean vpnPrepared, boolean asked,
                     boolean startable, boolean autoStarted, String manualOffNetId, String notifiedNetId) {
            this.kind = kind == null ? NetKind.NONE : kind;
            this.netId = netId;
            this.portal = portal;
            this.vpnRunning = vpnRunning;
            this.poolActive = poolActive;
            this.alwaysOn = alwaysOn;
            this.lockdown = lockdown;
            this.paused = paused;
            this.vpnPrepared = vpnPrepared;
            this.asked = asked;
            this.startable = startable;
            this.autoStarted = autoStarted;
            this.manualOffNetId = manualOffNetId;
            this.notifiedNetId = notifiedNetId;
        }
    }

    public static final class Decision {
        public final Action action;
        public final String nextManualOffNetId;
        public final String nextNotifiedNetId;
        public final boolean clearAutoStarted;

        public Decision(Action action, String nextManualOffNetId, String nextNotifiedNetId, boolean clearAutoStarted) {
            this.action = action;
            this.nextManualOffNetId = nextManualOffNetId;
            this.nextNotifiedNetId = nextNotifiedNetId;
            this.clearAutoStarted = clearAutoStarted;
        }
    }

    private AutoNet() { }

    public static boolean validId(String id) {
        if (id == null || id.length() < 16 || id.length() > 64) return false;
        for (int i = 0; i < id.length(); i++) {
            char c = id.charAt(i);
            boolean hex = (c >= '0' && c <= '9') || (c >= 'a' && c <= 'f');
            if (!hex) return false;
        }
        return true;
    }

    public static List<Home> parseHomes(String text) {
        if (text == null || text.isEmpty()) return Collections.emptyList();
        List<Home> result = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (String line : text.split("\n")) {
            String trimmed = line.trim();
            if (trimmed.isEmpty()) continue;
            String[] parts = trimmed.split(" ");
            if (parts.length != 2) continue;
            String id = parts[0];
            if (!validId(id) || seen.contains(id)) continue;
            long addedMs;
            try {
                addedMs = Long.parseLong(parts[1]);
            } catch (NumberFormatException ignored) {
                continue;
            }
            if (addedMs <= 0L) continue;
            seen.add(id);
            result.add(new Home(id, addedMs));
            if (result.size() >= MAX_HOMES) break;
        }
        return Collections.unmodifiableList(result);
    }

    public static String formatHomes(List<Home> homes) {
        if (homes == null || homes.isEmpty()) return "";
        StringBuilder out = new StringBuilder();
        for (Home home : homes) {
            if (home == null || !validId(home.id) || home.addedMs <= 0L) continue;
            out.append(home.id).append(' ').append(home.addedMs).append('\n');
        }
        return out.toString();
    }

    public static List<Home> addHome(List<Home> homes, String id, long nowMs) {
        List<Home> copy = new ArrayList<>();
        if (homes != null) {
            for (Home h : homes) {
                if (h != null && validId(h.id)) copy.add(h);
            }
        }
        if (!validId(id)) return Collections.unmodifiableList(copy);
        List<Home> next = new ArrayList<>(Math.min(MAX_HOMES, copy.size() + 1));
        next.add(new Home(id, Math.max(1L, nowMs)));
        for (Home h : copy) {
            if (id.equals(h.id)) continue;
            if (next.size() >= MAX_HOMES) break;
            next.add(h);
        }
        return Collections.unmodifiableList(next);
    }

    public static List<Home> forgetHome(List<Home> homes, String id) {
        if (homes == null || homes.isEmpty()) return Collections.emptyList();
        List<Home> next = new ArrayList<>(homes.size());
        for (Home h : homes) {
            if (h != null && (id == null || !id.equals(h.id))) next.add(h);
        }
        return Collections.unmodifiableList(next);
    }

    public static boolean isHome(List<Home> homes, String id) {
        if (homes == null || homes.isEmpty() || id == null || id.isEmpty()) return false;
        for (Home h : homes) {
            if (h != null && id.equals(h.id)) return true;
        }
        return false;
    }

    /** A background Wi-Fi is not consent to disconnect on the current mobile network. */
    public static boolean canStopAtHome(Config config, String activeWifi, boolean automatic, boolean protectedSession) {
        return automatic && !protectedSession && config.wifiStrange && config.homeAction == HomeAction.TURN_OFF_AUTO
            && isHome(config.homes, activeWifi);
    }

    public static Decision decide(Config config, Input in) {
        if (in == null) return new Decision(Action.NONE, null, null, false);
        boolean hasId = in.netId != null && !in.netId.isEmpty();
        String manualOff = hasId ? (in.netId.equals(in.manualOffNetId) ? in.manualOffNetId : null) : in.manualOffNetId;
        String notified = hasId ? (in.netId.equals(in.notifiedNetId) ? in.notifiedNetId : null) : in.notifiedNetId;

        if (in.kind == NetKind.FOREIGN_VPN || in.poolActive) {
            return new Decision(Action.NONE, manualOff, notified, false);
        }
        if (config == null || !config.enabled()) {
            return new Decision(Action.NONE, null, null, false);
        }
        if (in.kind == NetKind.NONE || in.kind == NetKind.OTHER) {
            return new Decision(Action.NONE, manualOff, notified, false);
        }
        if (in.portal) {
            return new Decision(Action.NONE, manualOff, notified, false);
        }
        if (in.kind == NetKind.WIFI) {
            if (!hasId) {
                return new Decision(Action.NONE, manualOff, notified, false);
            }
            if (isHome(config.homes, in.netId)) {
                if (in.vpnRunning && canStopAtHome(config, in.netId, in.autoStarted, in.alwaysOn || in.lockdown)) {
                    return new Decision(Action.DISCONNECT_AUTO, manualOff, null, true);
                }
                return new Decision(Action.NONE, manualOff, null, false);
            }
            if (!config.wifiStrange) {
                return new Decision(Action.NONE, manualOff, notified, false);
            }
            if (in.vpnRunning || in.paused) {
                return new Decision(Action.NONE, manualOff, null, false);
            }
            if (in.netId.equals(manualOff) || in.netId.equals(notified)) {
                return new Decision(Action.NONE, manualOff, notified, false);
            }
            if (in.vpnPrepared && in.asked && in.startable) {
                return new Decision(Action.CONNECT, manualOff, notified, false);
            }
            return new Decision(Action.NOTIFY_CONNECT, manualOff, in.netId, false);
        }
        if (in.kind == NetKind.MOBILE) {
            if (!config.mobile) {
                return new Decision(Action.NONE, manualOff, notified, false);
            }
            if (in.vpnRunning || in.paused) {
                return new Decision(Action.NONE, manualOff, null, false);
            }
            if (hasId && (in.netId.equals(manualOff) || in.netId.equals(notified))) {
                return new Decision(Action.NONE, manualOff, notified, false);
            }
            if (in.vpnPrepared && in.asked && in.startable) {
                return new Decision(Action.CONNECT, manualOff, notified, false);
            }
            return new Decision(Action.NOTIFY_CONNECT, manualOff, in.netId, false);
        }
        return new Decision(Action.NONE, manualOff, notified, false);
    }

    public static boolean canMarkHome(NetKind kind, String netId, boolean portal, List<Home> homes) {
        return kind == NetKind.WIFI && validId(netId) && !portal && !isHome(homes, netId);
    }

    public static boolean canForgetCurrent(NetKind kind, String netId, List<Home> homes) {
        return kind == NetKind.WIFI && validId(netId) && isHome(homes, netId);
    }

    public static String currentLabel(NetKind kind, boolean home, boolean portal) {
        if (kind == NetKind.FOREIGN_VPN) return Lang.t("autonet_now_vpn");
        if (kind == NetKind.MOBILE) return Lang.t("autonet_now_mobile");
        if (kind == NetKind.OTHER) return Lang.t("autonet_now_other");
        if (kind == NetKind.WIFI) {
            if (portal) return Lang.t("autonet_now_portal");
            return Lang.t(home ? "autonet_now_home" : "autonet_now_strange");
        }
        return Lang.t("autonet_now_none");
    }

    public static String formatDate(long addedMs, TimeZone zone) {
        TimeZone tz = zone == null ? TimeZone.getDefault() : zone;
        Calendar cal = Calendar.getInstance(tz);
        cal.setTimeInMillis(addedMs);
        return Lang.number(String.format(Locale.ROOT, "%02d.%02d.%04d",
            cal.get(Calendar.DAY_OF_MONTH), cal.get(Calendar.MONTH) + 1, cal.get(Calendar.YEAR)));
    }

    public static String summary(Config config) {
        return Lang.t(config != null && config.enabled() ? "autonet_on" : "autonet_off");
    }

    public static String homeRowTitle(int indexOneBased) {
        return Lang.t("autonet_home_item", indexOneBased);
    }

    public static String homeRowHint(long addedMs, boolean isCurrent, TimeZone zone) {
        String date = formatDate(addedMs, zone);
        return Lang.t(isCurrent ? "autonet_home_added_now" : "autonet_home_added", date);
    }
}
