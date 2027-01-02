// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.servers;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Base64;
import java.util.Collections;
import java.util.HashMap;
import java.util.List;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.Pairs;
import org.proxyworkbench.vpn.search.Verify;
import org.proxyworkbench.vpn.session.Exit;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Json;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.update.Updates;

/** Nodes, links, subscriptions and the saved choice of the open mode. No network. */
public final class OpenNodesTest {
    private static final String ID = "b831381d-6324-4d53-ad4f-8cda48b30811";
    private static final String REALITY = "vless://" + ID + "@203.0.113.7:443?encryption=none&flow=xtls-rprx-vision"
        + "&security=reality&sni=www.example.com&fp=firefox&pbk=Z84J2IelR9ch3k8VtlVhhs5ycBUlXA7wHBWcBrjqnAw"
        + "&sid=6ba85179e30d4fc2&spx=%2F&type=tcp&headerType=none#%F0%9F%87%B3%F0%9F%87%B1%20%D0%94%D0%BE%D0%BC";
    private static final String CONF = "[Interface]\nPrivateKey = eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=\n"
        + "Address = 10.8.1.2/32, fd00::2/128\nDNS = 1.1.1.1, home.lan\nJc = 4\nJmin = 40\nJmax = 70\nS1 = 86\nS2 = 574\n"
        + "H1 = 1\nH2 = 2-9\nH3 = 3\nH4 = 4\nI1 = <b 0xc0ff>\n# comment\n\n[Peer]\n"
        + "PublicKey = Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=\nAllowedIPs = 0.0.0.0/0\nAllowedIPs = ::/0\n"
        + "Endpoint = [2001:DB8::5]:51820\nPersistentKeepalive = 25\n";

    private static final String KEY = "eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=", PIN = String.join("-", Collections.nCopies(32, "AB"));

    private static void expect(boolean ok) { if (!ok) throw new AssertionError(); }

    private static void same(Object actual, Object expected) {
        if (!String.valueOf(expected).equals(String.valueOf(actual)))
            throw new AssertionError("Expected " + expected + "\nReceived " + actual);
    }

    private interface Attempt { void run() throws Exception; }

    private static void refuse(String code, Attempt attempt) throws Exception {
        try { attempt.run(); }
        catch (OpenNodes.Failure refused) {
            same(refused.code, code);
            same(refused.toString(), OpenNodes.Failure.class.getName() + ": " + code);
            expect(refused.getCause() == null);
            return;
        }
        throw new AssertionError("Accepted instead of " + code);
    }

    private static String encode(String text) {
        return Base64.getEncoder().encodeToString(text.getBytes(StandardCharsets.UTF_8));
    }

    private static OpenNodes.Node one(String text) {
        OpenNodes.Import result = OpenNodes.parse(text);
        expect(result.nodes.size() == 1 && result.skipped == 0);
        return result.nodes.get(0);
    }

    private static OpenNodes with(String text) { return OpenNodes.EMPTY.add(OpenNodes.parse(text)); }

    private static void links() throws Exception {
        String at = "vless://" + ID + "@a.example.com:443?security=tls&", base = "{type=vless, server=a.example.com, udp=true, "
            + "port=443, uuid=" + ID + ", ", tls = ", tls=true, client-fingerprint=chrome}";
        String[][] cases = {
            {REALITY, "{type=vless, server=203.0.113.7, udp=true, port=443, uuid=" + ID + ", flow=xtls-rprx-vision, network=tcp, "
                + "tls=true, reality-opts={public-key=Z84J2IelR9ch3k8VtlVhhs5ycBUlXA7wHBWcBrjqnAw, short-id=6ba85179e30d4fc2, spider-x=/}, "
                + "client-fingerprint=firefox, servername=www.example.com}"},
            {at + "type=ws&host=cdn.example.com&path=%2Fws%3Fed%3D2048", base + "network=ws, ws-opts={"
                + "early-data-header-name=Sec-WebSocket-Protocol, headers={Host=cdn.example.com}, max-early-data=2048, path=/ws}" + tls},
            {at + "type=httpupgrade&path=/u%3Fed%3D2560", base + "network=ws, ws-opts={path=/u, v2ray-http-upgrade=true, "
                + "v2ray-http-upgrade-fast-open=true}" + tls},
            {at + "type=ws&sni=front.example", base + "network=ws, ws-opts={headers={Host=front.example}}, servername=front.example" + tls},
            {at + "type=grpc&serviceName=/a/b%7Cc", base + "network=grpc, grpc-opts={grpc-service-name=/a/b}" + tls},
            {at + "type=xhttp&path=/x&mode=auto&extra=%7B%22xPaddingBytes%22%3A%22100-1000%22%2C%22sessionIDKey%22%3A%22k%22%2C"
                + "%22xmux%22%3A%7B%22maxConcurrency%22%3A%2216-32%22%2C%22cMaxReuseTimes%22%3A0%7D%7D", base + "network=xhttp, "
                + "xhttp-opts={mode=auto, path=/x, reuse-settings={max-concurrency=16-32}, session-key=k, x-padding-bytes=100-1000}" + tls},
            {"trojan://p%40ss%3Aword+1@t.example:443?sni=s.example&allowInsecure=1&alpn=h2,http/1.1", "{type=trojan, server=t.example, "
                + "udp=true, port=443, password=p@ss:word+1, client-fingerprint=chrome, sni=s.example, alpn=[h2, http/1.1], skip-cert-verify=true}"},
            {"ss://" + encode("aes-256-gcm:pa:ss").replace("=", "") + "@s.example:8388#x", "{type=ss, server=s.example, udp=true, "
                + "port=8388, cipher=aes-256-gcm, password=pa:ss}"},
            {"ss://" + encode("chacha20-poly1305:secret@1.2.3.4:8388"), "{type=ss, server=1.2.3.4, udp=true, port=8388, "
                + "cipher=chacha20-ietf-poly1305, password=secret}"},
            {"ss://2022-blake3-aes-128-gcm:AAAA%2BAAA%3D@s.example:1?plugin=obfs-local%3Bobfs%3Dhttp%3Bobfs-host%3Dw.example",
                "{type=ss, server=s.example, udp=true, port=1, cipher=2022-blake3-aes-128-gcm, password=AAAA+AAA=, plugin=obfs, "
                + "plugin-opts={host=w.example, mode=http}}"},
            {"hy2://letmein@h.example:123,5000-6000/?insecure=1&obfs=salamander&obfs-password=g&sni=r.example", "{type=hysteria2, "
                + "server=h.example, ports=123,5000-6000, port=123, password=letmein, sni=r.example, skip-cert-verify=true, "
                + "obfs=salamander, obfs-password=g}"},
            {"hysteria2://u:p@h.example?mport=2000-3000&hop-interval=30s&upmbps=50&pinSHA256=" + PIN, "{type=hysteria2, server=h.example, "
                + "port=443, password=u:p, ports=2000-3000, hop-interval=30, up=50, fingerprint=" + PIN.replace("-", "").toLowerCase() + "}"},
            {"tuic://" + ID + ":pass@t.example:443?congestion_control=bbr&udp_relay_mode=native&alpn=h3", "{type=tuic, "
                + "server=t.example, port=443, uuid=" + ID + ", password=pass, alpn=[h3], congestion-controller=bbr, udp-relay-mode=native}"},
            {"anytls://pw@[2001:DB8::1]:8443?sni=x.example&insecure=0", "{type=anytls, server=2001:db8::1, udp=true, port=8443, "
                + "password=pw, sni=x.example, client-fingerprint=chrome}"},
            {"wg://" + KEY.replace("+", "%2B") + "@w.example:51820?publickey=" + KEY + "&address=10.0.0.2/32&reserved=1,2,3&jc=4&h1=5&mtu=1280",
                "{type=wireguard, server=w.example, udp=true, port=51820, private-key=" + KEY + ", public-key=" + KEY + ", ip=10.0.0.2, "
                + "mtu=1280, reserved=[1, 2, 3], amnezia-wg-option={h1=5, jc=4}}"},
            {"vmess://" + encode("{\"v\":\"2\",\"ps\":\"тест\",\"add\":\"v.example\",\"port\":\"443\",\"id\":\"" + ID + "\",\"aid\":0,"
                + "\"net\":\"ws\",\"type\":\"none\",\"host\":\"h.example\",\"path\":\"/p\",\"tls\":\"tls\",\"sni\":\"s.example\"}"),
                "{type=vmess, server=v.example, port=443, uuid=" + ID + ", udp=true, tls=true, client-fingerprint=chrome, "
                + "servername=s.example, alterId=0, cipher=auto, packet-encoding=xudp, network=ws, ws-opts={headers={Host=h.example}, path=/p}}"},
            {CONF, "{type=wireguard, server=2001:db8::5, port=51820, udp=true, private-key=eCtXsJZ27+4PbhDkHnB923tkUn2Gj59wZw5wFA75MnU=, "
                + "public-key=Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=, ip=10.8.1.2, ipv6=fd00::2, persistent-keepalive=25, "
                + "allowed-ips=[0.0.0.0/0, ::/0], dns=[1.1.1.1], remote-dns-resolve=true, amnezia-wg-option={h1=1, h2=2-9, h3=3, "
                + "h4=4, i1=<b 0xc0ff>, jc=4, jmax=70, jmin=40, s1=86, s2=574}}"},
        };
        for (String[] pair : cases) {
            OpenNodes.Node node = one(pair[0]);
            // Neither order of the fields nor the account data belongs to the label.
            same(ordered(node.options), sorted(pair[1]));
            expect(!node.detail().contains(ID) && !node.detail().contains("secret") && !node.detail().contains("letmein"));
        }
        same(one(REALITY).name, "🇳🇱 Дом");
        same(one(REALITY).detail(), "VLESS · Reality · 203.0.113.7:443");
        same(one(CONF).detail(), "AmneziaWG · [2001:db8::5]:51820");
        same(one(cases[15][0]).name, "тест");
        same(one("vless://" + ID + "@пример.рф:1#50% off").options.get("server"), "xn--e1afmkfd.xn--p1ai");
        same(one("vless://" + ID + "@a.example:1#a%0Ab%E2%80%AEc%20%20d").name, "a b c d");
        expect(one("trojan://x@t.example:1?allowInsecure=1").unverified() && !one(REALITY).unverified());
        expect(one("vless://" + ID + "@a.example:1?udp=0").options.get("udp").equals(false)); // or the engine would turn it on
        same(one("vless://" + ID + "@a.example:443?type=xhttp&extra=%7B%22downloadSettings%22%3A%7B%22address%22%3A%22down.example%22%2C"
            + "%22port%22%3A8443%7D%7D").detail(), "VLESS · a.example:443 ↓ down.example");

        String v = "vless://" + ID + "@a.example:443?";
        for (String[] bad : new String[][]{
                {"unsupported_type", "ssr://abc"}, {"unsupported_type", "mieru://x@1.2.3.4:1080"}, {"invalid_link", "http://a.example/list"}, {"invalid_link", "https://a.example"}, {"invalid_port", "socks5://1.2.3.4:0"}, {"invalid_link", "vless"},
                {"unsupported_transport", v + "type=kcp"}, {"unsupported_transport", "trojan://x@a.example:1?type=xhttp"},
                {"unsupported_transport", v + "type=xhttp&mode=stream-one&extra=%7B%22downloadSettings%22%3A%7B%22port%22%3A1%7D%7D"},
                {"unsupported_transport", v + "type=xhttp&mode=gun"}, {"unsupported_transport", v + "type=ws&security=reality&pbk=" + KEY.replace('+', '-')},
                {"unsupported_transport", "ss://" + encode("aes-128-gcm:p") + "@a.example:1?type=grpc"},
                {"unsupported_transport", v + "fm=%7B%22tcp%22%3A%5B%7B%22type%22%3A%22sudoku%22%7D%5D%7D"},
                {"unsupported_security", v + "security=x"}, {"unsupported_security", "trojan://x@a.example:1?security=none"},
                {"unsupported_flow", v + "flow=xtls-rprx-direct"}, {"invalid_reality", v + "security=reality&pbk=abc"},
                {"invalid_pin", "trojan://x@a.example:1?pcs=abcd"}, {"unsupported_transport", v + "type=mkcp"},
                {"unsupported_field", v + "security=tls&sni=a.example&vcn=b.example,c.example"}, {"invalid_credentials", "trojan://a.example:443"},
                {"invalid_field", v + "type=ws&path=/%C2%80"}, {"invalid_reality", v + "security=reality"}, {"invalid_field", v + "udp=maybe"},
                {"invalid_port", "vless://" + ID + "@a.example:0"}, {"invalid_port", "vless://" + ID + "@a.example"},
                {"invalid_port", "hy2://x@a.example:1,9-2"}, {"invalid_server", "vless://" + ID + "@a..b:1"},
                {"invalid_server", "vless://" + ID + "@1.2.3.256:1"}, {"invalid_server", "vless://" + ID + "@1.2.3.04:1"},
                {"invalid_server", "vless://" + ID + "@[::1::]:1"}, {"invalid_credentials", "vless://@a.example:1"},
                {"unsupported_plugin", "ss://" + encode("a:b") + "@a.example:1?plugin=kcptun"},
                {"invalid_link", "vless://%zz@a.example:1"}, {"invalid_link", "vmess://" + encode("{}")}})
            refuse(bad[0].equals("invalid_link") && bad[1].startsWith("vmess") ? "invalid_server" : bad[0], () -> OpenLinks.parse(bad[1]));
        System.out.println("Open links OK");
    }

