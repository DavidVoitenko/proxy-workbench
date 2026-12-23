// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.Arrays;
import org.proxyworkbench.vpn.check.SiteCheck;
import org.proxyworkbench.vpn.servers.Flag;

/** No advice about a site turns off a server that works, and a name tells its country. */
public final class OfferTest {
    private static void expect(boolean ok, String message) { if (!ok) throw new AssertionError(message); }

    private static SiteCheck site(String advice) {
        return new SiteCheck(Json.read("{\"host\":\"example.org\",\"port\":443,\"code\":\"sni_blocked\",\"confidence\":\"high\",\"also\":[],"
            + "\"udp\":\"open\",\"retry_after\":null,\"addresses\":[],\"via_tunnel\":false,\"evidence\":[],\"whitelist\":null,"
            + "\"redirect\":null,\"advice\":[" + advice + "],\"bypass\":\"opens\",\"form\":1}"));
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
        flags();
        sites();
        System.out.println("Offers OK");
    }
}
