// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.EnumMap;
import java.util.List;
import java.util.Map;
import org.proxyworkbench.vpn.session.Health;

public final class DiscreetTest {
    private static void expect(boolean ok, String message) {
        if (!ok) throw new AssertionError(message);
    }

    private static Map<Discreet.Appearance, Discreet.ComponentState> apply(
            Map<Discreet.Appearance, Discreet.ComponentState> initial, List<Discreet.AliasOp> ops) {
        Map<Discreet.Appearance, Discreet.ComponentState> state = new EnumMap<>(Discreet.Appearance.class);
        state.putAll(initial);
        for (Discreet.AliasOp op : ops) state.put(op.appearance, op.state);
        return state;
    }

    private static int countEnabled(Map<Discreet.Appearance, Discreet.ComponentState> state) {
        int count = 0;
        for (Discreet.Appearance a : Discreet.Appearance.values()) {
            if (Discreet.isEffectivelyEnabled(a, state.get(a))) count++;
        }
        return count;
    }

    private static Map<Discreet.Appearance, Discreet.ComponentState> defaults() {
        Map<Discreet.Appearance, Discreet.ComponentState> state = new EnumMap<>(Discreet.Appearance.class);
        for (Discreet.Appearance a : Discreet.Appearance.values()) state.put(a, Discreet.ComponentState.DEFAULT);
        return state;
    }

