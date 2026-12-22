// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.Arrays;
import java.util.EnumSet;
import java.util.HashSet;
import java.util.List;

/** No state of the main page is a dead end, and no advice turns off a key that works. */
public final class OfferTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static OpenNodes keys(int count, boolean subscribed) {
        StringBuilder links = new StringBuilder();
        for (int i = 1; i <= count; i++) links.append("trojan://word@key").append(i).append(".example:443#Key").append(i).append('\n');
        OpenNodes.Import list = OpenNodes.parse(links.toString());
        return subscribed ? OpenNodes.EMPTY.subscribe(list, "https://keys.example/list") : OpenNodes.EMPTY.add(list);
    }

    private static Health health(OpenNodes state, String report) {
        return Health.of(state, Recovery.Phase.WORKS, new OpenNodes.Report(report), Health.OFF, 1);
    }

    private static Health silent(OpenNodes state, String why) { return health(state, "{\"now\":-1,\"rows\":[],\"why\":\"" + why + "\"}"); }

    private static SiteCheck site(String advice) {
        return new SiteCheck(Json.read("{\"host\":\"example.org\",\"port\":443,\"code\":\"sni_blocked\",\"confidence\":\"high\",\"also\":[],"
            + "\"udp\":\"open\",\"retry_after\":null,\"addresses\":[],\"via_tunnel\":false,\"evidence\":[],\"whitelist\":null,"
            + "\"redirect\":null,\"advice\":[" + advice + "],\"bypass\":\"opens\",\"form\":1}"));
    }

    private static void states() {
        OpenNodes one = keys(1, false), three = keys(3, false), list = keys(3, true);
        for (OpenNodes state : new OpenNodes[]{OpenNodes.EMPTY, one, three, list, three.choose(OpenNodes.Mode.ALONE, null),
                one.choose(OpenNodes.Mode.PICKED, one.nodes.get(0).key), list.choose(OpenNodes.Mode.PICKED, list.nodes.get(1).key)}) {
            boolean alone = state.mode == OpenNodes.Mode.ALONE;
            for (String why : new String[]{"offline", "allowed_only", "keys", "blocked"}) {
                Health health = silent(state, why);
                List<Offer> offers = Offer.running(state, health);
                String where = health.state + " " + state.mode + " " + state.nodes.size();
                expect(!offers.isEmpty() && offers.size() <= 2 && new HashSet<>(offers).size() == offers.size(), "A dead end in " + where);
                expect(!state.nodes.isEmpty() || !offers.contains(Offer.USE_KEYS) && !offers.contains(Offer.AUTOMATIC), "No keys in " + where);
                expect(!offers.contains(Offer.AUTOMATIC) || state.nodes.size() > 1, "Nothing to choose from in " + where);
                expect(!offers.contains(Offer.REFRESH) || state.subscription != null, "No subscription in " + where);
                expect(!offers.contains(Offer.USE_KEYS) || alone, "The keys are in use in " + where);
            }
            for (Recovery.Phase phase : EnumSet.of(Recovery.Phase.CHECKING, Recovery.Phase.SETTLING))
                expect(Offer.running(state, Health.of(state, phase, null, Health.OFF, 1)).isEmpty(), "The app is at work");
        }
        Health off = Health.of(one, Recovery.Phase.WAITING, null, silent(one, "keys"), 10_000);
        expect(off.state == Health.State.NO_NETWORK && Offer.running(one, off).equals(Arrays.asList(Offer.NETWORK)), "No network");
        // The person chose one key, and it is silent: the other ones are one tap away.
        OpenNodes picked = three.choose(OpenNodes.Mode.PICKED, three.nodes.get(1).key);
        expect(Offer.running(picked, silent(picked, "keys")).equals(Arrays.asList(Offer.AUTOMATIC, Offer.ADD_KEY)), "One silent key");
        expect(Offer.running(OpenNodes.EMPTY, silent(OpenNodes.EMPTY, "blocked")).equals(Arrays.asList(Offer.ADD_KEY, Offer.NO_KEY)), "Without a key");
        expect(Offer.running(one, health(one, "{\"now\":0,\"rows\":[[0,90]],\"real\":95}")).isEmpty(), "It works");
        expect(Offer.running(one, health(one, "{\"now\":0,\"rows\":[[0,90]],\"real\":95,\"cut\":true}")).equals(Arrays.asList(Offer.OTHER_ADDRESS)), "Cut");
    }

    private static void sites() {
        String bypass = "{\"action\":\"desync\"}", node = "{\"action\":\"use_node\"}";
        expect(Offer.site(site(bypass + "," + node), false, false).equals(Arrays.asList(SiteCheck.Step.TURN_ON_BYPASS, SiteCheck.Step.ADD_KEY)), "Without a key");
        for (String advice : new String[]{bypass, bypass + "," + node})
            expect(Offer.site(site(advice), true, true).equals(Arrays.asList(SiteCheck.Step.CONNECT)), "Gives up a key that works");
        expect(Offer.site(site(node), true, false).equals(Arrays.asList(SiteCheck.Step.TURN_ON_BYPASS, SiteCheck.Step.CONNECT)), "Not connected");
    }

    public static void main(String[] args) {
        states();
        sites();
        System.out.println("Offers OK");
    }
}