    /** Links with the key that parse_link of proxy_workbench/unblock/nodes/links.py gives them, one for every other form. */
    private static final String[][] DESKTOP = {
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@203.0.113.1:443?security=reality&encryption=none&pbk=AAECAwQFBgcICQoLDA0O"
            + "DxAREhMUFRYXGBkaGxwdHh8&sid=0123abcd&spx=%2Fa&fp=firefox&sni=www.example.com&flow=xtls-rprx-vision-udp443&type=tcp#%F0"
            + "%9F%87%B3%F0%9F%87%B1%20Амстердам",
            "4f748fd8db568c878c49e1b75a48345fa56222bab13ca5313ce91b07d5fa5bcf"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@[2001:db8::1]:8443?security=tls&type=ws&host=h.example&path=%2Fws%3Fa%3D1"
            + "%26ed%3D2048&sni=s.example&alpn=h2%2Chttp%2F1.1&allowInsecure=1&packetEncoding=packet&pcs=AB:AB:AB:AB:AB:AB:AB:AB:AB:A"
            + "B:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB:AB",
            "24901c3f5bcf048f73e0b678533ebf06de93f4aa870bb23358521aed7ec0cab4"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=tls&type=httpupgrade&host=h.example&path=/up?ed=25"
            + "60#n",
            "f11ff376682feff0ffd136812453791f45a10503bc2187dd5d095f3cb6141d7e"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=tls&type=grpc&serviceName=svc&mode=multi&ech=e.exa"
            + "mple%2Bhttps%3A%2F%2F1.1.1.1%2Fdns-query#n",
            "e627e6eada8c1c1bb0a1bca934754dc35191c29b4027fc783123542d51f35673"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@203.0.113.7:443?security=tls&type=ws&path=/w&sni=s.example#n",
            "27b29598892dbd1b1ce67990c77a2ab01b3e67764f55709768f26da5cc4c8e5b"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?type=grpc&serviceName=&mode=gun#n",
            "1427a30463a6625a7d169e1a11f9906116067e852dd53327e9ab0326ed920efc"},
        {"trojan://p@a.example:443?type=grpc&serviceName=%2Fa%2Fb%7Cc#n",
            "3059ad8b869963a86607ac27a335d454ff4588b2df124b57fe63e0fba05596b1"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=tls&type=http&host=a.example,b.example&path=/h&ech"
            + "=AEX+DQ==#n",
            "b371dfb20274588581358fd81f73abe53c8cf9de28175d20cf28c2a578aaa429"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:80?type=tcp&headerType=http&host=a.example,b.example&path=/&sec"
            + "urity=none&fp=chrome&sni=x.example#n",
            "5e3e52e4e19732e89a157af13ee8dbc679a9767340d0efeee5e5e30a3ba5ade3"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=tls&type=splithttp&mode=packet-up&path=%2Fx&host=h"
            + ".example&extra=%7B%22xPaddingBytes%22%3A%20%7B%22from%22%3A%20100%2C%20%22to%22%3A%201000%7D%2C%20%22noGRPCHeader%22%3"
            + "A%20true%2C%20%22scMaxEachPostBytes%22%3A%201000000%2C%20%22sessionKey%22%3A%20%22x_session%22%2C%20%22uplinkHTTPMetho"
            + "d%22%3A%20%22PUT%22%2C%20%22noSSEHeader%22%3A%20true%2C%20%22headers%22%3A%20%7B%22X-A%22%3A%20%22b%22%7D%2C%20%22xmux"
            + "%22%3A%20%7B%22maxConcurrency%22%3A%20%2216-32%22%2C%20%22cMaxReuseTimes%22%3A%200%2C%20%22hKeepAlivePeriod%22%3A%2030"
            + "%7D%2C%20%22downloadSettings%22%3A%20%7B%22address%22%3A%20%22down.example%22%2C%20%22port%22%3A%208443%2C%20%22networ"
            + "k%22%3A%20%22xhttp%22%2C%20%22security%22%3A%20%22reality%22%2C%20%22realitySettings%22%3A%20%7B%22serverName%22%3A%20"
            + "%22r.example%22%2C%20%22publicKey%22%3A%20%22AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8%22%2C%20%22shortId%22%3A%20%2"
            + "2ab%22%2C%20%22fingerprint%22%3A%20%22firefox%22%7D%2C%20%22xhttpSettings%22%3A%20%7B%22path%22%3A%20%22/down%22%2C%20"
            + "%22host%22%3A%20%22d.example%22%2C%20%22extra%22%3A%20%7B%22xmux%22%3A%20%7B%22maxConnections%22%3A%204%7D%7D%7D%7D%7D"
            + "#n",
            "d3ff39f87fd8f852fe4cc2fb43672ff5b1f9efc47b801dd0142112bec4066e36"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=reality&pbk=AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGx"
            + "wdHh8&sni=r.example&type=xhttp&host=r.example&extra=%7B%22downloadSettings%22%3A%20%7B%22address%22%3A%20%22cdn.exampl"
            + "e%22%2C%20%22port%22%3A%20443%2C%20%22network%22%3A%20%22xhttp%22%2C%20%22security%22%3A%20%22tls%22%2C%20%22tlsSettin"
            + "gs%22%3A%20%7B%22serverName%22%3A%20%22c.example%22%7D%2C%20%22xhttpSettings%22%3A%20%7B%22path%22%3A%20%22/x%22%7D%7D"
            + "%7D#n",
            "0c65aa27384ad35503dfcdcd0a497dac01940120185279038c4ac20ad8c28552"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=tls&type=xhttp&host=h.example&pcs=abababababababab"
            + "abababababababababababababababababababababababab&vcn=c.example&ech=AEX%2BDQ==&extra=%7B%22downloadSettings%22%3A%20%7B"
            + "%22address%22%3A%20%22d.example%22%2C%20%22port%22%3A%20443%2C%20%22security%22%3A%20%22tls%22%2C%20%22tlsSettings%22%"
            + "3A%20%7B%22serverName%22%3A%20%22d.example%22%2C%20%22pinnedPeerCertSha256%22%3A%20%22cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd"
            + "cdcdcdcdcdcdcdcdcdcdcdcdcdcdcdcd%22%2C%20%22verifyPeerCertByName%22%3A%20%22e.example%22%2C%20%22echConfigList%22%3A%2"
            + "0%22AEX%2BDQ%3D%3D%22%7D%2C%20%22xhttpSettings%22%3A%20%7B%22path%22%3A%20%22/x%22%7D%7D%7D#n",
            "543f2f8ea81b5172099ce60ff4b627e9fca651ee5ca5a24a558b7b75b68aa7d3"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=tls&type=xhttp&pcs=abababababababababababababababa"
            + "babababababababababababababababab&vcn=c.example&ech=AEX%2BDQ==&extra=%7B%22downloadSettings%22%3A%20%7B%22address%22%3"
            + "A%20%22cdn.example%22%2C%20%22port%22%3A%20443%2C%20%22network%22%3A%20%22xhttp%22%2C%20%22security%22%3A%20%22tls%22%"
            + "2C%20%22tlsSettings%22%3A%20%7B%22serverName%22%3A%20%22c.example%22%7D%2C%20%22xhttpSettings%22%3A%20%7B%22path%22%3A"
            + "%20%22/x%22%7D%7D%7D#n",
            "0f2a1ad91e58d525aac03cd759a7315ab7a8c430cfe6d5a19ae8cd6f3011cf24"},
        {"vless://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?security=tls&sni=s.example&vcn=c.example#n",
            "ae59b8cab277ff1a92cdeffbed7245b4db66ce5f5c44054cbffa673eca006758"},
        {"vmess://eyJ2IjogIjIiLCAicHMiOiAi0JjQvNGPIPCfmoAiLCAiYWRkIjogImEuZXhhbXBsZSIsICJwb3J0IjogODQ0MywgImlkIjogImI4MzEzODFkLT"
            + "YzMjQtNGQ1My1hZDRmLThjZGE0OGIzMDgxMSIsICJhaWQiOiAyLCAic2N5IjogImFlcy0xMjgtZ2NtIiwgIm5ldCI6ICJ3cyIsICJ0eXBlIjogIm5vbmUi"
            + "LCAiaG9zdCI6ICJoLmV4YW1wbGUiLCAicGF0aCI6ICIvcD9lZD0yMDQ4IiwgInRscyI6ICJ0bHMiLCAic25pIjogInMuZXhhbXBsZSIsICJhbHBuIjogIm"
            + "gyLGh0dHAvMS4xIiwgImZwIjogInNhZmFyaSIsICJpbnNlY3VyZSI6ICIxIn0=",
            "ae6d7b2d97eb99603c8e5aae6a98a9ecc0611ab236940c298b2cbcd8f58417c1"},
        {"vmess://eyJ2IjogIjIiLCAicHMiOiAibiIsICJhZGQiOiAiYS5leGFtcGxlIiwgInBvcnQiOiAiNDQzIiwgImlkIjogImI4MzEzODFkLTYzMjQtNGQ1My"
            + "1hZDRmLThjZGE0OGIzMDgxMSIsICJhaWQiOiAiMCIsICJuZXQiOiAiZ3JwYyIsICJwYXRoIjogInN2YyIsICJ0eXBlIjogImd1biIsICJ0bHMiOiAidGxz"
            + "IiwgImZwIjogIiIsICJzbmkiOiAiIn0=",
            "360af293591e0a58fba6cf070a3557fae9e75957d1595540cdcb7b55ad71fec4"},
        {"vmess://eyJ2IjogIjIiLCAicHMiOiAibiIsICJhZGQiOiAiYS5leGFtcGxlIiwgInBvcnQiOiAiNDQzIiwgImlkIjogImI4MzEzODFkLTYzMjQtNGQ1My"
            + "1hZDRmLThjZGE0OGIzMDgxMSIsICJhaWQiOiAiMCIsICJuZXQiOiAidGNwIiwgInR5cGUiOiAiaHR0cCIsICJwYXRoIjogIi9hIiwgImhvc3QiOiAiaC5l"
            + "eGFtcGxlIiwgInRscyI6ICIifQ==",
            "8ef9ddbcc0e6feee54d979fa326079b8ed381ad28d21d45bfe86bbe4f14c431c"},
        {"vmess://eyJ2IjogIjIiLCAicHMiOiAibiIsICJhZGQiOiAiYS5leGFtcGxlIiwgInBvcnQiOiAiNDQzIiwgImlkIjogImI4MzEzODFkLTYzMjQtNGQ1My"
            + "1hZDRmLThjZGE0OGIzMDgxMSIsICJhaWQiOiAiMCIsICJuZXQiOiAia2NwIiwgInR5cGUiOiAid2VjaGF0LXZpZGVvIiwgInBhdGgiOiAic2UgZWQiLCAi"
            + "dGxzIjogIiJ9",
            "8fae5fd7285b7448276ea96c8737210a48d8706dd23c0dec101448d215e638e6"},
        {"vmess://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?type=kcp&headerType=none&seed=s&mtu=1200#n",
            "64688aa88e7e487e8febae373dd24e7913a0b54a9e6ef21cdf22c54c5a3ea812"},
        {"vmess://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?type=kcp&fm=%7B%22udp%22%3A%20%5B%7B%22type%22%3A%20%22mkcp"
            + "-legacy%22%2C%20%22settings%22%3A%20%7B%22value%22%3A%20%22s%22%7D%7D%2C%20%7B%22type%22%3A%20%22mkcp-legacy%22%2C%20%"
            + "22settings%22%3A%20%7B%22header%22%3A%20%22wechat%22%7D%7D%5D%7D#n",
            "649c85effbfcf516121b4a900aed399c9b18f3f3d40cbec79b9aab4bd47e67ac"},
        {"vmess://b831381d-6324-4d53-ad4f-8cda48b30811@a.example:443?encryption=chacha20-poly1305&security=tls&type=tcp&packetEn"
            + "coding=none#n",
            "a6b0107d24670554f1620c3626cd6f2c05428368f547a452bbcd6c2c25347a6c"},
        {"vmess://YXV0bzpiODMxMzgxZC02MzI0LTRkNTMtYWQ0Zi04Y2RhNDhiMzA4MTFAYS5leGFtcGxlOjQ0Mw==?remarks=n&obfs=websocket&obfsPara"
            + "m=h.example&path=/x&tls=1&peer=p.example",
            "e781304431f9290dda36a3c49622e1c43d59189211d8f2374c651ea82e71def3"},
        {"trojan://p%40ss%3Aw%2F%23@a.example:443?sni=s.example&type=ws&path=/t&host=h.example#n",
            "8726ad4b6b538583fc15e04b1c3c86d1c81e8d277ef048a1d95b55af0035ddb7"},
        {"trojan://p@a.example:443?security=reality&pbk=AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8&sni=s.example&type=tcp#n",
            "e80a574233f44771d4263b619d5ccd1628d1fd97b60d852d0c972247878afffb"},
        {"ss://YWVzLTI1Ni1nY206cGE6c3NAdw==@a.example:8388/?plugin=obfs-local%3Bobfs%3Dtls%3Bobfs-host%3Dbing.com#n",
            "39bd5b5958ca714080b853926be54c0328ee1dbc3080478aef127cc5efcb18f0"},
        {"ss://Y2hhY2hhMjAtaWV0Zi1wb2x5MTMwNTpwQHNzQDEuMi4zLjQ6ODM4OA==#n",
            "a321b1f12202172fcd2cb6b76e46bc31aa425badeaf2ed0c7760bbd6372d66b1"},
        {"ss://2022-blake3-aes-256-gcm:AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE%3D%3A%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%"
            + "2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F8%3D@a.example:443#n",
            "dec7ca32420d9e86a71cf04760aa6d9afa749063382c862a9fe803430bbbb9fe"},
        {"ss://YWVzLTEyOC1nY206cA==@a.example:443?plugin=v2ray-plugin%3Btls%3Bhost%3Dh.example%3Bpath%3D%2Fw%3Bmux%3D4#n",
            "be638d3695c5f93c20d6f161b1e1d829c6b3343bd40765003151a6d6e99b9b95"},
        {"ss://YWVzLTEyOC1nY206cA==@a.example:443?plugin=v2ray-plugin%3Btls%3Bhost%3Dh.example%3BcertRaw%3DY2VydA==%3Bmux%3D0#n",
            "a5b2596f6267b95ca803df60d6d26627d308b570fc3f693a82000e5f77ddfdfd"},
        {"ss://YWVzLTEyOC1nY206cA==@a.example:443?plugin=shadow-tls%3Bhost%3Dh.example%3Bpassword%3Dq%5C%3B%5C%3D1%3Bversion%3D3"
            + "&fp=firefox#n",
            "5db22f06d5bf2a3691fd3b3240838793d48fe9c9ecbdde2546f44130807156d4"},
        {"ss://YWVzLTEyOC1nY206cA==@127.0.0.1:1?shadow-tls=eyJ2ZXJzaW9uIjogIjMiLCAiaG9zdCI6ICJoLmV4YW1wbGUiLCAicGFzc3dvcmQiOiAic"
            + "SIsICJhZGRyZXNzIjogImEuZXhhbXBsZSIsICJwb3J0IjogIjQ0MyJ9#n",
            "373cf92ada522a1b0bfbf1f5792cd83407c39a945e301f7c70b83d73610ae621"},
        {"ss://YWVzLTEyOC1nY206cA==@a.example:443?type=ws&security=tls&host=h.example&path=/w?ed=2048#n",
            "435b3f3940c9d446d3f24adfd3836f62d3b981c07026556d86e268fab227fc03"},
        {"hy2://p@a.example?obfs=gecko&obfs-password=o&obfs-min-packet-size=600&obfs-max-packet-size=1300#n",
            "a8e98b0f9896a8cecc8db0aae53491a9012401ebcb76eb08a17ae6cc9a8f8e7d"},
        {"hy2://p@a.example?fm=%7B%22udp%22%3A%20%5B%7B%22type%22%3A%20%22salamander%22%2C%20%22settings%22%3A%20%7B%22password%"
            + "22%3A%20%22o%22%2C%20%22packetSize%22%3A%20%7B%22from%22%3A%20700%2C%20%22to%22%3A%201300%7D%7D%7D%5D%7D#n",
            "4480a50ecbfe681e5e5e5b2f918448d9260e659e2a53c7b3a67e5d10670b9bdf"},
        {"hysteria2+realm://my%2Ftoken@r.example/my-cabin?auth=u:p&insecure=1&stun=s1.example:3478&stun=192.0.2.1:3478#n",
            "f8552edfde627ce0c737c6f13fb2291e4849491e780288a7d0056058d27873b1"},
        // The code of a home without an open port, as proxy_workbench/unblock/sharing/meeting.py writes it.
        {"hysteria2+realm://public@realm.hy2.io/h0123456789abcdef0123456789abcdef?sni=s.example&alpn=h3&pinSHA256=abababababababababababab"
            + "abababababababababababababababababababab&obfs=salamander&obfs-password=other-password&auth=guest-password"
            + "&stun=stun.cloudflare.com%3A3478&stun=stun.nextcloud.com%3A3478#n",
            "5beb033a6adf6bd9454ddc65e326adbec8292669875299fa4a3e99602a77e9e3"},
        {"hysteria2+realm+http://t@r.example/my-cabin?auth=p&sni=s.example&stun=s1.example:3478#n",
            "afcbdda06db12d523d6620b1ade63f7c231d22fa6ddc290783c459d26a71796a"},
        {"hy2://p@192.0.2.9?fm=%7B%22udp%22%3A%20%5B%7B%22type%22%3A%20%22realm%22%2C%20%22settings%22%3A%20%7B%22url%22%3A%20%2"
            + "2realm%2Bhttp%3A//t%40r.example%3A8080/my-cabin%22%2C%20%22stunServers%22%3A%20%5B%22s1.example%3A3478%22%5D%7D%7D%5D%"
            + "7D&sni=s.example#n",
            "fbec78dfd33c160d4ecf92509d2ea4806396285d2ba2ec4d79582313cf9b5263"},
        {"hy2://user:pa%20ss@a.example:443,5000-6000/?obfs=salamander&obfs-password=o&insecure=1&sni=s.example&hop-interval=30s&"
            + "upmbps=50&pinSHA256=AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB-AB#n",
            "523c0b3407fbb9c689c6422cb35708c67e2f208284905d1665870f16141bd309"},
        {"hysteria2://p@a.example?mport=2000-3000&obfs=none#n",
            "cd213409ab04de7d82692859985ebf14186b29af0b13fd92481c98170b0ce494"},
        {"hysteria2://p@a.example?fm=%7B%22udp%22%3A%20%5B%7B%22type%22%3A%20%22salamander%22%2C%20%22settings%22%3A%20%7B%22pas"
            + "sword%22%3A%20%22o%22%7D%7D%2C%20%7B%22type%22%3A%20%22udphop%22%2C%20%22settings%22%3A%20%7B%22mode%22%3A%20%22interv"
            + "alRemote%22%2C%20%22interval%22%3A%20%7B%22from%22%3A%2010%2C%20%22to%22%3A%2020%7D%2C%20%22remotePorts%22%3A%20%22200"
            + "0-3000%22%7D%7D%5D%7D#n",
            "7f30a9af406fbcd44180bbd15450c70ac5831699a65237a77a5a46ffaf277df8"},
        {"tuic://b831381d-6324-4d53-ad4f-8cda48b30811:p%3Aw@a.example:443?congestion_control=bbr&udp_relay_mode=quic&alpn=h3&all"
            + "ow_insecure=1&disable_sni=1&reduce_rtt=1#n",
            "2ff5b9cb735085b0641d1ff8142abeb277d8d58a28b97b72e5e7e72e9a046cab"},
        {"tuic://tok@a.example:443#n",
            "53e1f263f5e783e5b92198eb20b64c3ca7fb2aa3e5e94dd6a0735ccbe79c90ff"},
        {"tuic://b831381d-6324-4d53-ad4f-8cda48b30811:p@a.example:443?udp_over_stream=1&udp_over_stream_version=2&pcs=ababababab"
            + "ababababababababababababababababababababababababababab&vcn=c.example#n",
            "2f6b090d49906fa8ad05ddf903d6667d01eed3ddc26f6f7bf54aab01e00ee588"},
        {"wireguard://%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%2F%"
            + "2F%2F%2F%2F%2F%2F%2F8%3D@a.example:51820?publickey=/v7+/v7+/v7+/v7+/v7+/v7+/v7+/v7+/v7+/v7+/v4=&presharedkey=AwMDAwMDA"
            + "wMDAwMDAwMDAwMDAwMDAwMDAwMDAwMDAwM%3D&address=10.0.0.2/32,fd00::2/64&reserved=1,2,3&mtu=1280&keepalive=25&allowedips=0"
            + ".0.0.0/0,::/0&dns=1.1.1.1,home.lan#n",
            "6d13c95c3145980019c63a63a4077b3254376814a84a02c2f4d3d59328f4846d"},
        {"wg://a.example:1?privateKey=AQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQEBAQE=&publicKey=AgICAgICAgICAgICAgICAgICAgICAgICAgI"
            + "CAgICAgI=&ip=10.0.0.2&reserved=AQID&jc=4&jmin=40&jmax=70&s1=5&h1=1&h2=5-9&i1=%3Cb%200x01%3E#n",
            "601517fd1d3e03d2d097c8262b35cdfd07155fbca8acd542616d2c3563acf299"},
        {"anytls://p@a.example:8443?sni=s.example&insecure=1#n",
            "4e7843bb6d852aaa8faa0d35fcafe2a097955f3d16677ea0a10f1d0302ac2fb0"},
        {"anytls://p@a.example:8443?hpkp=abababababababababababababababababababababababababababababababab#n",
            "71a1148ee88fac1ed54d0775c2857f0a891d440bcb1646aecde23795e5c2e97f"},
    };

    private static void shadowTls() throws Exception {
        String suffix = "://u@a.example:443?security=shadowtls&sni=b.example&shadow-tls-password=outer%26secret&fp=firefox";
        for (String kind : new String[]{"trojan", "anytls", "vless", "vmess"}) {
            OpenNodes.Node node = one(kind + suffix);
            Map<String, Object> cover = Json.object(node.options.get("shadow-tls-opts"));
            expect("outer&secret".equals(cover.get("password")) && Long.valueOf(3).equals(cover.get("version")));
            expect(node.detail().contains("ShadowTLS") && !node.detail().contains("outer"));
            expect(node.closed() == kind.equals("vmess") && Verify.checked(node) == kind.equals("vmess"));
            expect(!Pairs.sealed(node.options, false) && Pairs.sealed(node.options, true) == kind.equals("vmess"));
            expect(one(kind + suffix + "&shadow-tls-version=1").options.containsKey("shadow-tls-opts"));
        }
        same(one("vless" + suffix).key, "1403aa7bb35ec16e4b5f2ce767bb07a02e10e16d0cddf265c0bc17096c690fb6");
        same(one("anytls" + suffix + "&disable-reuse=1").key, "23fb2f3bab2cfc0e73f581ba9598783411be6d4e4e6c61a8c10c20efb32bbb20");
        same(one("anytls://u@a.example?disable-reuse=0").key, one("anytls://u@a.example").key);
        OpenNodes.Node pinned = one("trojan" + suffix + "&pcs=" + PIN);
        expect(pinned.unverified() && !Verify.checked(pinned));
        same(one("trojan" + suffix + "&pcs=chrome").key, one("trojan" + suffix).key);
        OpenNodes.Node browser = one("trojan" + suffix.replace("&fp=firefox", "&utls=0&pcs=firefox"));
        expect(!browser.options.containsKey("fingerprint") && browser.unverified());
        same(browser.options.get("client-fingerprint"), "firefox");
        OpenNodes.Node own = one("vless" + suffix + "&encryption=mlkem768x25519plus.native.1rtt.AAECAwQFBgcICQoLDA0ODxAREhMUFRYXGBkaGxwdHh8");
        expect(own.closed() && Verify.checked(own) && Pairs.sealed(own.options, false));
        OpenNodes publicList = OpenNodes.EMPTY.add(OpenNodes.parse("vmess" + suffix + "\ntrojan" + suffix).ofStrangers());
        expect(publicList.nodes.size() == 1 && !Verify.checked(publicList.nodes.get(0)));
        expect(!Verify.checked(OpenNodes.restore(publicList.save()).nodes.get(0)));
        OpenNodes personal = publicList.add(OpenNodes.parse("vmess" + suffix));
        expect(Verify.checked(personal.nodes.get(0)));
        Map<String, Object> pair = new HashMap<>(one("trojan://p@exit.example:443").options);
        pair.put(Pairs.BEFORE, personal.nodes.get(0).options);
        OpenNodes.Import sharedExit = OpenNodes.own(Collections.singletonList(OpenNodes.Node.build(pair, "pair"))).ofStrangers();
        expect(Verify.checked(personal.add(sharedExit).nodes.get(1)));
        expect(!Verify.checked(publicList.add(sharedExit).nodes.get(1)));
        String vless = "vless" + suffix;
        OpenNodes.Import links = OpenNodes.parse(String.join("\n", vless, vless + "&shadow-tls-version=9",
            vless + "&pbk=" + KEY, vless + "&type=xhttp&alpn=h3", "vmess" + suffix + "&type=kcp",
            "trojan://u@a.example:443?security=shadowtls", "anytls://u@a.example?disable-reuse=bad",
            vless.replace("shadowtls", "tls"), vless + "&pcs=abcd"));
        expect(links.nodes.size() == 1 && links.skipped == 8);
        String base = "{\"type\":\"vless\",\"uuid\":\"u\",\"server\":\"a.example\",\"port\":443,\"tls\":true,";
        String shadow = "\"shadow-tls-opts\":{\"password\":\"p\"}}";
        OpenNodes.Import pool = OpenNodes.parse("{\"pwbpool\":2,\"nodes\":[" + base + shadow + ","
            + base + "\"shadow-tls-opts\":{\"version\":3}}," + base + "\"shadow-tls-opts\":true},"
            + base + "\"reality-opts\":{\"public-key\":\"abc\"}," + shadow + ","
            + base.replace("true", "false") + shadow + "]}");
        expect(pool.nodes.size() == 1 && pool.skipped == 4);
        same(Json.object(pool.nodes.get(0).options.get("shadow-tls-opts")).get("version"), 2L);
    }

    private static void desktop() {
        for (String[] pair : DESKTOP) {
            OpenNodes.Node node = one(pair[0]);
            if (!node.key.equals(pair[1])) throw new AssertionError(pair[0] + "\n" + ordered(node.options));
        }
        System.out.println("Links of the desktop OK, forms: " + DESKTOP.length);
    }

    private static Object ordered(Object value) {
        if (!(value instanceof Map)) return value;
        Map<Object, Object> result = new java.util.TreeMap<>();
        for (Map.Entry<?, ?> entry : ((Map<?, ?>) value).entrySet()) result.put(entry.getKey(), ordered(entry.getValue()));
        return result;
    }

    /** Fields of the expected text by name. The nested ones are already written in this order. */
    private static String sorted(String text) {
        List<String> parts = new ArrayList<>();
        int depth = 0, start = 1;
        for (int i = 1; i < text.length(); i++) {
            char c = text.charAt(i);
            if (depth == 0 && (c == ',' && text.startsWith(", ", i) && text.substring(i + 2).matches("(?s)[a-zA-Z0-9-]+=.*") || i == text.length() - 1)) {
                parts.add(text.substring(start, i));
                start = i + 2;
            }
            if (c == '{' || c == '[') depth++;
            if (c == '}' || c == ']') depth--;
        }
        Collections.sort(parts, (a, b) -> a.substring(0, a.indexOf('=')).compareTo(b.substring(0, b.indexOf('='))));
        return "{" + String.join(", ", parts) + "}";
    }

    private static void lists() throws Exception {
        String other = "trojan://Example-Key1@t.example:443#same", text = "\uFEFF# comment\r\n" + REALITY + "\r\n\r\n" + other + "\n"
            + other.replace("t.example", "u.example") + "\n" + other.replace("#same", "#again") + "\nssr://abc\nbroken\n";
        for (String input : new String[]{text, encode(text), encode(text).replaceAll("(.{40})", "$1\r\n"),
                Base64.getUrlEncoder().withoutPadding().encodeToString(text.getBytes(StandardCharsets.UTF_8))}) {
            OpenNodes.Import result = OpenNodes.parse(input);
            expect(result.nodes.size() == 3 && result.skipped == 2 && result.subscription == null);
            same(result.nodes.get(2).name, "same (2)");
        }
        refuse("nothing_recognized", () -> OpenNodes.parse(" \n"));
        refuse("nothing_recognized", () -> OpenNodes.parse("hello world"));
        refuse("nothing_recognized", () -> OpenNodes.parse(encode("hello world")));
        refuse("nothing_recognized", () -> OpenNodes.parse("ssr://abc\nhttps://example.com"));
        refuse("unsupported_format", () -> OpenNodes.parse("port: 7890\nproxies:\n  - {name: a, type: ss}\n"));
        refuse("unsupported_format", () -> OpenNodes.parse("{\"outbounds\":[]}"));
        String second = "\n[Peer]\nPublicKey = " + KEY + "\nEndpoint = w.example:1\nPersistentKeepalive = off\n";
        OpenNodes.Import peers = OpenNodes.parse(CONF + second + "\n[Peer]\nPublicKey = " + KEY + "\n");
        expect(peers.nodes.size() == 2 && peers.nodes.get(1).options.get("server").equals("w.example")
            && peers.nodes.get(1).options.get("private-key").equals(peers.nodes.get(0).options.get("private-key"))
            && !peers.nodes.get(1).options.containsKey("persistent-keepalive"));
        refuse("invalid_server", () -> OpenNodes.parse("[Interface]\nPrivateKey = x\n[Peer]\n"));
        refuse("invalid_credentials", () -> OpenNodes.parse(CONF.replace("eCtXsJZ27", "eCt")));
        refuse("invalid_file", () -> OpenNodes.parse("[Interface]\nPrivateKey\n[Peer]\n"));
        refuse("too_large", () -> OpenNodes.parse(new String(new char[OpenNodes.MAX_BYTES + 1]).replace('\0', 'a')));
        StringBuilder many = new StringBuilder();
        for (int i = 1; i <= OpenNodes.MAX_NODES + 7; i++) many.append("trojan://x@t.example:").append(i).append('\n');
        OpenNodes.Import large = OpenNodes.parse(many.toString());
        expect(large.nodes.size() == OpenNodes.MAX_NODES && large.skipped == 0 && large.over() == 7);

        same(OpenNodes.subscription(" https://sub.example/a?b=c\n"), "https://sub.example/a?b=c");
        same(OpenNodes.subscription("https://sub.example/a#Мой%20VPN"), "https://sub.example/a"); // other clients show this name
        same(OpenNodes.subscription("https://sub.example:8443/a"), "https://sub.example:8443/a");
        for (String bad : new String[]{"http://sub.example/a", "https://user:x@sub.example/a", "https://sub.example",
                "https://sub.example/a\nhttps://sub.example/b", REALITY, "https:// x/",
                "https://evil.com\u202emoc.elgoog/sub", "https://sub.example/a\u202e", "https://sub.example/a\u0007",
                "https://bad host/a", "https://sub.example:99999/a"}) expect(OpenNodes.subscription(bad) == null);
        System.out.println("Open lists OK");
    }

    private static void transfer() throws Exception {
        String entry = "{\"name\":\"Дом\",\"type\":\"vless\",\"server\":\"A.example\",\"port\":443,\"uuid\":\"" + ID + "\",\"tls\":true,"
            + "\"reality-opts\":{\"public-key\":\"pk\",\"short-id\":\"\"},\"smux\":null}";
        String pool = "{\"pwbpool\":2,\"nodes\":[" + entry + ",{\"type\":\"ssh\",\"server\":\"a.example\",\"port\":22}," + entry + "],"
            + "\"subscription\":\"https://sub.example/x\"}";
        OpenNodes.Import result = OpenNodes.parse(pool);
        expect(result.nodes.size() == 1 && result.skipped == 1 && result.subscription.equals("https://sub.example/x"));
        // The desktop lists the positions of nodes that it took from public lists. The review warns about them.
        expect(result.strangers.isEmpty() && OpenNodes.parse(pool.replace("\"nodes\"", "\"public\":[0,2],\"nodes\"")).strangers.size() == 1);
        refuse("invalid_json", () -> OpenNodes.parse(pool.replace("\"nodes\"", "\"public\":[\"0\"],\"nodes\"")));
        // Node('...').key of proxy_workbench/unblock/nodes/model.py for the same options.
        same(result.nodes.get(0).key, "1bfa442d13eaec013c8095447d0c8abc3f86d43fb3df36ebb2f1d860ee137355");
        OpenNodes state = OpenNodes.EMPTY.add(result);
        OpenNodes.Import again = OpenNodes.parse(state.export());
        expect(again.nodes.get(0).key.equals(result.nodes.get(0).key) && again.nodes.get(0).name.equals("Дом"));
        same(OpenNodes.parse(OpenNodes.EMPTY.add(OpenNodes.parse(CONF)).export()).nodes.get(0).key, one(CONF).key);

        String node = "\"type\":\"vless\",\"server\":\"a.example\",\"port\":443,\"uuid\":\"x\"";
        for (String bad : new String[]{node + ",\"dialer-proxy\":\"DIRECT\"", node + ",\"private-key\":\"/data/key\"",
                node + ",\"xhttp-opts\":{\"download-settings\":{\"private-key\":\"/data/key\"}}",
                node + ",\"xhttp-opts\":{\"download-settings\":{\"Certificate\":\"/etc/hosts\"}}",
                node + ",\"xhttp-opts\":{\"download-settings\":{\"private_key\":\"/dev/zero\"}}",
                node + ",\"xhttp-opts\":{\"Download-Settings\":{\"Server\":\"192.168.1.1\",\"Port\":80,\"TLS\":false}}",
                node + ",\"xhttp-opts\":{\"download_settings\":{\"server\":\"127.0.0.1\"}}",
                node + ",\"xhttp-opts\":{\"download-settings\":{\"server\":\"evil.com\\u202e\\n\"}}",
                node + ",\"flow\":\"a\\u0000\"",
                node + ",\"flow\":\"\\u0080\"", node + ",\"flow\":\"\\ud83c\"", node + ",\"ws-opts\":{\"headers\":{\"X\\ufeff\":\"a\"}}",
                node + ",\"ws-opts\":{\"a\":{\"b\":{\"c\":{\"d\":{\"e\":1}}}}}", node.replace("443", "70000"),
                node.replace("443", "true"), node.replace("vless", "direct"), node.replace("a.example", "a b")})
            refuse("nothing_recognized", () -> OpenNodes.parse("{\"pwbpool\":2,\"nodes\":[{" + bad + "}]}"));
        // Valid mixed-case HTTP headers remain allowed, and download-settings.server is canonicalized.
        OpenNodes.Import ws = OpenNodes.parse("{\"pwbpool\":2,\"nodes\":[{" + node
            + ",\"ws-opts\":{\"headers\":{\"Host\":\"cdn.example\"}},\"xhttp-opts\":{\"download-settings\":{\"server\":\"DL.Example\"}}}]}");
        expect(ws.nodes.size() == 1 && ws.nodes.get(0).detail().contains("dl.example"));
        for (String bad : new String[]{"{\"pwbpool\":2", "{\"pwbpool\":2,\"pwbpool\":2,\"nodes\":[]}", "{\"pwbpool\":2,\"nodes\":{}}",
                "{\"pwbpool\":2,\"nodes\":[1.5]}", "{\"pwbpool\":2,\"nodes\":[]} x", "{\"pwbpool\":02,\"nodes\":[]}",
                "{\"pwbpool\":2,\"nodes\":[\"\\x\"]}", "{\"pwbpool\":2,\"nodes\":" + new String(new char[40]).replace('\0', '[')})
            refuse("invalid_json", () -> OpenNodes.parse(bad));
        refuse("unsupported_format", () -> OpenNodes.parse("{\"pwbpool\":3,\"nodes\":[]}"));
        refuse("unsupported_field", () -> OpenNodes.parse("{\"pwbpool\":2,\"nodes\":[{" + node + "}],\"rules\":[]}"));
        refuse("invalid_link", () -> OpenNodes.parse("{\"pwbpool\":2,\"nodes\":[{" + node + "}],\"subscription\":\"http://a.example/\"}"));
        System.out.println("Pool v2 OK");
    }

    /** Sites that never use a server. */
    private static void sitesPast(OpenNodes state) throws Exception {
        expect(state.direct.isEmpty() && !state.save().contains("\"direct\"") && !body(state.request(false, Collections.emptyList())).contains("Direct"));
        OpenNodes both = state.details("mail.bank.example mine.example", "https://bank.example/login\nshop.example", "org.bank.app");
        same(both.sites + " " + both.direct, "[mail.bank.example, mine.example] [bank.example, shop.example]");
        expect(both.past("bank.example") && both.past("www.bank.example") && !both.past("mail.bank.example") && !both.past("notbank.example") && !both.past("mine.example"));
        // Every other change leaves the list alone, and an old file without it still opens.
        for (OpenNodes same : new OpenNodes[]{OpenNodes.restore(both.save()), both.rules(false, true), both.withoutNodes(), both.choose(OpenNodes.Mode.AUTO, null),
                both.hide(true).hide(false), both.details("one.example", ""), both.only(node -> node.name.equals("a")), both.add(OpenNodes.parse("trojan://x@n.example:1"))})
            same(same.direct, "[bank.example, shop.example]");
        expect(OpenNodes.restore(state.save()).direct.isEmpty());
        // A site belongs to the list where it was written last.
        OpenNodes moved = both.details("mail.bank.example\nmine.example", "bank.example\nmine.example", "");
        same(moved.sites + " " + moved.direct, "[mail.bank.example] [bank.example, mine.example]");
        moved = moved.details("mail.bank.example\nmine.example", "bank.example\nmine.example", "");
        same(moved.sites + " " + moved.direct, "[mail.bank.example, mine.example] [bank.example]");
        for (String bad : new String[]{"localhost", "1.2.3.4", "a_b.example", "exa mple"}) refuse("invalid_site", () -> state.details("", bad, ""));
        expect(body(both.request(false, Collections.emptyList())).contains("\"Direct\":[\"bank.example\",\"shop.example\"]"));
        // The switch for ads survives the other changes, is off in an old file and has nothing to do with the check of a server.
        OpenNodes calm = both.blockAds(true);
        expect(!both.ads && calm.ads && calm.direct.size() == 2 && !calm.blockAds(false).ads);
        for (OpenNodes same : new OpenNodes[]{OpenNodes.restore(calm.save()), calm.rules(false, true), calm.withoutNodes(), calm.choose(OpenNodes.Mode.AUTO, null), calm.hide(true),
                calm.details("one.example", ""), calm.only(node -> node.name.equals("a")), calm.add(OpenNodes.parse("trojan://x@n.example:1"))}) expect(same.ads);
        expect(!OpenNodes.restore(both.save()).ads && body(calm.request(false, Collections.emptyList())).contains("\"BlockAds\":true")
            && !body(calm.request(true, Collections.emptyList())).contains("BlockAds") && !body(both.request(false, Collections.emptyList())).contains("BlockAds"));
        // "Always hide my address" is stronger than the list, which waits.
        OpenNodes hidden = both.hide(true);
        expect(!hidden.past("bank.example") && !body(hidden.request(false, Collections.emptyList())).contains("Direct") && hidden.direct.size() == 2);
    }

    private static void apps(OpenNodes state) throws Exception {
        String old = "{\"pwbpool\":2,\"nodes\":[],\"own\":[],\"mode\":\"ALONE\",\"picked\":null,\"everything\":true,"
            + "\"hide\":false,\"quic\":false,\"sites\":[],\"outside\":\"org.bank.app\",\"strangers\":[]}";
        OpenNodes earlier = OpenNodes.restore(old);
        expect(!earlier.only && earlier.inside.isEmpty() && earlier.packages().equals("org.bank.app"));
        same(earlier.save(), old);
        same(OpenNodes.EMPTY.apps(false, "org.bank.app").save(), old);

        String outside = "org.bank.app,org.shop.app", inside = "org.mail.app,org.chat.app";
        OpenNodes chosen = state.apps(false, outside).apps(true, inside);
        expect(chosen.only && chosen.packages().equals(inside) && chosen.save().contains("\"only\":true"));
        expect(!chosen.export().contains("org.mail.app") && !chosen.export().contains("org.bank.app"));
        OpenNodes except = OpenNodes.restore(chosen.apps(false, outside).save());
        expect(!except.only && except.packages().equals(outside) && except.inside.equals(inside));
        expect(!except.save().contains("\"only\"") && except.save().contains("\"inside\""));
        expect(except.apps(true, "org.other.app").outside.equals(outside));
        expect(chosen.apps(false, "").inside.equals(inside));
        OpenNodes.Import more = OpenNodes.parse("trojan://x@n.example:1");
        for (OpenNodes both : new OpenNodes[]{chosen, except}) {
            for (OpenNodes next : new OpenNodes[]{OpenNodes.restore(both.save()), both.through(OpenNodes.TOR), both.choose(OpenNodes.Mode.AUTO, null),
                    both.only(node -> node.name.equals("a")), both.remove(both.picked), both.without(both.nodes.get(0)), both.withoutNodes(),
                    both.add(more), both.subscribe(more, "https://sub.example/y"), both.rules(false, true), both.hide(true), both.blockAds(true),
                    both.details("one.example", outside), both.details("one.example", "two.example", outside)}) {
                expect(next.only == both.only && next.inside.equals(inside) && next.outside.equals(outside));
                same(next.packages(), both.packages());
            }
        }
        List<String> many = new ArrayList<>();
        for (int i = 0; i < VpnRequest.APART; i++) many.add("org.example.n" + i);
        String full = String.join(",", many);
        OpenNodes maximum = OpenNodes.restore(state.apps(false, full).apps(true, full).save());
        expect(maximum.inside.equals(full) && maximum.outside.equals(full));
        for (boolean only : new boolean[]{true, false}) refuse("too_large", () -> state.apps(only, full + ",org.one.more"));
    }

    private static void choices() throws Exception {
        String a = "trojan://x@a.example:1#a", b = "trojan://x@b.example:1#b", c = "trojan://x@c.example:1#c";
        expect(OpenNodes.EMPTY.mode == OpenNodes.Mode.ALONE && OpenNodes.EMPTY.nodes.isEmpty());
        refuse("no_nodes", () -> OpenNodes.EMPTY.choose(OpenNodes.Mode.AUTO, null));
        String address = "https://sub.example/x";
        OpenNodes state = OpenNodes.EMPTY.subscribe(OpenNodes.parse(a + "\n" + b), address);
        expect(state.mode == OpenNodes.Mode.AUTO && state.everything && !state.hide && !state.quic && state.subscription.equals(address));
        String key = state.nodes.get(1).key;
        refuse("no_nodes", () -> state.choose(OpenNodes.Mode.PICKED, "other"));
        OpenNodes picked = state.choose(OpenNodes.Mode.PICKED, key).rules(true, false).details(
            "https://One.Example/path, *.two.example\n.two.example;three.example.", "org.bank.app");
        expect(picked.index() == 1 && picked.everything && picked.outside.equals("org.bank.app"));
        same(picked.sites, "[one.example, two.example, three.example]");
        for (String bad : new String[]{"localhost", "1.2.3.4", "a_b.example", "a..b", "exa mple"})
            refuse(bad.equals("a..b") ? "invalid_server" : "invalid_site", () -> state.details(bad, ""));
        sitesPast(state.choose(OpenNodes.Mode.PICKED, key));
        apps(picked);
        // A refreshed list keeps the choice only while the same server and account remain.
        OpenNodes kept = picked.subscribe(OpenNodes.parse(c + "\n" + b.replace("#b", "#renamed")), address);
        expect(kept.mode == OpenNodes.Mode.PICKED && kept.index() == 1 && kept.nodes.get(1).name.equals("renamed") && kept.nodes.size() == 2);
        OpenNodes lost = picked.subscribe(OpenNodes.parse(c), address);
        expect(lost.mode == OpenNodes.Mode.AUTO && lost.picked == null && lost.everything && lost.sites.size() == 3);
        // A link added by hand survives every refresh.
        OpenNodes both = OpenNodes.restore(picked.add(OpenNodes.parse(c)).save());
        expect(both.nodes.size() == 3 && picked.nodes.size() == 2 && both.index() == 1);
        OpenNodes refreshed = both.subscribe(OpenNodes.parse(a), address + "2");
        expect(refreshed.nodes.size() == 2 && refreshed.nodes.get(0).name.equals("c") && refreshed.nodes.get(1).name.equals("a")
            && refreshed.subscription.equals(address + "2"));
        // Only what the person wants of the list, with everything else as it was.
        OpenNodes some = both.only(node -> !node.name.equals("a"));
        expect(some.nodes.size() == 2 && some.mode == OpenNodes.Mode.PICKED && some.picked.equals(key) && some.subscription.equals(address));
        expect(both.only(node -> node.name.equals("a")).mode == OpenNodes.Mode.AUTO && both.only(node -> false).nodes.isEmpty());
        // "Always hide my address" needs all sites on the server, and gives way when only the blocked ones go there.
        OpenNodes hidden = state.rules(false, true).hide(true);
        expect(hidden.everything && hidden.hide && hidden.quic && !hidden.rules(false, true).hide && hidden.rules(true, false).hide);
        expect(OpenNodes.restore(hidden.save()).hide && !hidden.hide(false).hide && hidden.hide(false).everything);
        expect(state.choose(OpenNodes.Mode.ALONE, null).hide(true).mode == OpenNodes.Mode.AUTO && OpenNodes.EMPTY.hide(true).mode == OpenNodes.Mode.ALONE);
        String test = state.rules(false, false).save().replace("\"hide\":false,", "");
        expect(!test.contains("hide") && OpenNodes.restore(test).everything && !OpenNodes.restore(test).hide);
        OpenNodes alone = picked.choose(OpenNodes.Mode.ALONE, key);
        expect(alone.picked == null && alone.add(OpenNodes.parse(c)).mode == OpenNodes.Mode.ALONE);
        expect(alone.withoutNodes().nodes.isEmpty() && alone.withoutNodes().everything && alone.withoutNodes().subscription == null);

        for (OpenNodes one : new OpenNodes[]{OpenNodes.EMPTY, picked, lost, with(REALITY + "\n" + CONF.replace("\n\n", "\n"))}) {
            OpenNodes copy = OpenNodes.restore(one.save());
            same(copy.save(), one.save());
            expect(copy.mode == one.mode && copy.index() == one.index() && copy.nodes.size() == one.nodes.size());
            expect(one.save().chars().allMatch(value -> value >= 32 && value < 127));
        }
        // More than the store and the engine accept must fail before the old file is replaced.
        String wide = new String(new char[8000]).replace('\0', 'я');
        StringBuilder heavy = new StringBuilder();
        for (int i = 1; i <= 70; i++) heavy.append("trojan://").append(wide).append(i).append("@a.example:1\n");
        OpenNodes large = with(heavy.toString());
        expect(large.nodes.size() == 70);
        refuse("too_large", large::save);
        for (String broken : new String[]{"", "{}", picked.save().replace("PICKED", "OTHER"), picked.save().replace(key, "0")}) {
            try {
                OpenNodes.restore(broken);
                throw new AssertionError("Damaged state accepted");
            } catch (RuntimeException expected) { }
        }
        System.out.println("Open choices OK");
    }

    /** The kinds that have no link, or none with all of these fields. */
    private static final String NEWEST = "{\"pwbpool\":2,\"nodes\":[{\"type\":\"openvpn\",\"server\":\"o.example\",\"port\":1194,\"proto\":\"udp\",\"ca\":\"-----BEGIN CERTIFICATE-----\\nMIIBQTCB56ADAgECAhQpsMKVuBdracj4veFYQT2kuy49JDAKBggqhkjOPQQDAjAV\\nMRMwEQYDVQQDDApFeGFtcGxlIENBMCAXDTI1MTEyODAzNTIyMVoYDzIwOTgwMzEw\\nMDM1MjIxWjAVMRMwEQYDVQQDDApFeGFtcGxlIENBMFkwEwYHKoZIzj0CAQYIKoZI\\nzj0DAQcDQgAEo+kWX3CRG3cv1nzcH8MNqA3hjdauIcYvOG7tGC4XxHOmF99kdd8f\\n2qoFPHmoRzqfdzgWgH7bzQ7p1gl7TFw7a6MTMBEwDwYDVR0TAQH/BAUwAwEB/zAK\\nBggqhkjOPQQDAgNJADBGAiEAyzeM9lStuu8INpw507tqoBC6aVYP6RyyrHgcUvD8\\nD/MCIQD4wRb6RKakRVZ6jeCVaq8oRforAmkabUX4JToVi/0N4Q==\\n-----END CERTIFICATE-----\",\"username\":\"bob\",\"password\":\"word\",\"udp\":true},{\"type\":\"trusttunnel\",\"server\":\"u.example\",\"port\":443,\"username\":\"bob\",\"password\":\"word\",\"sni\":\"s.example\",\"health-check\":true,\"udp\":true},{\"type\":\"shadowquic\",\"server\":\"q.example\",\"port\":443,\"username\":\"bob\",\"password\":\"word\",\"sni\":\"s.example\",\"quic-versions\":[\"v1\"]},{\"type\":\"sudoku\",\"server\":\"d.example\",\"port\":443,\"key\":\"b831381d-6324-4d53-ad4f-8cda48b30811\",\"padding-rate\":\"0.05\",\"table-type\":\"prefer_ascii\",\"enable-pure-downlink\":false,\"httpmask\":{\"disable\":true},\"udp\":true}]}";

    private static String body(byte[] frame) {
        ByteBuffer data = ByteBuffer.wrap(frame);
        expect(data.getInt() == frame.length - 4);
        return new String(frame, 4, frame.length - 4, StandardCharsets.US_ASCII);
    }

    private static void engine() throws Exception {
        String all = String.join("\n", REALITY, "vmess://" + ID + "@v.example:443?security=tls&type=ws&path=/x&sni=s.example",
            "trojan://Example-Key1@t.example:443?type=grpc&serviceName=svc", "ss://" + encode("aes-256-gcm:pa:ss") + "@s.example:8388",
            "hy2://letmein@h.example:443,5000-6000?obfs=salamander&obfs-password=g&insecure=1",
            "tuic://" + ID + ":pass@t.example:443?congestion_control=bbr&alpn=h3", "anytls://pw@a.example:8443?sni=x.example");
        OpenNodes state = with(all).add(OpenNodes.parse(CONF)).add(OpenNodes.parse("socks5://bob:word@p.example:1080\nhttp://bob:word@p.example:8080"))
            .add(OpenNodes.parse(NEWEST)).rules(false, false).details("Mine.example", "");
        String request = body(state.choose(OpenNodes.Mode.PICKED, state.nodes.get(7).key)
            .request(false, Arrays.asList("192.168.1.1", "2001:db8::53")));
        // engine/policy_test.go feeds this exact text to the core.
        Path source = Paths.get("engine/policy_test.go");
        if (Files.exists(source)) {
            Matcher golden = Pattern.compile("const phoneRequest = `([^`]+)`").matcher(new String(Files.readAllBytes(source), StandardCharsets.UTF_8));
            expect(golden.find());
            same(request, golden.group(1));
            String tables = new String(Files.readAllBytes(Paths.get("engine/policy.go")), StandardCharsets.UTF_8);
            Matcher line = Pattern.compile("\"(vless|vmess|trojan|ss|hysteria2|tuic|wireguard|anytls|openvpn|trusttunnel|shadowquic|sudoku|socks5|http)\": +(common|dialed)Fields((?:[^,]|,(?!\n))*),\n").matcher(tables);
            int kinds = 0;
            for (; line.find(); kinds++) {
                Map<String, Object> fields = new HashMap<>();
                String text = line.group(3).replace("tlsFields", constant(tables, "tlsFields"))
                    .replace("transportFields", constant(tables, "transportFields")).replaceAll("[\"+\\s]+", " ");
                for (String field : (constant(tables, "dialedFields") + (line.group(2).equals("common") ? " smux" : "") + text).replace("\"", " ").trim().split(" +")) fields.put(field, 1);
                same(new java.util.TreeSet<>(OpenNodes.FIELDS.get(line.group(1))), new java.util.TreeSet<>(fields.keySet()));
            }
            same(kinds, OpenNodes.FIELDS.size());
        }
        expect(request.contains("\"Pick\":7,\"Everything\":false,\"BlockQUIC\":true,\"Domains\":[\"mine.example\"]"));
        expect(body(state.request(false, Collections.emptyList())).contains("\"Pick\":-1,"));
        expect(body(state.choose(OpenNodes.Mode.PICKED, state.nodes.get(7).key).request(true, Collections.emptyList())).contains("\"Pick\":-1,"));
        expect(body(state.choose(OpenNodes.Mode.ALONE, null).request(false, Collections.emptyList())).startsWith("{\"Nodes\":[],"));

        OpenNodes.Report report = new OpenNodes.Report("{\"now\":2,\"rows\":[[0,-1],[1,0],[2,120],[5,90]]}");
        expect(report.now == 2 && report.alive() == 2 && report.delays.get(0) == -1 && report.delays.get(3) == null);
        expect(report.exit == null);
        // What sites see. The core says whether it is the phone itself, and never what the phone's own address is.
        Exit seen = new OpenNodes.Report("{\"now\":0,\"rows\":[],\"exit\":{\"ip\":\"203.0.113.5\",\"country\":\"NL\"}}").exit;
        expect(seen.country.equals("NL") && seen.address.equals("203.0.113.5") && seen.hidden == null);
        expect(new OpenNodes.Report("{\"now\":0,\"rows\":[],\"exit\":{\"ip\":\"2001:db8::1\",\"country\":\"T1\",\"own\":false}}").exit.country == null);
        expect(!new OpenNodes.Report("{\"now\":0,\"rows\":[],\"exit\":{\"ip\":\"203.0.113.5\",\"own\":true}}").exit.hidden);
        refuse("invalid_json", () -> new OpenNodes.Report("{\"now\":0,\"rows\":[],\"exit\":{\"ip\":\"page\"}}"));
        expect(new OpenNodes.Report("{\"now\":-1,\"rows\":null}").delays.isEmpty());
        System.out.println("Engine request OK");
    }

    /** Nodes of strangers are a reserve. They keep their mark through every change of the list. */
    private static void strangers() throws Exception {
        OpenNodes mine = with("trojan://x@a.example:1#a\ntrojan://x@b.example:1#b");
        OpenNodes.Import found = OpenNodes.parse("trojan://x@b.example:1#b\ntrojan://x@c.example:1#c").ofStrangers();
        OpenNodes both = OpenNodes.restore(mine.add(found).save());
        String c = both.nodes.get(2).key;
        same(both.strangers, Collections.singleton(c)); // the person already trusts b
        expect(body(both.request(false, Collections.emptyList())).contains("\"Spare\":[2]"));
        expect(!body(both.choose(OpenNodes.Mode.PICKED, c).request(false, Collections.emptyList())).contains("Spare"));
        expect(body(both.request(false, Collections.emptyList(), both.nodes.get(1).key, "IR", true)).matches("(?s).*\"Prefer\":2,.*\"SilentDNS\":true,.*"));
        expect(!body(both.request(false, Collections.emptyList(), "gone", "IR", false)).matches("(?s).*(Prefer|SilentDNS).*"));
        expect(new OpenNodes.Report("{\"now\":0,\"rows\":null,\"silent\":true}").silentDns && !new OpenNodes.Report("{\"now\":0,\"rows\":null}").silentDns);
        expect(both.add(OpenNodes.parse("trojan://x@c.example:1#c")).strangers.isEmpty()); // now it is their own
        // Whoever gets the key of a stranger from this phone is warned as well.
        same(OpenNodes.parse(both.export(new java.util.HashSet<>(Arrays.asList(both.nodes.get(1).key, c)))).strangers, Collections.singleton(c));
        expect(!both.export(Collections.singleton(both.nodes.get(0).key)).contains("public"));
        OpenNodes less = both.choose(OpenNodes.Mode.PICKED, c).remove(c);
        expect(less.nodes.size() == 2 && less.strangers.isEmpty() && less.mode == OpenNodes.Mode.AUTO);
        expect(less.remove(less.nodes.get(0).key).remove(less.nodes.get(1).key).nodes.isEmpty());
        // Only the chosen keys leave the phone, and never the address of a subscription.
        OpenNodes list = mine.subscribe(OpenNodes.parse("trojan://y@d.example:1#d"), "https://sub.example/secret");
        String one = list.export(Collections.singleton(list.nodes.get(0).key));
        expect(OpenNodes.parse(one).nodes.size() == 1 && !one.contains("secret") && !one.contains("subscription"));
        refuse("no_nodes", () -> list.export(Collections.emptySet()));
        System.out.println("Strangers OK");
    }

    /** The provider and the neighbours read along without encryption, and a list must not point the phone at the home network. */
    private static void closedOnly() throws Exception {
        String id = "b831381d-6324-4d53-ad4f-8cda48b30811";
        String[] refused = {"vless://" + id + "@a.example:80?type=ws&security=none#x", "ss://bm9uZTpwYXNz@a.example:8388#x",
            "vless://" + id + "@192.168.1.7:443?security=tls&sni=a.example#x", "trojan://x@router.lan:443#x", "trojan://x@localhost:443#x",
            "trojan://x@127.0.0.1:443#x", "trojan://x@[::1]:443#x", "trojan://x@[fd00::7]:443#x", "trojan://x@198.18.0.2:443#x", "trojan://x@[::ffff:a00:1]:443#x"};
        for (String link : refused) {
            expect(!one(link).closed());
            refuse("nothing_recognized", () -> OpenNodes.parse(link).ofStrangers());
            expect(with(link).strangers.isEmpty() && with(link).nodes.size() == 1); // the person's own one is not touched
            expect(OpenNodes.strangers(Collections.singletonList(one(link))).nodes.isEmpty());
        }
        for (String link : new String[]{"vless://" + id + "@a.example:443?security=tls#x", "trojan://x@9.9.9.9:443#x", "trojan://x@[2001:4860::7]:443#x",
            "ss://YWVzLTI1Ni1nY206cGFzcw@a.example:8388#x", "hysteria2://x@a.example:443#x"}) expect(one(link).closed());
        java.util.Map<String, Object> xhttp = new java.util.LinkedHashMap<>(one("vless://" + id + "@a.example:443?security=tls&type=xhttp&path=/x#x").outbound());
        for (String second : new String[]{"{\"server\":\"192.168.1.1\"}", "{\"server\":\"b.example\",\"tls\":false}",
                "{\"server\":\"[::ffff:192.168.1.1]\"}", "{\"server\":\"b.example\",\"tls\":\"false\"}"}) {
            xhttp.put("xhttp-opts", Collections.singletonMap("download-settings", Json.read(second)));
            expect(!OpenNodes.Node.build(xhttp, "x").closed()); // the answers would come back that way
        }
        // A pool file can supply fields that a share link normalises. Reject the public entry only.
        for (String fields : new String[]{
                "\"type\":\"tuic\",\"token\":\"x\",\"ip\":\"192.168.1.1\"",
                "\"type\":\"tuic\",\"token\":\"x\",\"ip\":\"[fd00::7]\"",
                "\"type\":\"hysteria2\",\"realm-opts\":{\"server-url\":\"http://192.168.1.1/\"}",
                "\"type\":\"hysteria2\",\"realm-opts\":{\"enable\":true,\"server-url\":\"https://meet.example/\",\"stun-servers\":[\"127.0.0.1:3478\"]}",
                "\"type\":\"vmess\",\"uuid\":\"x\",\"cipher\":\"NONE\"",
                "\"type\":\"vmess\",\"uuid\":\"x\",\"cipher\":\"Zero\"",
                "\"type\":\"ss\",\"password\":\"x\",\"cipher\":\"PLAIN\"",
                "\"type\":\"openvpn\",\"ca\":\"x\",\"username\":\"x\"",
                "\"type\":\"vless\",\"uuid\":\"x\",\"encryption\":\"NONE\""}) {
            String file = "{\"pwbpool\":2,\"nodes\":[{\"server\":\"vpn.example\",\"port\":443," + fields + "}]}";
            expect(OpenNodes.parse(file).nodes.size() == 1);
            refuse("nothing_recognized", () -> OpenNodes.parse(file.replace("\"nodes\":", "\"public\":[0],\"nodes\":")));
        }
        expect(one("trojan://x@[2001:4860:0:0:0:0:0:7]:443#x").place().equals(one("trojan://y@[2001:4860::7]:8443#y").place()));
        expect(!one("trojan://x@[64:ff9b::c0a8:101]:443#x").closed());
        expect(one("trojan://x@[64:ff9b::909:909]:443#x").closed());
        // An earlier version has saved one. It goes, and with nothing else left there is no server at all, never an open one.
        OpenNodes old = with(refused[0] + "\ntrojan://x@b.example:1#b");
        String text = old.choose(OpenNodes.Mode.PICKED, old.nodes.get(0).key).save().replace("\"strangers\":[]", "\"strangers\":[\"" + old.nodes.get(0).key + "\"]");
        OpenNodes now = OpenNodes.restore(text);
        expect(now.nodes.size() == 1 && now.nodes.get(0).name.equals("b") && now.mode == OpenNodes.Mode.AUTO);
        expect(OpenNodes.restore(old.save()).nodes.size() == 2);
        // The same in a file of another person.
        expect(OpenNodes.parse("{\"pwbpool\":2,\"nodes\":[" + Json.text(old.nodes.get(0).outbound()) + "," + Json.text(old.nodes.get(1).outbound()) + "],\"public\":[0,1]}").nodes.size() == 1);
        System.out.println("Servers without protection OK");
    }

    private static String constant(String source, String name) {
        Matcher value = Pattern.compile(name + "\\s*= (\"[^\"]*\")").matcher(source);
        expect(value.find());
        return value.group(1);
    }

    /** The core downloads, see TestLookProcess. Here is what the app does with the result. */
    private static void subscription() throws Exception {
        List<String> asked = new ArrayList<>();
        Updates.Source server = new Updates.Source() {
            @Override public String redirect(String address) { throw new AssertionError(); }
            @Override public void download(String address, long limit, java.io.OutputStream target) throws IOException {
                asked.add(address);
                expect(limit == OpenNodes.MAX_BYTES);
                if (address.endsWith("/offline")) throw new IOException("https://sub.example/secret");
                if (address.endsWith("/other")) throw new OpenNodes.Failure("subscription_refused");
                target.write(address.endsWith("/binary") ? new byte[]{(byte) 0xff, 1} : encode(REALITY).getBytes(StandardCharsets.US_ASCII));
            }
        };
        same(OpenNodes.fetch("https://sub.example/list#Work", server).nodes.get(0).key, one(REALITY).key);
        same(asked, "[https://sub.example/list]"); // the name after # stays on the phone
        String[][] cases = {{"offline", "subscription_unreachable"}, {"binary", "invalid_text"}, {"other", "subscription_refused"}};
        for (String[] pair : cases) refuse(pair[1], () -> OpenNodes.fetch("https://sub.example/" + pair[0], server));
        int before = asked.size();
        refuse("invalid_link", () -> OpenNodes.fetch("http://sub.example/list", server));
        expect(asked.size() == before);
        System.out.println("Subscription OK");
    }

    /** One line of an open list must not hold the phone for hours. Nothing can interrupt an expression at work. */
    private static void hostile() throws Exception {
        String[] texts = {repeat("=", 1 << 19) + "A", repeat("ss://" + repeat("=", 60_000) + "A\n", 17),
            repeat("vless://b831381d-6324-4d53-ad4f-8cda48b30811@b:1?type=ws&path=" + repeat("%3F", 20_000) + "A%26ed%3D5\n", 17),
            repeat("ss://YTpi@b:1?type=ws&path=" + repeat("%3F", 20_000) + "A%26ed%3D5\n", 17), repeat("#", 1 << 19) + " x"};
        Thread work = new Thread(() -> {
            for (String text : texts) Incoming.of(text);
            Incoming.inside("vless://" + repeat(")", 1 << 19) + "x");
        });
        work.setDaemon(true);
        work.start();
        work.join(60_000);
        expect(!work.isAlive());
        expect(OpenLinks.trimEnd("a==b==", "=").equals("a==b") && OpenLinks.trimEnd("==", "=").isEmpty());
        System.out.println("Hostile text OK");
    }

    private static String repeat(String text, int times) { return String.join("", java.util.Collections.nCopies(times, text)); }

    /** Proxies of sellers. ProxyLinesTest compares the spellings, and here they become servers. */
    private static void proxies() throws Exception {
        // Without a scheme only the proxy knows its kind. Both readings go to the test, and the person sees one server.
        OpenNodes.Import list = OpenNodes.parse("1.2.3.4:80:bob:word");
        expect(list.nodes.size() == 1 && list.second.size() == 1 && list.skipped == 0);
        OpenNodes.Node socks = list.nodes.get(0), http = list.second.get(0);
        expect(socks.kind().equals("socks5") && http.kind().equals("http") && socks.twin(http) && http.twin(socks) && !socks.twin(socks) && socks.open());
        expect(socks.name.equals("1.2.3.4:80") && socks.options.get("username").equals("bob") && socks.options.get("password").equals("word"));
        OpenNodes both = OpenNodes.EMPTY.add(list);
        expect(both.nodes.size() == 2 && both.mode == OpenNodes.Mode.AUTO);
        OpenNodes.Report none = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,0],[1,0]]}"), second = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,0],[1,90]]}"),
            first = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,70],[1,0]]}"), mixed = new OpenNodes.Report("{\"now\":-1,\"rows\":[[0,70],[1,90]]}");
        expect(list.alive(none.alive(both)) == 0 && list.alive(second.alive(both)) == 1 && list.alive(first.alive(both)) == 1 && list.alive(mixed.alive(both)) == 1);
        same(OpenNodes.EMPTY.add(list.settled(second.alive(both))).nodes.get(0).kind() + OpenNodes.EMPTY.add(list.settled(second.alive(both))).nodes.size(), "http1");
        same(OpenNodes.EMPTY.add(list.settled(first.alive(both))).nodes.get(0).kind() + OpenNodes.EMPTY.add(list.settled(mixed.alive(both))).nodes.size(), "socks51");
        expect(OpenNodes.EMPTY.add(list.settled(none.alive(both))).nodes.size() == 2); // it may only be asleep
        expect(both.without(socks).nodes.isEmpty() && socks.account().equals(http.account())); // one server for the person
        many();
        // Saved without a test: the connection itself settles it later, and nothing else is touched.
        OpenNodes more = both.add(OpenNodes.parse("1.2.3.4:80:eve:word\n" + REALITY)).choose(OpenNodes.Mode.PICKED, http.key);
        OpenNodes settled = more.settled(http.key);
        expect(more.nodes.size() == 5 && settled.nodes.size() == 4 && settled.picked.equals(http.key) && settled.settled(http.key) == settled);
        expect(more.settled(more.nodes.get(3).key) == more && more.settled("unknown") == more);

        for (String[] row : new String[][]{{"socks5://bob:word@p.example:1080#Home", "socks5"}, {"SOCKS5 1.2.3.4 80 bob word", "socks5"},
                {"http://1.2.3.4:80:bob:word", "http"}, {"IP: 1.2.3.4\nPort: 80\nLogin: bob\nPassword: word\nType: HTTP", "http"},
                {"tg://socks?server=1.2.3.4&port=80&user=bob&pass=word", "socks5"}, {"socks5://Ym9iOndvcmQ=@1.2.3.4:80", "socks5"}}) {
            OpenNodes.Import one = OpenNodes.parse(row[0]);
            expect(one.nodes.size() == 1 && one.second.isEmpty());
            same(one.nodes.get(0).kind() + one.nodes.get(0).options.get("username") + one.nodes.get(0).options.get("password"), row[1] + "bobword");
        }
        // "https://" is a proxy behind TLS, or an HTTP proxy for HTTPS sites.
        OpenNodes.Import web = OpenNodes.parse("https://bob:word@p.example:8443");
        expect(Boolean.TRUE.equals(web.nodes.get(0).options.get("tls")) && !web.nodes.get(0).open() && web.second.get(0).open() && web.nodes.get(0).twin(web.second.get(0)));
        // The core leaves out a login without a password, so the header says it.
        same(OpenNodes.parse("http://long-key@1.2.3.4:80").nodes.get(0).options.get("headers"), "{Proxy-Authorization=Basic bG9uZy1rZXk6}");
        // The country that the seller names is the first guess, as with every other server.
        same(Flag.code(OpenNodes.parse("1.2.3.4:80:bob:word Germany").nodes.get(0).name), "DE");
        // Beside links, and a letter with other words in it.
        OpenNodes.Import letter = OpenNodes.parse("Hello!\n" + REALITY + "\n1.2.3.4:80:bob:word\nThank you");
        expect(letter.nodes.size() == 2 && letter.second.size() == 1 && letter.skipped == 0);
        OpenNodes copy = OpenNodes.restore(both.save());
        expect(copy.nodes.get(1).key.equals(http.key) && OpenNodes.parse(both.export()).nodes.size() == 2);
        expect(socks.at("5.6.7.8").options.get("server").equals("5.6.7.8") && !socks.at("5.6.7.8").options.containsKey("sni"));

        refuse("socks4_unsupported", () -> OpenNodes.parse("socks4://1.2.3.4:80"));
        refuse("telegram_proxy", () -> OpenNodes.parse("https://t.me/proxy?server=1.2.3.4&port=443&secret=ab"));
        refuse("ipv6_brackets", () -> OpenNodes.parse("2001:db8::1:1080"));
        for (String text : new String[]{"hello world", "Meet at 12:30, room 5", "1.2.3.4:80:bob:", "login: bob\npassword: word", "root@1.2.3.4:22"})
            refuse("nothing_recognized", () -> OpenNodes.parse(text));
        // Nobody knows who runs a proxy of a public list, and the network could read along as well.
        refuse("nothing_recognized", () -> OpenNodes.parse("1.2.3.4:80\n5.6.7.8:81").ofStrangers());
        same(OpenNodes.parse("1.2.3.4:80\n" + REALITY).ofStrangers().nodes.size(), 1);
        // The same when a computer hands it over with the mark of a stranger. An own one comes along.
        String handed = "{\"pwbpool\":2,\"nodes\":[{\"type\":\"socks5\",\"server\":\"1.2.3.4\",\"port\":80,\"name\":\"A\"},"
            + "{\"type\":\"http\",\"server\":\"5.6.7.8\",\"port\":81,\"username\":\"bob\",\"password\":\"word\",\"name\":\"B\"}]";
        OpenNodes.Import given = OpenNodes.parse(handed + ",\"public\":[0]}");
        expect(given.nodes.size() == 1 && given.nodes.get(0).kind().equals("http") && given.skipped == 1 && given.second.isEmpty());
        same(OpenNodes.parse(handed + "}").nodes.size(), 2);
        for (String text : new String[]{"1.2.3.4:80:bob:word", "IP: 1.2.3.4 Port: 80", "tg://socks?server=1.2.3.4&port=80"}) same(Incoming.of(text), "KEYS");
        same(Incoming.of("https://sub.example/list?token=1"), "SUBSCRIPTION");
        for (String code : new String[]{"socks4_unsupported", "telegram_proxy", "ipv6_brackets"}) expect(!Problem.name(code).equals("error_generic"));

        // A long hostile text does not hold the application.
        StringBuilder cards = new StringBuilder(), names = new StringBuilder("a");
        for (int i = 0; i < 8000; i++) cards.append("IP: 1.2.").append(i / 250).append('.').append(i % 250).append("\nPort: 80\nLogin: b\nPassword: w\n");
        for (int i = 0; i < 60000; i++) names.append(".a");
        java.lang.management.ThreadMXBean clock = java.lang.management.ManagementFactory.getThreadMXBean();
        long begun = clock.getCurrentThreadCpuTime(); // the machine may be busy with other work
        for (String text : new String[]{"a" + repeat(" ", 60000) + "b", "password" + repeat("\t", 60000), "port" + repeat(" ", 60000) + "(", cards.toString(), names.toString(),
                "host: " + names + ":80", repeat("ip:", 20000), repeat("1.2.3.4:80 ", 5000)}) {
            try { OpenNodes.parse(text); }
            catch (OpenNodes.Failure nothing) { /* no proxy, or too many */ }
        }
        expect(clock.getCurrentThreadCpuTime() - begun < 8_000_000_000L);
        System.out.println("Proxies OK");
    }

    /** Hundreds of lines without a scheme: every one is asked in both readings, and nothing is cut without a word. */
    private static void many() throws Exception {
        for (int count : new int[]{200, 500, 600}) {
            StringBuilder text = new StringBuilder();
            for (int i = 0; i < count; i++) text.append("10.1.").append(i / 250).append('.').append(i % 250 + 1).append(":8000:bob:word\n");
            OpenNodes.Import list = OpenNodes.parse(text.toString());
            int kept = Math.min(count, OpenNodes.MAX_NODES);
            expect(list.nodes.size() == kept && list.over() == count - kept && list.skipped == 0);
            // The seller has sold HTTP proxies, and every third of them is dead.
            java.util.Set<String> tested = new java.util.HashSet<>(), alive = new java.util.HashSet<>();
            int parts = 0;
            for (OpenNodes part; (part = list.untested(tested, alive)) != null; parts++) {
                expect(part.nodes.size() <= OpenNodes.MAX_NODES && part.mode == OpenNodes.Mode.AUTO);
                for (OpenNodes.Node node : part.nodes) {
                    expect(tested.add(node.key));
                    if (node.kind().equals("http") && Integer.parseInt(((String) node.options.get("server")).split("[.]")[3]) % 3 != 0) alive.add(node.key);
                }
            }
            int works = alive.size();
            expect(parts == (count == 200 ? 1 : 2) && works > kept / 2 && list.alive(alive) == works);
            OpenNodes.Import only = list.only(alive);
            expect(only.nodes.size() == works && only.second.isEmpty() && only.nodes.stream().allMatch(node -> node.kind().equals("http")));
            expect(OpenNodes.EMPTY.add(only).nodes.size() == works);
        }
        // Whatever has answered in the first reading is not asked in the second one.
        OpenNodes.Import list = OpenNodes.parse("1.2.3.4:80\n1.2.3.5:80");
        java.util.Set<String> first = new java.util.HashSet<>(java.util.Arrays.asList(list.nodes.get(0).key, list.nodes.get(1).key));
        OpenNodes rest = list.untested(first, java.util.Collections.singleton(list.nodes.get(0).key));
        expect(rest.nodes.size() == 1 && rest.nodes.get(0).twin(list.nodes.get(1)));
    }

    /** A session that uses a key never goes on without one, unless the person has chosen exactly that. */
    private static void keyLost() {
        OpenNodes one = OpenNodes.EMPTY.add(OpenNodes.parse(REALITY)), all = one.rules(true, false).hide(true);
        String key = one.nodes.get(0).key;
        expect(one.exposed(one.remove(key)) && one.exposed(one.withoutNodes()) && one.exposed(OpenNodes.EMPTY));
        // Whoever hides the address does not want the way without a server either, not even for a moment.
        expect(all.exposed(one.choose(OpenNodes.Mode.ALONE, null)) && !one.exposed(one.choose(OpenNodes.Mode.ALONE, null)));
        expect(all.choose(OpenNodes.Mode.ALONE, null).mode == OpenNodes.Mode.AUTO && !all.exposed(all.choose(OpenNodes.Mode.ALONE, null)));
        expect(!one.exposed(all) && !all.exposed(one) && !one.exposed(one.choose(OpenNodes.Mode.PICKED, key)));
        // Nothing was hidden before, so nothing is lost.
        expect(!OpenNodes.EMPTY.exposed(OpenNodes.EMPTY.hide(true)) && !one.choose(OpenNodes.Mode.ALONE, null).exposed(OpenNodes.EMPTY));
    }

    /** What engine/warp.go gives to the app. */
    public static Map<String, Object> warp() {
        return Json.read("{\"type\":\"wireguard\",\"server\":\"162.159.192.7\",\"port\":2408,\"udp\":true,\"ip\":\"172.16.0.2\",\"ipv6\":\"2606:4700:110::2\",\"private-key\":\"" + KEY
            + "\",\"public-key\":\"Cr8hWlKvtDt7nrvf+f0brNQQzabAqrjfBvas9pmowjo=\",\"mtu\":1280,\"remote-dns-resolve\":true,\"dns\":[\"1.1.1.1\",\"1.0.0.1\"],"
            + "\"amnezia-wg-option\":{\"jc\":4,\"jmin\":40,\"jmax\":170,\"s1\":0,\"s2\":0,\"h1\":1,\"h2\":2,\"h3\":3,\"h4\":4,\"i1\":\"<b 0xc0ff>\"}}");
    }

    /** Tor and WARP are neither servers of the person nor of the lists, so they change nothing about those. */
    private static void services() throws Exception {
        OpenNodes own = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@one.example:1")).add(OpenNodes.parse("trojan://x@two.example:1").ofStrangers()).details("a.example", "bank");
        OpenNodes.Node warp = OpenNodes.Node.build(warp(), "WARP");
        for (OpenNodes state : new OpenNodes[]{own.through(warp), own.through(OpenNodes.TOR), OpenNodes.EMPTY.through(OpenNodes.TOR)}) {
            OpenNodes again = OpenNodes.restore(state.save());
            expect(again.mode == OpenNodes.Mode.SERVICE && again.service.key.equals(state.service.key) && again.tor() == state.tor() && again.warp() == state.warp());
            expect(again.save().equals(state.save()) && again.index() == -1 && again.used().size() == 1 && again.nodes.size() == state.nodes.size());
            expect(again.sites.equals(state.sites) && again.outside.equals(state.outside));
            // Neither the registration nor the way itself leaves the phone with a shared list.
            expect(!state.nodes.isEmpty() ? !state.export().contains("wireguard") && !state.export().contains("\"tor\"") : true);
            expect(state.only(node -> false).service != null && state.rules(false, true).service != null && state.details("", "").service != null);
            Map<String, Object> request = Json.read(body(again.request(false, Collections.emptyList(), again.service.key, "XX", false, false, false, true,
                Collections.singletonMap("Tor", Collections.singletonMap("Ask", true)))));
            expect(Json.list(request, "Nodes").size() == 1 && Long.valueOf(-1).equals(request.get("Pick")) && !request.containsKey("Spare") && request.containsKey("Tor"));
            expect(Boolean.TRUE.equals(request.get("Everything")));
        }
        // A server of the person or the wish to hide takes the place of WARP. Tor hides as well, so it stays.
        expect(own.through(warp).choose(OpenNodes.Mode.AUTO, null).service == null && own.through(warp).add(OpenNodes.parse("trojan://x@three.example:1")).mode == OpenNodes.Mode.AUTO);
        expect(own.through(warp).hide(true).mode == OpenNodes.Mode.AUTO && OpenNodes.EMPTY.through(warp).hide(true).mode == OpenNodes.Mode.ALONE);
        expect(own.through(OpenNodes.TOR).hide(true).tor() && own.through(OpenNodes.TOR).hide(true).everything);
        expect(own.through(OpenNodes.TOR).hide(true).exposed(OpenNodes.EMPTY) && AutoWay.of(own.through(warp)) == AutoWay.Way.WARP && AutoWay.of(own.through(OpenNodes.TOR)) == AutoWay.Way.TOR);
        // Nobody can bring such a way in from outside.
        refuse("nothing_recognized", () -> OpenNodes.parse("{\"pwbpool\":2,\"nodes\":[{\"type\":\"tor\",\"server\":\"a.example\",\"port\":1}]}"));
        expect(new OpenNodes.Report("{\"now\":-1,\"rows\":[],\"tor\":43,\"by\":\"webtunnel\"}").tor == 43 && new OpenNodes.Report("{\"now\":-1,\"rows\":[],\"form\":2}").form == 2);
    }

    /** "Always hide my address" and a way that shows it never stand in one saved choice, whatever puts them together. */
    private static void alwaysHidden() throws Exception {
        OpenNodes mine = OpenNodes.EMPTY.add(OpenNodes.parse("trojan://x@a.example:443#mine")), hidden = mine.hide(true);
        OpenNodes.Node warp = OpenNodes.Node.build(warp(), "WARP");
        expect(hidden.choose(OpenNodes.Mode.ALONE, null).mode == OpenNodes.Mode.AUTO && hidden.through(warp).mode == OpenNodes.Mode.AUTO && !hidden.through(warp).warp());
        expect(hidden.through(OpenNodes.TOR).tor() && !hidden.through(OpenNodes.TOR).broken() && !hidden.broken());
        // What AutoRun.adopted() and restore() do when the setting is turned on during a search that has begun without a server.
        OpenNodes origin = mine.choose(OpenNodes.Mode.ALONE, null), next = origin.choose(OpenNodes.Mode.AUTO, null).hide(true);
        OpenNodes back = OpenNodes.restore(next.choose(origin.mode, null).save());
        expect(back.hide && back.mode == OpenNodes.Mode.AUTO && !back.broken());
        // An earlier build could save the two together.
        for (OpenNodes open : new OpenNodes[]{mine.choose(OpenNodes.Mode.ALONE, null), mine.through(warp)}) {
            String saved = open.save(), bad = saved.replace("\"hide\":false", "\"hide\":true").replace("\"everything\":false", "\"everything\":true");
            expect(!saved.equals(bad) && !OpenNodes.restore(open.save()).broken());
            OpenNodes read = OpenNodes.restore(bad);
            expect(read.hide && !read.broken() && read.mode == OpenNodes.Mode.AUTO);
        }
        // Without any server there is nothing to choose, and then no core starts.
        expect(OpenNodes.EMPTY.hide(true).broken() && OpenNodes.EMPTY.hide(true).choose(OpenNodes.Mode.ALONE, null).broken() && !OpenNodes.EMPTY.broken());
    }

    private static void delayIndex() {
        List<OpenNodes.Node> nodes = new ArrayList<>();
        Map<Integer, Integer> delays = new HashMap<>();
        for (int i = 0; i < 64; i++) {
            nodes.add(one("trojan://x@s" + i + ".example:443#S" + i));
            delays.put(i, i == 0 ? 0 : i * 5);
        }
        delays.put(-1, 99);
        delays.put(999, 99);
        Map<String, Integer> index = OpenNodes.delayIndex(nodes, delays);
        same(index.size(), 64);
        same(index.get(nodes.get(0).key), 0);
        same(index.get(nodes.get(17).key), 85);
        expect(index.get("missing") == null);
    }

    public static void main(String[] args) throws Exception {
        alwaysHidden();
        delayIndex();
        services();
        keyLost();
        proxies();
        hostile();
        links();
        shadowTls();
        desktop();
        lists();
        transfer();
        choices();
        engine();
        strangers();
        closedOnly();
        subscription();
    }
}
