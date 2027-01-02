// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.check;

import java.math.BigInteger;
import java.net.InetAddress;
import java.net.UnknownHostException;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Calendar;
import java.util.Collections;
import java.util.GregorianCalendar;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.TimeZone;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.update.Updates;

/**
 * A voluntary report without personal data: which ways out worked on one operator this week. The
 * text and every closed list are those of proxy_workbench/unblock/diagnosis/field_report.py. There is no field for an
 * address, a server, a name or a device. Nothing here sends anything: the person reads the text first.
 */
public final class FieldReport {
    static final String TITLE = "Proxy Workbench field report 1", ISSUES = Updates.PROJECT + "/issues/new";
    static final int MAX_LINK = 5000;

    private static Map<String, String> table(String... pairs) {
        Map<String, String> result = new LinkedHashMap<>();
        for (String line : pairs) for (String pair : line.split("; ")) result.put(pair.split("=", 2)[0], pair.split("=", 2)[1]);
        return result;
    }

    public static final Map<String, String> COUNTRIES = Collections.unmodifiableMap(table(
        "ae=United Arab Emirates; az=Azerbaijan; by=Belarus; cn=China; cu=Cuba; eg=Egypt; et=Ethiopia; iq=Iraq; ir=Iran",
        "kg=Kyrgyzstan; kz=Kazakhstan; mm=Myanmar; pk=Pakistan; ru=Russia; sa=Saudi Arabia; sd=Sudan; sy=Syria; th=Thailand",
        "tj=Tajikistan; tm=Turkmenistan; tr=Turkey; ug=Uganda; uz=Uzbekistan; ve=Venezuela; vn=Vietnam; ye=Yemen"));
    public static final Map<String, String> OPERATORS = table(
        "ae-du=du; ae-etisalat=e& (Etisalat); az-azercell=Azercell; az-azeronline=AzerOnline; az-aztelekom=Aztelekom",
        "az-bakcell=Bakcell; az-katv1=KATV1; az-nar=Nar; az-uninet=Uninet; by-a1=A1; by-beltelecom=Beltelecom; by-life=life:)",
        "by-mts=MTS; cn-mobile=China Mobile; cn-telecom=China Telecom; cn-unicom=China Unicom; cu-etecsa=ETECSA, Cubacel",
        "eg-etisalat=e& (Etisalat); eg-orange=Orange; eg-vodafone=Vodafone; eg-we=WE (Telecom Egypt)",
        "et-ethiotelecom=Ethio Telecom; et-safaricom=Safaricom Ethiopia; iq-asiacell=Asiacell; iq-earthlink=EarthLink",
        "iq-hulum=Hulum; iq-korek=Korek; iq-newroz=Newroz Telecom; iq-zain=Zain; ir-asiatech=AsiaTech; ir-irancell=Irancell",
        "ir-mci=Hamrah-e Aval (MCI); ir-mobinnet=MobinNet; ir-rightel=RighTel; ir-shatel=Shatel; ir-tci=Mokhaberat (TCI)",
        "kg-beeline=Beeline; kg-kyrgyztelecom=Kyrgyztelecom; kg-mega=MegaCom; kg-o=O!; kg-saima=Saima Telecom",
        "kz-beeline=Beeline; kz-kazakhtelecom=Kazakhtelecom; kz-kcell=Kcell, activ; kz-tele2=Tele2, Altel; mm-atom=ATOM",
        "mm-mpt=MPT; mm-mytel=Mytel; mm-ooredoo=Ooredoo; pk-jazz=Jazz; pk-ptcl=PTCL; pk-ufone=Ufone; pk-zong=Zong",
        "ru-beeline=Beeline; ru-domru=Dom.ru (ER-Telecom); ru-megafon=MegaFon; ru-mgts=MGTS; ru-mts=MTS",
        "ru-rostelecom=Rostelecom; ru-t2=T2; ru-ttk=TTK; ru-yota=Yota; sa-mobily=Mobily; sa-salam=Salam; sa-stc=stc",
        "sa-zain=Zain; sd-mtn=MTN; sd-sudani=Sudani (Sudatel); sd-zain=Zain; sy-syriatel=Syriatel; sy-telecom=Syrian Telecom",
        "sy-zain=Zain Syria (formerly MTN); th-3bb=3BB; th-ais=AIS; th-nt=NT (National Telecom); th-true=True, dtac",
        "tj-babilon=Babilon; tj-megafon=MegaFon; tj-tcell=Tcell; tj-tojiktelecom=Tojiktelecom; tj-zet=ZET-Mobile",
        "tm-tmcell=TMCELL (Altyn Asyr); tm-turkmentelecom=Turkmentelecom; tr-superonline=Turkcell Superonline",
        "tr-turkcell=Turkcell; tr-turknet=TurkNet; tr-turksat=Turksat Kablonet; tr-turktelekom=Turk Telekom",
        "tr-vodafone=Vodafone; ug-airtel=Airtel; ug-mtn=MTN; uz-beeline=Beeline; uz-mobiuz=Mobiuz; uz-ucell=Ucell",
        "uz-uztelecom=Uztelecom, Uzmobile; ve-cantv=CANTV, Movilnet; ve-digitel=Digitel; ve-fibex=Fibex; ve-inter=Inter",
        "ve-movistar=Movistar; ve-netuno=NetUno; vn-fpt=FPT; vn-mobifone=MobiFone; vn-vietnamobile=Vietnamobile",
        "vn-viettel=Viettel; vn-vnpt=VNPT, VinaPhone; ye-sabafon=Sabafon; ye-yemenmobile=Yemen Mobile; ye-yemennet=YemenNet",
        "ye-you=YOU");
    static { for (String country : COUNTRIES.keySet()) OPERATORS.put(country + "-other", "Other"); }
    public static final Map<String, String> REGIONS = Collections.unmodifiableMap(table(
        "cn-central-south=Central and South; cn-east=East; cn-north=North; cn-northeast=Northeast; cn-northwest=Northwest",
        "cn-southwest=Southwest; ir-1=Tehran, Alborz, Qazvin, Mazandaran, Semnan, Golestan, Qom",
        "ir-2=Isfahan, Fars, Bushehr, Chaharmahal and Bakhtiari, Hormozgan, Kohgiluyeh and Boyer-Ahmad",
        "ir-3=East and West Azerbaijan, Ardabil, Zanjan, Gilan, Kurdistan",
        "ir-4=Kermanshah, Ilam, Lorestan, Hamadan, Markazi, Khuzestan",
        "ir-5=Razavi, North and South Khorasan, Kerman, Yazd, Sistan and Baluchestan",
        "ru-central=Central; ru-far-east=Far East; ru-north-caucasus=North Caucasus; ru-northwest=Northwest; ru-siberia=Siberia",
        "ru-south=South; ru-ural=Ural; ru-volga=Volga; tr-aegean=Aegean; tr-black-sea=Black Sea; tr-central=Central Anatolia",
        "tr-east=Eastern Anatolia; tr-marmara=Marmara; tr-mediterranean=Mediterranean; tr-southeast=Southeastern Anatolia"));
    public static final List<String> NETWORKS = Arrays.asList("mobile", "home");
    public static final List<String> METHODS = Arrays.asList(("reality_tcp ws_cdn hysteria2 amneziawg chain dns_tunnel turn telegram_ws"
        + " desync:split desync:split-first desync:segments desync:disorder desync:records desync:records-split desync:oob"
        + " desync:records-disorder desync:records-oob desync:records-segments"
        + " tor_vanilla tor_obfs4 tor_webtunnel tor_snowflake tor_meek_lite").split(" "));
    /** The divided first bytes of engine/hello.go, by the desktop strategy with the same technique. */
    private static final String[] FORMS = {null, "desync:records-split", "desync:split-first", "desync:records-disorder"};
    /** cdn.BUILTIN: a WebSocket node counts as behind a CDN only with such an address. */
    public static final List<String> CDN = Arrays.asList(("173.245.48.0/20 103.21.244.0/22 103.22.200.0/22 103.31.4.0/22"
        + " 141.101.64.0/18 108.162.192.0/18 190.93.240.0/20 188.114.96.0/20 197.234.240.0/22 198.41.128.0/17 162.158.0.0/15"
        + " 104.16.0.0/13 104.24.0.0/14 172.64.0.0/13 131.0.72.0/22 2400:cb00::/32 2606:4700::/32 2803:f800::/32 2405:b500::/32"
        + " 2405:8100::/32 2a06:98c0::/29 2c0f:f248::/32 23.235.32.0/20 43.249.72.0/22 90.98.0.0/17 90.98.128.0/18"
        + " 103.244.50.0/24 103.245.222.0/23 103.245.224.0/24 104.156.80.0/20 140.248.64.0/18 140.248.128.0/17 146.75.0.0/17"
        + " 151.101.0.0/16 157.52.64.0/18 167.82.0.0/17 167.82.128.0/20 167.82.160.0/20 167.82.224.0/20 172.111.64.0/18"
        + " 185.31.16.0/22 199.27.72.0/21 199.232.0.0/16 2a04:4e40::/32 2a04:4e42::/31 2a04:4e44::/32").split(" "));

