// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Locale;
import org.proxyworkbench.vpn.session.Health;

/** What the home screen widget shows and what a tap on its round button does. No Android imports. */
public final class WidgetFace {
    public enum Kind { OFF, SEARCHING, CONNECTED, PAUSED, FAILED }

    public enum Tap { START, STOP, RESUME, OPEN }

    public final Kind kind;
    public final boolean on;
    public final boolean lit;
    public final String label;
    public final String countryCode;
    public final String actionKey;

    private WidgetFace(Kind kind, boolean on, boolean lit, String label, String countryCode, String actionKey) {
        this.kind = kind;
        this.on = on;
        this.lit = lit;
        this.label = label;
        this.countryCode = countryCode;
        this.actionKey = actionKey;
    }

    private static String normalizeCode(String code) {
        if (code == null) return null;
        String clean = code.trim().toUpperCase(Locale.ROOT);
        if (clean.length() != 2) return null;
        char a = clean.charAt(0), b = clean.charAt(1);
        return a >= 'A' && a <= 'Z' && b >= 'A' && b <= 'Z' ? clean : null;
    }

    /** Computes the widget display from session health, optional country, and optional pause clock text. */
    public static WidgetFace of(Health.State state, boolean on, boolean failed,
            String countryName, String countryCode, String pausedUntil) {
        String code = normalizeCode(countryCode);
        if (!on) {
            if (pausedUntil != null && !pausedUntil.isEmpty())
                return new WidgetFace(Kind.PAUSED, false, false,
                    Lang.t("quick_paused_until", pausedUntil), code, "quick_resume_now");
            if (failed)
                return new WidgetFace(Kind.FAILED, false, false, Lang.t("tile_failed"), code, "connect");
            return new WidgetFace(Kind.OFF, false, false, Lang.t("quick_widget_off"), code, "connect");
        }
        Health.State safe = state == null ? Health.State.STARTING : state;
        switch (safe) {
            case CONNECTED: {
                String label = countryName == null || countryName.isEmpty()
                    ? Lang.t("health_connected")
                    : Lang.t("health_connected") + " \u00B7 " + countryName;
                return new WidgetFace(Kind.CONNECTED, true, true, label, code, "disconnect");
            }
            case BYPASS:
                return new WidgetFace(Kind.CONNECTED, true, true, Lang.t("without_server"), null, "disconnect");
            case OFF: case STARTING: case SEARCHING:
                return new WidgetFace(Kind.SEARCHING, true, false, Lang.t("face_home_connecting"), code, "disconnect");
            case NO_NETWORK:
                return new WidgetFace(Kind.FAILED, true, false, Lang.t("health_no_network"), code, "disconnect");
            default:
                return new WidgetFace(Kind.FAILED, true, false, Lang.t("tile_failed"), code, "disconnect");
        }
    }

    /** Same guard rules as QuickTile: never start or resume without consent, permission, and a startable choice. */
    public Tap tap(boolean asked, boolean permitted, boolean saved) {
        if (on) return Tap.STOP;
        if (kind == Kind.PAUSED) return asked && permitted && saved ? Tap.RESUME : Tap.OPEN;
        return asked && permitted && saved ? Tap.START : Tap.OPEN;
    }

    /** A second tap on the pinned start button must never stop an existing tunnel. */
    public Tap shortcut(boolean asked, boolean permitted, boolean saved) {
        return on ? Tap.OPEN : tap(asked, permitted, saved);
    }
}
