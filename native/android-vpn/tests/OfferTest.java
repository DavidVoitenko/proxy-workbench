// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.Arrays;

/** Every failure on the main page has one sentence and a button that helps, and no advice turns off a key that works. */
public final class OfferTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static SiteCheck site(String advice) {
        return new SiteCheck(Json.read("{\"host\":\"example.org\",\"port\":443,\"code\":\"sni_blocked\",\"confidence\":\"high\",\"also\":[],"
            + "\"udp\":\"open\",\"retry_after\":null,\"addresses\":[],\"via_tunnel\":false,\"evidence\":[],\"whitelist\":null,"
            + "\"redirect\":null,\"advice\":[" + advice + "],\"bypass\":\"opens\",\"form\":1}"));
    }

    /** Every way in which a search or a session can fail has a sentence, and "no network" never sounds like a block. */
    private static void sentences() throws Exception {
        String[][] cases = {{"no_network", "fail_network"}, {"no_internet", "fail_internet"}, {"allowed_only", "fail_limited"}, {"bypass_fails", "fail_blocked"},
            {"unclear", "fail_unclear"}, {"subscription_unreachable", "fail_unclear"}, {"consent_required", "fail_consent"}, {"vpn_is_on", "error_vpn_on"},
            {"not_saved", "error_storage"}, {"something_new", "fail_unclear"}};
        for (String[] row : cases) expect(Offer.sentence(row[0], true).equals(row[1]), row[0]);
        expect(Offer.sentence("no_key", true).equals("fail_keys") && Offer.sentence("no_key", false).equals("fail_unclear"), "Whose key is silent");
        for (Health.State state : Health.State.values()) expect(Offer.sentence(state.name().toLowerCase(java.util.Locale.ROOT), true) != null, state.name());
        // A key does not help without a network, and the settings of the network do not help against a block.
        expect(Offer.second("fail_network").equals("give_hotspot") && Offer.second("fail_internet").equals("give_hotspot")
            && Offer.second("fail_blocked").equals("home_key") && Offer.second("fail_keys").equals("home_key"), "The quiet button");
        for (String language : Texts.LANGUAGES) {
            java.util.Map<String, String> texts = Texts.load(language);
            for (String[] row : cases) {
                int wide = 0;
                for (char c : texts.get(row[1]).toCharArray()) wide += c > 0x2E80 ? 2 : 1;
                expect(wide <= 100, "Too long for the main page, " + language + ": " + texts.get(row[1]));
            }
        }
    }

    private static void flags() throws Exception {
        String[][] cases = {{"Amsterdam", "NL"}, {"NL-2", "NL"}, {"[DE] fast", "DE"}, {"DE1", "DE"}, {"Germany 3", "DE"}, {"US | 04", "US"}, {"New York 7", "US"},
            {"vip frankfurt-1", "DE"}, {"United Kingdom", "GB"}, {"\uD83C\uDDEB\uD83C\uDDEE Helsinki", "FI"}, {"Hong Kong", "HK"}};
        Texts.use("en");
        for (String[] row : cases) expect(flag(row[1]).equals(Flag.of(row[0])), row[0] + " " + Flag.of(row[0]));
        for (String name : new String[]{"Home", "NO LIMIT", "My key", "IT department", "", "vless a.example", "Панама-сити", "7", "XX-1", "Free server", "best in town"})
            expect(Flag.of(name) == null, name + " has no country");
        Texts.use("ru");
        expect(flag("NL").equals(Flag.of("Нидерланды 1")) && flag("DE").equals(Flag.of("Сервер Германия")), "The language of the app");
        expect(Flag.plain(flag("NL") + " Дом").equals("Дом") && Flag.plain(flag("NL")).equals(flag("NL")), "The flag is not shown twice");
        expect(Flag.named("Amsterdam").equals(flag("NL") + " Amsterdam") && Flag.named(flag("FI") + " x").equals(flag("FI") + " x") && Flag.named("Home").equals("Home"), "Once");
        expect(Lang.speed(95).equals("95\u00A0мс,\u00A0быстро") && Lang.speed(300).endsWith("нормально") && Lang.speed(1200).endsWith("медленно"), "Words of speed");
    }

    private static String flag(String code) {
        return new StringBuilder().appendCodePoint(0x1F1E6 + code.charAt(0) - 'A').appendCodePoint(0x1F1E6 + code.charAt(1) - 'A').toString();
    }

    private static void sites() {
        String bypass = "{\"action\":\"desync\"}", node = "{\"action\":\"use_node\"}";
        expect(Offer.site(site(bypass + "," + node), false, false).equals(Arrays.asList(SiteCheck.Step.TURN_ON_BYPASS, SiteCheck.Step.ADD_KEY)), "Without a key");
        for (String advice : new String[]{bypass, bypass + "," + node})
            expect(Offer.site(site(advice), true, true).equals(Arrays.asList(SiteCheck.Step.CONNECT)), "Gives up a key that works");
        expect(Offer.site(site(node), true, false).equals(Arrays.asList(SiteCheck.Step.TURN_ON_BYPASS, SiteCheck.Step.CONNECT)), "Not connected");
    }

    public static void main(String[] args) throws Exception {
        sentences();
        flags();
        sites();
        System.out.println("Offers OK");
    }
}