    private static OpenNodes.Failure bad(String code) { return new OpenNodes.Failure(code); }

    public static List<String> operators(String country) { return starting(OPERATORS, country); }
    public static List<String> regions(String country) { return starting(REGIONS, country); }

    private static List<String> starting(Map<String, String> names, String country) {
        List<String> result = new ArrayList<>();
        for (String name : names.keySet()) if (name.startsWith(country + "-")) result.add(name);
        return result;
    }

    /** One try of one way. `target` keeps the servers apart and never reaches the text. */
    public static final class Attempt {
        public final String method, target;
        public final int ms; // 0 when it failed
        public Attempt(String method, int ms, String target) {
            this.method = method;
            this.ms = ms;
            this.target = target;
        }
    }

    // ---- What this phone has measured ----

    /** The way of a node, or null when the list has no honest name for it. */
    public static String method(OpenNodes.Node node) {
        String kind = node.kind(), server = (String) node.options.get("server"), network = String.valueOf(node.options.getOrDefault("network", "tcp"));
        if (node.options.containsKey("reality-opts")) return network.equals("tcp") ? "reality_tcp" : null;
        if (kind.equals("hysteria2")) return "hysteria2";
        if (kind.equals("wireguard")) return disguised(node.options.get("amnezia-wg-option")) && !behindCdn(server)
            && !server.endsWith(".cloudflareclient.com") ? "amneziawg" : null;
        boolean web = kind.equals("vless") || kind.equals("vmess") || kind.equals("trojan");
        boolean tls = kind.equals("trojan") || Boolean.TRUE.equals(node.options.get("tls"));
        return web && tls && network.equals("ws") && behindCdn(server) ? "ws_cdn" : null;
    }

