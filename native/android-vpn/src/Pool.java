// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

final class Pool {
    static final int MAX_BYTES = 4096;
    private static final Pattern LINK = Pattern.compile(
        "trojan://([A-Za-z0-9_-]{12,128})@([0-9.]{7,15}):([1-9][0-9]{0,4})\\?([a-z0-9.=&-]{5,300})");
    private static final Pattern DOMAIN = Pattern.compile(
        "(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}");
    final List<Node> nodes;
    final String text;

    enum Check { PASSED, FAILED, ERROR }

    enum Edit { REMOVE, MOVE_FIRST }

    /** Keep the preview and the exact replacement together. Never rebuild links from labels. */
    final class Change {
        final Pool result;
        final String preview;

        Change(int index, Edit action) {
            require(action != null && index >= 0 && index < nodes.size() && nodes.size() > 1);
            require(action != Edit.MOVE_FIRST || index != 0);
            String[] links = text.split("\n");
            List<String> kept = new ArrayList<>();
            if (action == Edit.MOVE_FIRST) kept.add(links[index]);
            for (int i = 0; i < links.length; i++) if (i != index) kept.add(links[i]);
            result = new Pool(String.join("\n", kept) + (text.endsWith("\n") ? "\n" : ""));

            StringBuilder summary = new StringBuilder(action == Edit.REMOVE
                ? Lang.t("Исключить из пула на телефоне вместе с паролем", "Remove from the pool on this phone together with its password")
                : Lang.t("Сделать первым при выборе сервера", "Make it the first server to choose"));
            summary.append("\n№").append(index + 1).append("  ").append(nodes.get(index).label());
            summary.append(Lang.t("\n\nНовый порядок", "\n\nNew order"));
            for (int i = 0; i < result.nodes.size(); i++)
                summary.append("\n").append(i + 1).append(". ").append(result.nodes.get(i).label());
            preview = summary.toString();
        }
    }

    /** Main-thread state for a single pass. Dispatch and display in pool order. */
    static final class Checks {
        static final long LIMIT_MS = 5 * 60_000L;
        static final int PARALLEL = 2;
        private final long approved;
        private final Check[] results;
        private final long[] started, duration;
        private int next, done;
        private boolean stopped;

        Checks(int size, long now) {
            require(size > 0 && size <= 8);
            approved = now;
            results = new Check[size];
            started = new long[size];
            duration = new long[size];
        }

        boolean valid(long now) {
            if (now < approved || now - approved >= LIMIT_MS) stop();
            return !stopped;
        }

        long deadline() { return approved + LIMIT_MS; }

        void stop() { stopped = true; }

        int claim(long now) {
            if (!valid(now) || next == results.length || next - done >= PARALLEL) return -1;
            started[next] = now;
            return next++;
        }

        boolean record(int index, Check result, long now) {
            if (!valid(now) || index < 0 || index >= next || results[index] != null
                    || result == null || now < started[index]) return false;
            results[index] = result;
            duration[index] = now - started[index];
            done++;
            return true;
        }

        boolean complete() { return !stopped && done == results.length; }

        boolean selectable(int index, long now) {
            return valid(now) && complete() && index >= 0 && index < results.length
                && results[index] == Check.PASSED;
        }

        String row(int index) {
            String prefix = "№" + (index + 1) + "  ·  ";
            Check result = results[index];
            if (result == null) return prefix + (index < next ? Lang.t("Проверка…", "Checking…") : Lang.t("В очереди", "Waiting"));
            String status = result == Check.PASSED ? Lang.t("DNS работает", "DNS works") :
                result == Check.FAILED ? Lang.t("DNS не подтверждён", "DNS not confirmed") : Lang.t("Ошибка проверки", "Check failed");
            return prefix + status + "  ·  " + duration[index] + Lang.t(" мс", " ms");
        }
    }

    /** Advance only on a failed path measurement and only for this approved session. */
    static final class Selection {
        final int index;
        final boolean waitBeforeRetry;
        private final int size, remaining;
        private final boolean automatic;

        Selection(int index, int size, boolean consent) {
            this(index, size, consent, size, false);
        }

        private Selection(int index, int size, boolean automatic, int remaining, boolean waitBeforeRetry) {
            require(size >= 1 && size <= 8 && index >= 0 && index < size);
            this.index = index;
            this.size = size;
            this.automatic = automatic && size > 1;
            this.remaining = remaining;
            this.waitBeforeRetry = waitBeforeRetry;
        }

        Selection restart() {
            return new Selection(index, size, automatic);
        }

        Selection select(int target) {
            return target < 0 || target >= size ? null : new Selection(target, size, automatic);
        }

        Selection afterFailure(boolean pathFailed, boolean previouslyHealthy) {
            // A local process error is not evidence against the current node.
            if (!automatic || !pathFailed) return new Selection(index, size, automatic, size, true);
            int left = (previouslyHealthy ? size : remaining) - 1;
            return new Selection((index + 1) % size, size, true, left == 0 ? size : left, left == 0);
        }
    }

    static final class Node {
        final String ip, sni, password;
        final int port;
        Node(Matcher m, String sni) {
            password = m.group(1);
            ip = address(m.group(2));
            port = Integer.parseInt(m.group(3));
            require(port <= 65535);
            this.sni = sni;
        }
        String label() { return sni + "  ·  " + ip + ":" + port; }
    }

    private static void require(boolean valid) {
        if (!valid) throw new IllegalArgumentException("Invalid private pool");
    }

    static boolean validDomain(String sni) {
        return sni != null && sni.length() <= 253 && DOMAIN.matcher(sni).matches()
            && !sni.endsWith(".local") && !sni.endsWith(".onion") && !sni.endsWith(".localhost");
    }

