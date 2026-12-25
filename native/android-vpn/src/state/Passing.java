// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;

/**
 * What a VPN breaks although nobody wanted that, and when it goes past the VPN. Rules only, no Android here.
 *
 * Without an answer of the person:
 * - "Only blocked ones": it goes past by itself. Most of the traffic shows the address of the phone in this mode anyway, so
 *   nothing is given away that the choice had kept.
 * - "All sites", the usual choice: it stays inside, and the main page offers it once. The app has said there that sites see the
 *   server and not the person, so only the person may make an exception.
 * - Sealed, Double and "Always hide my address": it stays inside, and only the page of the apps explains it. Whoever chose one of
 *   them has given up something for it, and a question on the main page would ask to give the protection up again.
 * - "Block connections without VPN": no app goes past, whatever the answer was. Android closes everything outside the VPN then,
 *   so outside there would be no way at all.
 * A yes that was given in a weaker mode waits while a stronger one is on, as the list of sites without the VPN does. An
 * exception from a strong choice belongs to that choice alone: when it ends or another one is added, it is such a yes again.
 */
public final class Passing {
    public enum Who {
        CAR,    // Android Auto refuses to start when its connection is a VPN
        PHONE,  // messages (RCS), calls over Wi-Fi and voicemail of the operator, which know the person by the usual address
        SITES;  // banks, payments and accounts of sellers, while a server of a stranger carries the connection

        public String id() { return name().toLowerCase(java.util.Locale.ROOT); }
    }

    /** ALWAYS is a yes that was given while a stronger mode was on, and it holds only there, see counts(). */
    public enum Answer {
        NONE, YES, NO, ALWAYS;

        public static Answer of(String saved) {
            for (Answer answer : values()) if (answer.name().equals(saved)) return answer;
            return NONE;
        }
    }

    public enum Place {
        PAST,     // goes past the VPN
        OFFERED,  // inside, and the main page may ask about it
        INSIDE,   // inside, because the person has said so
        KEPT,     // inside, because the mode promises more
        WAITS;    // the same, although the person has said yes in a weaker mode
    }

    /** The mode of the connection, as far as it matters here. */
    public static final class Mode {
        final boolean everything, hide, lockdown;
        final String level;

        /** `level`: of Shield, "ONE" for the usual one. `lockdown`: Android itself blocks connections without a VPN. */
        public Mode(boolean everything, boolean hide, String level, boolean lockdown) {
            this.everything = everything;
            this.hide = hide;
            this.level = level;
            this.lockdown = lockdown;
        }

        /** The person has chosen that nothing leaves in the usual way. */
        public boolean strict() { return !promise().isEmpty(); }

        /** The strong choices that are on, as they are saved beside an exception from them. */
        public String promise() {
            List<String> parts = new ArrayList<>();
            if (hide) parts.add("HIDE");
            if (!"ONE".equals(level)) parts.add(level);
            return String.join(" ", parts);
        }
    }

    private Passing() { }

    public static Place place(Who who, Answer answer, Mode mode) {
        // The core sends sites out itself, and Android never blocks the VPN app. With `hide` the core refuses that, see hide.go.
        boolean shut = who == Who.SITES ? mode.hide : mode.lockdown;
        if (answer == Answer.NO) return Place.INSIDE;
        if (shut) return answer == Answer.NONE ? Place.KEPT : Place.WAITS;
        if (answer == Answer.ALWAYS) return Place.PAST;
        if (mode.strict()) return answer == Answer.YES ? Place.WAITS : Place.KEPT;
        if (answer == Answer.YES || !mode.everything) return Place.PAST;
        return Place.OFFERED;
    }

    /**
     * What a saved answer is worth now. `promise`: the strong choices from which ALWAYS was an exception. A choice that was not
     * among them has never been asked about, and without any strong choice the exception has done its work.
     */
    public static Answer counts(Answer saved, String promise, Mode mode) {
        if (saved != Answer.ALWAYS) return saved;
        List<String> known = Arrays.asList(promise.split(" "));
        return mode.strict() && known.containsAll(Arrays.asList(mode.promise().split(" "))) ? Answer.ALWAYS : Answer.YES;
    }

    /** The name of the line on every page. */
    public static String title(Who who) { return Lang.t(who == Who.CAR ? "past_car" : who == Who.PHONE ? "past_phone" : "past_sites"); }