    /** AmneziaWG settings that change the packets. Without them it is plain WireGuard. */
    private static boolean disguised(Object options) {
        if (!(options instanceof Map)) return false;
        for (String name : "jc s1 s2 s3 s4 i1 i2 i3 i4 i5 header-protection-key content-padding-addition random-trailers h1 h2 h3 h4".split(" ")) {
            Object value = ((Map<?, ?>) options).get(name);
            String plain = name.matches("h[1-4]") ? name.substring(1) : "0";
            if (value != null && !value.equals("") && !value.equals(false) && !String.valueOf(value).equals("0")
                    && !String.valueOf(value).equals(plain)) return true;
        }
        return false;
    }

    private static boolean behindCdn(String server) {
        if (!OpenNodes.literal(server)) return false; // nothing here asks DNS
        byte[] address = raw(server);
        for (String range : CDN) {
            byte[] network = raw(range.substring(0, range.indexOf('/')));
            int shift = address.length * 8 - Integer.parseInt(range.substring(range.indexOf('/') + 1));
            if (network.length == address.length && new BigInteger(1, network).shiftRight(shift).equals(new BigInteger(1, address).shiftRight(shift)))
                return true;
        }
        return false;
    }

    private static byte[] raw(String literal) {
        try { return InetAddress.getByName(literal).getAddress(); }
        catch (UnknownHostException impossible) { throw new AssertionError(impossible); }
    }

    /** Local addresses never pass the operator, so such a node says nothing about it. */
    private static boolean local(String server) {
        return server.equals("localhost") || server.endsWith(".localhost") || server.endsWith(".local")
            || OpenNodes.literal(server) && !EntryTask.isPublic(server);
    }

    /**
     * Tries of the last test of the list. A failure counts only when the server was silent and is the
     * person's own: a server that refused, and a dead node of a stranger, say nothing about the operator.
     */
    public static List<Attempt> collect(OpenNodes nodes, OpenNodes.Report report) {
        List<Attempt> result = new ArrayList<>();
        for (Map.Entry<Integer, Integer> row : report.delays.entrySet()) {
            if (row.getKey() < 0 || row.getKey() >= nodes.nodes.size() || row.getValue() < 0) continue;
            OpenNodes.Node node = nodes.nodes.get(row.getKey());
            String method = local((String) node.options.get("server")) ? null : method(node);
            if (method != null && (row.getValue() > 0 || !nodes.strangers.contains(node.key) && !report.denied.contains(row.getKey())))
                result.add(new Attempt(method, row.getValue(), node.key));
        }
        return result;
    }

    /** Test sites that opened only with the bypass. A site that opens anyway proves nothing about it. */
    public static List<Attempt> collectSites(OpenNodes.Report report) {
        List<Attempt> result = new ArrayList<>();
        for (Map.Entry<Integer, Integer> row : report.forms.entrySet())
            if (row.getValue() > 0 && row.getValue() < FORMS.length)
                result.add(new Attempt(FORMS[row.getValue()], report.delays.getOrDefault(row.getKey(), 0), "site " + row.getKey()));
        return result;
    }