    static String address(String ip) {
        String[] parts = ip.split("\\.", -1);
        require(parts.length == 4);
        int[] octets = new int[4];
        for (int i = 0; i < 4; i++) {
            require(parts[i].matches("0|[1-9][0-9]{0,2}"));
            octets[i] = Integer.parseInt(parts[i]);
            require(octets[i] <= 255);
        }
        int a = octets[0], b = octets[1], c = octets[2];
        require(a > 0 && a < 224 && a != 10 && a != 127
            && !(a == 100 && b >= 64 && b < 128) && !(a == 169 && b == 254)
            && !(a == 172 && b >= 16 && b < 32)
            && !(a == 192 && (b == 168 || b == 0 && (c == 0 || c == 2) || b == 88 && c == 99))
            && !(a == 198 && (b == 18 || b == 19 || b == 51 && c == 100))
            && !(a == 203 && b == 0 && c == 113) && !ip.equals("168.63.129.16"));
        return ip;
    }

    static Pool read(InputStream input) throws IOException {
        return new Pool(new String(readBytes(input, MAX_BYTES), StandardCharsets.US_ASCII));
    }

    static byte[] readBytes(InputStream input, int limit) throws IOException {
        ByteArrayOutputStream bytes = new ByteArrayOutputStream();
        byte[] chunk = new byte[1024];
        for (int count; (count = input.read(chunk)) != -1;) {
            require(count > 0 && bytes.size() + count <= limit);
            bytes.write(chunk, 0, count);
        }
        return bytes.toByteArray();
    }

    Pool(String input) {
        require(input.length() <= MAX_BYTES);
        text = input.replace("\r\n", "\n");
        String body = text.endsWith("\n") ? text.substring(0, text.length() - 1) : text;
        String[] lines = body.split("\n", -1);
        require(lines.length <= 8);
        List<Node> parsed = new ArrayList<>();
        Set<String> seen = new HashSet<>();
        for (String line : lines) {
            Matcher m = LINK.matcher(line);
            require(m.matches());
            String sni = null;
            Set<String> fields = new HashSet<>();
            for (String item : m.group(4).split("&", -1)) {
                if (item.startsWith("sni=")) {
                    require(sni == null);
                    sni = item.substring(4);
                } else {
                    require((item.equals("type=tcp") || item.equals("security=tls")) && fields.add(item));
                }
            }
            require(validDomain(sni));
            Node node = new Node(m, sni);
            require(seen.add(node.ip + ":" + node.port));
            parsed.add(node);
        }
        nodes = Collections.unmodifiableList(parsed);
    }
}

/** Both languages of the screen stand next to each other in the code. Read and changed on the main thread. */
final class Lang {
    static volatile boolean english;

    private Lang() { }

    static String t(String russian, String other) { return english ? other : russian; }

    // Recovery composes its messages from these parts.
    private static final String[][] STATUS = {
        {"Выбор приложений устарел. Туннель приостановлен. Отключите VPN и повторите выбор",
            "The app selection is out of date. The tunnel is paused. Disconnect and choose the apps again"},
        {"Повторите вручную или отключите VPN", "Try again or disconnect"},
        {"Переход отменён", "Switch cancelled"},
        {"Сеть доступна", "Network available"},
        {"Трафик заблокирован до ручного подключения", "Traffic is blocked until you connect manually"},
        {"Трафик заблокирован до проверки DNS", "Traffic is blocked until DNS is checked"},
        {"Трафик заблокирован, повтор через 15 мин", "Traffic is blocked, next attempt in 15 min"},
        {"Трафик заблокирован", "Traffic is blocked"},
        {"Пауза до появления мобильного интернета", "Paused until mobile data returns"},
        {"Пауза. Нужен мобильный интернет", "Paused. Mobile data is required"},
        {"Сеть изменилась", "The network changed"},
        {"Ожидание сети", "Waiting for a network"},
        {"DNS через туннель работает", "DNS works through the tunnel"},
        {"DNS не подтверждён", "DNS not confirmed"},
        {"Ошибка проверки", "Check failed"},
        {"Соединение не подтверждено", "Connection not confirmed"},
        // Messages of TunnelService and OpenNodes.
        {"VPN выключен", "VPN is off"},
        {"VPN не запущен. Проверьте приложения, пул и разрешение. Трафик идёт как обычно",
            "The VPN did not start. Check the apps, the pool and the permission. Traffic flows as usual"},
        {"VPN не запущен. Проверьте разрешение и локальный пул", "The VPN did not start. Check the permission and the saved pool"},
        {"VPN не запущен. Проверьте разрешение и список узлов", "The VPN did not start. Check the permission and the nodes"},
        {"Android отозвал разрешение VPN", "Android revoked the VPN permission"},
        {"Проверка DNS через туннель", "Checking DNS through the tunnel"},
        {"Только выбранные приложения (", "Only selected apps ("},
        {"Обход блокировок включён · без сервера", "Bypass is on · no server"},
        {"Обход блокировок включён · проверочные сайты не ответили", "Bypass is on · the test sites did not answer"},
        {"Поиск рабочего узла", "Looking for a working node"},
        {"Проверка сети", "Checking the network"},
        {"Рабочий узел не найден", "No node answers"},
        {"Сеть не отвечает", "The network does not answer"},
        {", повтор в течение минуты", ", next attempt within a minute"},
        {"Подключено · ", "Connected · "},
        {"Подключено", "Connected"},
        {"Подключение", "Connecting"},
        {"Сервер ", "Server "},
        {" мс", " ms"},
    };

    static String status(String message) {
        if (!english) return message;
        for (String[] pair : STATUS) message = message.replace(pair[0], pair[1]);
        return message;
    }
}
