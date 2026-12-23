// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.session.Health;

/** Pure decisions for the discreet home screen icon, app lock, and neutral texts. No Android imports. */
public final class Discreet {
    private Discreet() { }

    public enum Appearance {
        DEFAULT("default", ".DiscreetDefault", "discreet_app_default", "ic_layers", null),
        CALC("calc", ".DiscreetCalc", "discreet_app_calc", "discreet_fg_calc", "discreet_bg_calc"),
        NOTES("notes", ".DiscreetNotes", "discreet_app_notes", "discreet_fg_notes", "discreet_bg_notes"),
        WEATHER("weather", ".DiscreetWeather", "discreet_app_weather", "discreet_fg_weather", "discreet_bg_weather"),
        CLOCK("clock", ".DiscreetClock", "discreet_app_clock", "discreet_fg_clock", "discreet_bg_clock");

        public final String id;
        public final String alias;
        public final String labelKey;
        public final String foregroundDrawable;
        public final String backgroundDrawable;

        Appearance(String id, String alias, String labelKey, String foregroundDrawable, String backgroundDrawable) {
            this.id = id;
            this.alias = alias;
            this.labelKey = labelKey;
            this.foregroundDrawable = foregroundDrawable;
            this.backgroundDrawable = backgroundDrawable;
        }

        /** Its sign among the pictures of the home screen. */
        public String iconName() { return disguised() ? "discreet_" + id : "workbench"; }

        public boolean disguised() {
            return this != DEFAULT;
        }

        public String componentClass(String basePackage) {
            return basePackage + alias;
        }

        public String monoDrawable() {
            return disguised() ? "discreet_mono_" + id : "ic_sign";
        }

        public static Appearance fromId(String id) {
            if (id != null) {
                for (Appearance item : values()) {
                    if (item.id.equals(id)) return item;
                }
            }
            return DEFAULT;
        }
    }

    public enum ComponentState {
        DEFAULT,
        ENABLED,
        DISABLED
    }

    public static boolean isEffectivelyEnabled(Appearance appearance, ComponentState state) {
        ComponentState safe = state == null ? ComponentState.DEFAULT : state;
        if (safe == ComponentState.ENABLED) return true;
        if (safe == ComponentState.DISABLED) return false;
        return appearance == Appearance.DEFAULT;
    }

    public static final class AliasOp {
        public final Appearance appearance;
        public final ComponentState state;

        public AliasOp(Appearance appearance, ComponentState state) {
            this.appearance = appearance;
            this.state = state;
        }

        @Override public boolean equals(Object other) {
            if (this == other) return true;
            if (!(other instanceof AliasOp)) return false;
            AliasOp that = (AliasOp) other;
            return appearance == that.appearance && state == that.state;
        }

        @Override public int hashCode() {
            return 31 * appearance.hashCode() + state.hashCode();
        }

        @Override public String toString() {
            return appearance.id + "=" + state.name();
        }
    }

    /**
     * Enables the desired alias first, then disables the other four, so at least one
     * launcher icon stays active at every instant even if the process dies mid-switch.
     */
    public static List<AliasOp> switchPlan(Appearance desired) {
        Appearance target = desired == null ? Appearance.DEFAULT : desired;
        List<AliasOp> ops = new ArrayList<>(Appearance.values().length);
        ops.add(new AliasOp(target, ComponentState.ENABLED));
        for (Appearance item : Appearance.values()) {
            if (item != target) ops.add(new AliasOp(item, ComponentState.DISABLED));
        }
        return ops;
    }

    /**
     * Repairs launcher aliases after an app update or a crash mid-switch.
     * Returns an empty list when only the desired alias is effectively enabled.
     */
    public static List<AliasOp> reconcilePlan(Appearance desired, Map<Appearance, ComponentState> current) {
        Appearance target = desired == null ? Appearance.DEFAULT : desired;
        boolean targetEnabled = false;
        List<Appearance> extraEnabled = new ArrayList<>();
        for (Appearance item : Appearance.values()) {
            ComponentState state = current == null ? ComponentState.DEFAULT : current.get(item);
            boolean enabled = isEffectivelyEnabled(item, state);
            if (item == target) targetEnabled = enabled;
            else if (enabled) extraEnabled.add(item);
        }
        if (targetEnabled && extraEnabled.isEmpty()) return Collections.emptyList();
        List<AliasOp> ops = new ArrayList<>(1 + extraEnabled.size());
        if (!targetEnabled) ops.add(new AliasOp(target, ComponentState.ENABLED));
        for (Appearance item : extraEnabled) ops.add(new AliasOp(item, ComponentState.DISABLED));
        return ops;
    }