    // ---- The text ----

    public static String week(long unixMs) {
        Calendar calendar = new GregorianCalendar(TimeZone.getTimeZone("UTC"), Locale.ROOT);
        calendar.setFirstDayOfWeek(Calendar.MONDAY);
        calendar.setMinimalDaysInFirstWeek(4); // ISO 8601
        calendar.setTimeInMillis(unixMs);
        return String.format(Locale.ROOT, "%d-W%02d", calendar.getWeekYear(), calendar.get(Calendar.WEEK_OF_YEAR));
    }

    /** The exact text that would leave the phone. `whitelist` is SiteCheck.Allowed.active, `region` may be null. */
    public static String build(List<Attempt> attempts, String operator, String region, String network, Boolean whitelist, long unixMs) {
        if (!OPERATORS.containsKey(operator)) throw bad("invalid_operator");
        String country = operator.substring(0, operator.indexOf('-'));
        if (region != null && !regions(country).contains(region)) throw bad("invalid_region");
        if (!NETWORKS.contains(network)) throw bad("invalid_network");
        StringBuilder text = new StringBuilder(TITLE).append("\ncountry = ").append(country).append("\nregion = ")
            .append(region == null ? "none" : region).append("\noperator = ").append(operator).append("\nnetwork = ").append(network)
            .append("\nweek = ").append(week(unixMs)).append("\nwhitelist = ")
            .append(whitelist == null ? "unknown" : whitelist ? "on" : "off").append('\n');
        int ways = 0;
        for (String method : METHODS) { // a fixed order, because the order of the tests could carry data too
            Map<String, List<Attempt>> servers = new LinkedHashMap<>();
            for (Attempt attempt : attempts)
                if (attempt.method.equals(method)) servers.computeIfAbsent(attempt.target, name -> new ArrayList<>()).add(attempt);
            if (servers.isEmpty()) continue;
            ways++;
            text.append(method).append(" = ").append(result(servers.values())).append('\n');
        }
        if (ways == 0) throw bad("nothing_to_report");
        return text.toString();
    }

    /** The best server speaks for the way: a dead server beside it proves nothing. */
    private static String result(Iterable<List<Attempt>> servers) {
        String[] words = {"works", "unstable", "fails"};
        List<List<Integer>> delays = Arrays.asList(new ArrayList<>(), new ArrayList<>(), new ArrayList<>());
        int best = 2;
        for (List<Attempt> tries : servers) {
            List<Integer> good = new ArrayList<>();
            for (Attempt attempt : tries) if (attempt.ms > 0) good.add(attempt.ms);
            int place = good.size() * 5 >= tries.size() * 4 ? 0 : good.isEmpty() ? 2 : 1;
            best = Math.min(best, place);
            delays.get(place).addAll(good);
        }
        List<Integer> times = delays.get(best);
        if (times.isEmpty()) return words[best];
        Collections.sort(times);
        double middle = (times.get((times.size() - 1) / 2) + times.get(times.size() / 2)) / 2.0;
        return words[best] + (middle < 300 ? ", fast" : middle < 1000 ? ", medium" : ", slow");
    }

    public static String fileName(String text) {
        return "field-report-" + value(text, "operator") + "-" + value(text, "network") + "-" + value(text, "week") + ".txt";
    }

    private static String value(String text, String name) {
        for (String line : text.split("\n")) if (line.startsWith(name + " = ")) return line.substring(name.length() + 3);
        throw bad("report_invalid");
    }

    /** Every way failed. A phone without any connection reports the same, so first open an ordinary site. */
    public static boolean nothingWorked(String text) { return !text.contains(" = works") && !text.contains(" = unstable"); }

    /** Opening this address already hands the text to GitHub. Warn before that, not after. */
    public static String github(String text) {
        String title = "Field report: " + value(text, "operator") + ", " + value(text, "network") + ", " + value(text, "week");
        String link = ISSUES + "?title=" + quote(title) + "&body=" + quote(text);
        if (link.length() > MAX_LINK) throw bad("link_too_long");
        return link;
    }

    private static String quote(String text) {
        StringBuilder result = new StringBuilder();
        for (byte b : text.getBytes(StandardCharsets.UTF_8)) {
            char c = (char) (b & 255);
            if (c < 128 && (Character.isLetterOrDigit(c) || "_.-~/".indexOf(c) >= 0)) result.append(c);
            else result.append(String.format(Locale.ROOT, "%%%02X", (int) c));
        }
        return result.toString();
    }
}