    public static void main(String[] args) throws Exception {
        Map<String, String> en = Texts.load("en");
        Map<String, String> ru = Texts.load("ru");
        Lang.use(en::get);

        // Appearances and lookup.
        expect(Discreet.Appearance.values().length == 5, "Expected 5 appearances");
        expect(!Discreet.Appearance.DEFAULT.disguised(), "Default must not be disguised");
        expect(Discreet.Appearance.CALC.disguised(), "Calc must be disguised");
        expect(Discreet.Appearance.fromId(null) == Discreet.Appearance.DEFAULT, "null -> DEFAULT");
        expect(Discreet.Appearance.fromId("unknown") == Discreet.Appearance.DEFAULT, "unknown -> DEFAULT");
        expect(Discreet.Appearance.fromId("weather") == Discreet.Appearance.WEATHER, "weather lookup");
        expect(Discreet.Appearance.CLOCK.componentClass("org.proxyworkbench.vpn")
            .equals("org.proxyworkbench.vpn.DiscreetClock"), "componentClass");
        expect(Discreet.Appearance.NOTES.monoDrawable().equals("discreet_mono_notes"), "monoDrawable disguise");
        expect(Discreet.Appearance.DEFAULT.monoDrawable().equals("ic_sign"), "monoDrawable default");

        // switchPlan: enables desired first, disables others, never leaves 0 active mid-transition.
        for (Discreet.Appearance target : Discreet.Appearance.values()) {
            List<Discreet.AliasOp> ops = Discreet.switchPlan(target);
            expect(ops.size() == 5, "switchPlan size");
            expect(ops.get(0).appearance == target && ops.get(0).state == Discreet.ComponentState.ENABLED,
                "switchPlan must enable target first");
            Map<Discreet.Appearance, Discreet.ComponentState> cur = defaults();
            for (Discreet.AliasOp op : ops) {
                cur.put(op.appearance, op.state);
                expect(countEnabled(cur) >= 1, "Zero active mid-switch for " + target);
            }
            expect(countEnabled(cur) == 1, "Exactly one active after switch for " + target);
            expect(Discreet.isEffectivelyEnabled(target, cur.get(target)), "Target active after switch");
            expect(Discreet.reconcilePlan(target, cur).isEmpty(), "Clean state must be a no-op");
        }

        // reconcilePlan: recovers after update reset or crash mid-switch (0 active, 2 active, wrong active).
        Map<Discreet.Appearance, Discreet.ComponentState> allDisabled = defaults();
        for (Discreet.Appearance a : Discreet.Appearance.values()) allDisabled.put(a, Discreet.ComponentState.DISABLED);
        List<Discreet.AliasOp> fixZero = Discreet.reconcilePlan(Discreet.Appearance.NOTES, allDisabled);
        expect(fixZero.size() == 1 && fixZero.get(0).appearance == Discreet.Appearance.NOTES
            && fixZero.get(0).state == Discreet.ComponentState.ENABLED, "Fix 0 active");

        Map<Discreet.Appearance, Discreet.ComponentState> twoActive = defaults();
        twoActive.put(Discreet.Appearance.CALC, Discreet.ComponentState.ENABLED);
        List<Discreet.AliasOp> fixTwo = Discreet.reconcilePlan(Discreet.Appearance.CALC, twoActive);
        expect(fixTwo.size() == 1 && fixTwo.get(0).appearance == Discreet.Appearance.DEFAULT
            && fixTwo.get(0).state == Discreet.ComponentState.DISABLED, "Fix 2 active (disable extra)");

        Map<Discreet.Appearance, Discreet.ComponentState> afterUpdate = defaults();
        List<Discreet.AliasOp> fixUpdate = Discreet.reconcilePlan(Discreet.Appearance.WEATHER, afterUpdate);
        expect(fixUpdate.get(0).appearance == Discreet.Appearance.WEATHER
            && fixUpdate.get(0).state == Discreet.ComponentState.ENABLED, "Enable desired first after update");
        Map<Discreet.Appearance, Discreet.ComponentState> fixedUpdate = apply(afterUpdate, fixUpdate);
        expect(countEnabled(fixedUpdate) == 1
            && Discreet.isEffectivelyEnabled(Discreet.Appearance.WEATHER, fixedUpdate.get(Discreet.Appearance.WEATHER)),
            "Recovered after update");

        // resetPlan: restores default first, then sets others to default.
        List<Discreet.AliasOp> reset = Discreet.resetPlan();
        expect(reset.size() == 5, "resetPlan size");
        expect(reset.get(0).appearance == Discreet.Appearance.DEFAULT
            && reset.get(0).state == Discreet.ComponentState.DEFAULT, "resetPlan default first");
        Map<Discreet.Appearance, Discreet.ComponentState> afterReset = apply(twoActive, reset);
        expect(countEnabled(afterReset) == 1
            && Discreet.isEffectivelyEnabled(Discreet.Appearance.DEFAULT, afterReset.get(Discreet.Appearance.DEFAULT)),
            "resetPlan leaves only DEFAULT enabled");

        // Lock rules and delays.
        expect(!Discreet.canEnableLock(false), "Cannot enable lock without screen lock");
        expect(Discreet.canEnableLock(true), "Can enable lock with screen lock");
        expect(Discreet.LockDelay.fromId("1m") == Discreet.LockDelay.ONE_MIN, "1m");
        expect(Discreet.LockDelay.fromId("5m") == Discreet.LockDelay.FIVE_MIN, "5m");
        expect(Discreet.LockDelay.fromId("bogus") == Discreet.LockDelay.IMMEDIATE, "bogus -> IMMEDIATE");

        expect(!Discreet.shouldLock(false, true, false, 0, 999_999, Discreet.LockDelay.IMMEDIATE), "Lock off");
        expect(!Discreet.shouldLock(true, false, false, 0, 999_999, Discreet.LockDelay.IMMEDIATE), "No device lock");
        expect(Discreet.shouldLock(true, true, false, -1, 100, Discreet.LockDelay.FIVE_MIN), "Still locked");
        expect(!Discreet.shouldLock(true, true, true, -1, 100, Discreet.LockDelay.IMMEDIATE), "Never backgrounded");
        expect(Discreet.shouldLock(true, true, true, 100, 100, Discreet.LockDelay.IMMEDIATE), "Immediate locks at 0ms");
        expect(!Discreet.shouldLock(true, true, true, 100, 59_999, Discreet.LockDelay.ONE_MIN), "Under 1m stays open");
        expect(Discreet.shouldLock(true, true, true, 100, 60_100, Discreet.LockDelay.ONE_MIN), "At 1m locks");
        expect(!Discreet.shouldLock(true, true, true, 100, 299_999, Discreet.LockDelay.FIVE_MIN), "Under 5m stays open");
        expect(Discreet.shouldLock(true, true, true, 100, 300_100, Discreet.LockDelay.FIVE_MIN), "At 5m locks");
        expect(Discreet.shouldLock(true, true, true, 500, 100, Discreet.LockDelay.FIVE_MIN), "Clock jump backwards locks");

        // Auth method choice.
        expect(Discreet.chooseAuth(35, false, true) == Discreet.AuthMethod.NONE, "No device lock -> NONE");
        expect(Discreet.chooseAuth(30, true, false) == Discreet.AuthMethod.BIOMETRIC_API30, "API 30+ -> BIOMETRIC_API30");
        expect(Discreet.chooseAuth(35, true, true) == Discreet.AuthMethod.BIOMETRIC_API30, "API 35 -> BIOMETRIC_API30");
        expect(Discreet.chooseAuth(29, true, true) == Discreet.AuthMethod.BIOMETRIC_API29, "API 29 ready -> BIOMETRIC_API29");
        expect(Discreet.chooseAuth(29, true, false) == Discreet.AuthMethod.KEYGUARD, "API 29 no bio -> KEYGUARD");

        // Neutral texts never expose VPN, Workbench, or server words.
        String[] neutralKeys = {
            Discreet.neutralNotificationKey(false, Health.State.OFF),
            Discreet.neutralNotificationKey(true, Health.State.CONNECTED),
            Discreet.neutralNotificationKey(true, Health.State.BYPASS),
            Discreet.neutralNotificationKey(true, Health.State.SEARCHING),
            Discreet.neutralNotificationKey(true, Health.State.NO_NETWORK),
            Discreet.neutralTileKey(false, false, false),
            Discreet.neutralTileKey(false, false, true),
            Discreet.neutralTileKey(true, false, false),
            Discreet.neutralTileKey(true, true, false),
            Discreet.neutralWidgetKey(WidgetFace.Kind.OFF),
            Discreet.neutralWidgetKey(WidgetFace.Kind.CONNECTED),
            Discreet.neutralWidgetKey(WidgetFace.Kind.SEARCHING),
            Discreet.neutralWidgetKey(WidgetFace.Kind.PAUSED),
            Discreet.neutralWidgetKey(WidgetFace.Kind.FAILED),
            Discreet.neutralWidgetActionKey(true),
            Discreet.neutralWidgetActionKey(false),
            "discreet_channel",
            "discreet_locked_title",
            "discreet_locked_hint",
            "discreet_unlock",
            "discreet_update_title",
            "discreet_update_note"
        };
        for (String key : neutralKeys) {
            for (Map<String, String> table : new Map[]{en, ru}) {
                String value = table.get(key);
                expect(value != null && !value.isEmpty(), "Missing neutral text " + key);
                String low = value.toLowerCase(java.util.Locale.ROOT);
                expect(!low.contains("vpn"), "Neutral text contains vpn: " + key + "=" + value);
                expect(!low.contains("workbench"), "Neutral text contains workbench: " + key + "=" + value);
                expect(!low.contains("server") && !low.contains("\u0441\u0435\u0440\u0432\u0435\u0440"),
                    "Neutral text contains server: " + key + "=" + value);
            }
        }

        // moreSummary.
        expect(Discreet.moreSummary(Discreet.Appearance.DEFAULT, false).isEmpty(), "Default unlocked summary empty");
        expect(Discreet.moreSummary(Discreet.Appearance.CALC, false).equals("Calculator"), "Calc summary");
        expect(Discreet.moreSummary(Discreet.Appearance.DEFAULT, true).equals("Locked"), "Lock summary");
        expect(Discreet.moreSummary(Discreet.Appearance.NOTES, true).equals("Notes \u00B7 Locked"), "Both summary");

        System.out.println("Discreet OK");
    }
}