    /** Restores manifest defaults: default alias enabled first, then disguises disabled. */
    public static List<AliasOp> resetPlan() {
        List<AliasOp> ops = new ArrayList<>(Appearance.values().length);
        ops.add(new AliasOp(Appearance.DEFAULT, ComponentState.DEFAULT));
        for (Appearance item : Appearance.values()) {
            if (item != Appearance.DEFAULT) ops.add(new AliasOp(item, ComponentState.DEFAULT));
        }
        return ops;
    }

    public enum LockDelay {
        IMMEDIATE("now", 0L, "discreet_delay_now"),
        ONE_MIN("1m", 60_000L, "discreet_delay_1m"),
        FIVE_MIN("5m", 5 * 60_000L, "discreet_delay_5m");

        public final String id;
        public final long ms;
        public final String labelKey;

        LockDelay(String id, long ms, String labelKey) {
            this.id = id;
            this.ms = ms;
            this.labelKey = labelKey;
        }

        public static LockDelay fromId(String id) {
            if (id != null) {
                for (LockDelay item : values()) {
                    if (item.id.equals(id)) return item;
                }
            }
            return IMMEDIATE;
        }
    }

    public static boolean canEnableLock(boolean deviceSecure) {
        return deviceSecure;
    }

    public static boolean shouldLock(boolean lockEnabled, boolean deviceSecure, boolean unlocked,
            long backgroundedElapsedMs, long nowElapsedMs, LockDelay delay) {
        if (!lockEnabled || !deviceSecure) return false;
        if (!unlocked) return true;
        if (backgroundedElapsedMs < 0L) return false;
        long elapsed = nowElapsedMs - backgroundedElapsedMs;
        if (elapsed < 0L) return true;
        return elapsed >= (delay == null ? 0L : delay.ms);
    }

    public enum AuthMethod {
        NONE,
        BIOMETRIC_API30,
        BIOMETRIC_API29,
        KEYGUARD
    }

    public static AuthMethod chooseAuth(int sdkInt, boolean deviceSecure, boolean api29BiometricReady) {
        if (!deviceSecure) return AuthMethod.NONE;
        if (sdkInt >= 30) return AuthMethod.BIOMETRIC_API30;
        if (api29BiometricReady) return AuthMethod.BIOMETRIC_API29;
        return AuthMethod.KEYGUARD;
    }

    public static String neutralNotificationKey(boolean active, Health.State state) {
        if (!active) return "discreet_note_off";
        if (state == null) return "discreet_note_wait";
        switch (state) {
            case CONNECTED:
            case BYPASS:
                return "discreet_note_on";
            case OFF:
            case STARTING:
            case SEARCHING:
                return "discreet_note_wait";
            default:
                return "discreet_note_check";
        }
    }

    public static String neutralTileKey(boolean on, boolean lit, boolean failed) {
        if (!on) return failed ? "discreet_note_check" : "discreet_state_off";
        return lit ? "discreet_state_on" : "discreet_note_wait";
    }

    public static String neutralWidgetKey(WidgetFace.Kind kind) {
        if (kind == null) return "discreet_state_off";
        switch (kind) {
            case CONNECTED: return "discreet_state_on";
            case SEARCHING: return "discreet_note_wait";
            case PAUSED: return "discreet_state_paused";
            case FAILED: return "discreet_note_check";
            default: return "discreet_state_off";
        }
    }

    public static String neutralWidgetActionKey(boolean on) {
        return on ? "discreet_act_stop" : "discreet_act_start";
    }

    public static String moreSummary(Appearance appearance, boolean lockEnabled) {
        boolean disguised = appearance != null && appearance.disguised();
        if (!disguised && !lockEnabled) return "";
        if (disguised && lockEnabled) return Lang.t(appearance.labelKey) + " \u00B7 " + Lang.t("discreet_lock_short");
        return disguised ? Lang.t(appearance.labelKey) : Lang.t("discreet_lock_short");
    }
}