    /** What a yes means now. In a stronger mode the page asks before, and only such a yes counts there. */
    public static Answer yes(Mode mode) { return mode.strict() ? Answer.ALWAYS : Answer.YES; }

    // ---- The apps ----

    /** What only Android knows. */
    public interface Phone {
        /** Installed, switched on, and alone under its number or a part of the telephony of Android. */
        boolean has(String name);
        /** Came with the phone. */
        boolean builtIn(String name);
        /** Opens web addresses of any site. */
        boolean browser(String name);
        /** The default apps for SMS and for calls, or null. */
        String messages();
        String calls();
    }

    private static final List<String> CAR = Collections.singletonList("com.google.android.projection.gearhead");

    /**
     * Messages, calls over Wi-Fi and voicemail, by the names that phones really have. The telephony of Android stands under
     * one number (android.uid.phone), so one of its parts takes the others along.
     */
    private static final List<String> CALLS = Collections.unmodifiableList(Arrays.asList(
        // Android and Google: telephony, RCS and the services of operators, the connection for calls over Wi-Fi and its activation.
        "com.android.phone", "com.google.android.apps.messaging", "com.google.android.ims", "com.google.android.iwlan",
        "com.google.android.wfcactivation", "com.android.imsserviceentitlement", "com.google.android.dialer", "com.android.dialer",
        "com.shannon.imsservice", "com.shannon.rcsservice",
        // Makers of processors and of phones.
        "org.codeaurora.ims", "vendor.qti.iwlan", "com.mediatek.ims", "com.spreadtrum.ims",
        "com.samsung.android.messaging", "com.samsung.android.dialer", "com.sec.imsservice", "com.sec.epdg", "com.sec.unifiedwfc",
        "com.huawei.ims", "com.lge.ims", "com.motorola.rcsConfigService",
        // Voicemail of operators. It answers only to the network of the operator.
        "com.samsung.attvvm", "com.att.mobile.android.vvm", "com.tmobile.vvm.application", "com.metropcs.service.vvm",
        "com.mizmowireless.vvm", "com.vna.service.vvm", "com.dish.vvm", "com.comcast.modesto.vvm.client"));

    /** They can be the default app for SMS or calls too. What they send themselves has nothing to do with the operator. */
    private static final List<String> MESSENGERS = Collections.unmodifiableList(Arrays.asList("com.facebook.orca", "com.facebook.mlite",
        "org.thoughtcrime.securesms", "com.whatsapp", "com.whatsapp.w4b", "org.telegram.messenger", "com.viber.voip", "com.truecaller",
        "jp.naver.line.android", "com.tencent.mm", "com.imo.android.imoim", "com.skype.raider", "com.discord"));

    /** The packages of this phone that belong to `who`. Empty when the phone has none, or for SITES, which are no apps. */
    public static Set<String> apps(Who who, Phone phone) {
        Set<String> found = new LinkedHashSet<>();
        if (who == Who.SITES) return found;
        for (String name : who == Who.CAR ? CAR : CALLS) if (phone.has(name)) found.add(name);
        // An SMS goes through the telephony, so an app that the person has installed for it needs no way of its own.
        if (who == Who.PHONE) for (String name : new String[]{phone.messages(), phone.calls()})
            if (name != null && !MESSENGERS.contains(name) && phone.has(name) && phone.builtIn(name) && !phone.browser(name)) found.add(name);
        return found;
    }

    // ---- The sites ----

    /** Written into the APK by release/direct_sites.py from the list of the computer. */
    public static final String FILE = "direct_sites.json";

    public static List<String> sites(String document) {
        List<String> sites = new ArrayList<>(Json.strings(Json.read(document), "sites"));
        for (String site : sites) if (!site.matches("[a-z0-9-]+(?:\\.[a-z0-9-]+)+")) throw new IllegalArgumentException();
        if (sites.isEmpty()) throw new IllegalArgumentException();
        return Collections.unmodifiableList(sites);
    }

    /** Whether the host is one of these sites or a part of one. */
    public static boolean covers(List<String> sites, String host) {
        for (String site : sites) if (host.equals(site) || host.endsWith("." + site)) return true;
        return false;
    }
}
