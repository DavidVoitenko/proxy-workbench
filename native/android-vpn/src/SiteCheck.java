// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import java.util.ArrayList;
import java.util.Arrays;
import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;

/**
 * Why a site does not open, with the codes of proxy_workbench/unblock/diagnose.py. The core
 * measures the network under the VPN, and this class only reads its answer.
 */
final class SiteCheck {
    static final List<String> CODES = Arrays.asList("ok", "dns_poisoned", "ip_blocked", "sni_blocked", "throttled",
        "tls_intercepted", "block_page", "quic_blocked", "whitelist_only", "site_refused", "site_rate_limited", "offline", "unknown");
    static final List<String> ACTIONS = Arrays.asList("encrypted_dns", "desync", "use_node", "use_tcp_node", "use_reality",
        "cdn_front", "chain", "dns_tunnel", "turn_relay", "change_exit_ip", "wait_retry_after");
    static final List<String> CONFIDENCE = Arrays.asList("low", "medium", "high");

    /** What a person can do on this phone, the best step first. */
    enum Step { TURN_ON_BYPASS, CONNECT, ADD_KEY, OTHER_KEY, WAIT, OWN_SERVER }

    final String host, code, confidence, udp;
    final String redirect;          // the site leads there, and the rest is about that host. Or null
    final List<String> also;        // other proven findings, the same codes
    final List<String> actions;     // of the desktop, in its order
    final int waitSeconds;          // the site asked for this pause, or -1
    final boolean viaTunnel;        // another VPN answered, so this describes its route
    final Boolean bypass;           // whether the divided first bytes opened the site here. Null: not tried
    final int form;                 // of them that worked, 1 to 3
    final Allowed allowed;          // only when nothing foreign answered, or null
    final List<Map<String, Object>> evidence;

    /** Whether the network opens only approved sites. `active` is null when the probes prove neither. */
    static final class Allowed {
        final Boolean active, namePasses, addressPasses;
        final String confidence;
        final List<String> opened, silent;

        Allowed(Map<String, Object> answer) {
            active = answer.get("active") instanceof Boolean ? (Boolean) answer.get("active") : null;
            namePasses = answer.get("name_passes") instanceof Boolean ? (Boolean) answer.get("name_passes") : null;
            addressPasses = answer.get("address_passes") instanceof Boolean ? (Boolean) answer.get("address_passes") : null;
            confidence = word(answer, "confidence", CONFIDENCE);
            List<String> names = Json.strings(answer, "names");
            opened = Collections.unmodifiableList(names.isEmpty() ? Json.strings(answer, "addresses") : names);
            silent = Collections.unmodifiableList(Json.strings(answer, "blocked"));
        }

        String title() {
            return active == null ? Lang.t("Определить не удалось", "This could not be determined")
                : active ? Lang.t("Сеть открывает только разрешённые сайты", "The network opens only approved sites")
                : Lang.t("Белого списка сейчас нет", "There is no list of approved sites now");
        }

        String detail() {
            if (active == null) return Lang.t("Часть проверочных адресов ответила, часть нет. Повторите через несколько минут.",
                "Some test addresses answered and some did not. Try again in a few minutes.");
            if (!active) return Lang.t("Открылся хотя бы один независимый зарубежный сайт. Ограничения могут включиться позже.",
                "At least one independent foreign site opened. The limits may come back later.");
            return Lang.t("Открылись: ", "These opened: ") + String.join(", ", opened) + Lang.t(". Не ответили: ", ". No answer from: ")
                + String.join(", ", silent) + ".";
        }
    }

    private static String word(Map<String, Object> answer, String name, List<String> known) {
        String value = Json.string(answer, name);
        if (!known.contains(value)) throw new OpenNodes.Failure("invalid_json");
        return value;
    }

    @SuppressWarnings("unchecked")
    SiteCheck(Map<String, Object> answer) {
        host = Json.string(answer, "host");
        code = word(answer, "code", CODES);
        confidence = word(answer, "confidence", CONFIDENCE);
        udp = Json.string(answer, "udp");
        redirect = answer.get("redirect") == null ? null : Json.string(answer, "redirect");
        also = Collections.unmodifiableList(Json.strings(answer, "also"));
        if (!CODES.containsAll(also)) throw new OpenNodes.Failure("invalid_json");
        viaTunnel = Json.flag(answer, "via_tunnel");
        String opened = Json.string(answer, "bypass");
        bypass = opened.isEmpty() ? null : (Boolean) opened.equals("opens");
        form = (int) Json.number(answer, "form");
        allowed = answer.get("whitelist") == null ? null : new Allowed(Json.object(answer.get("whitelist")));
        waitSeconds = answer.get("retry_after") == null ? -1 : (int) Math.min(Json.number(answer, "retry_after"), Integer.MAX_VALUE);
        List<String> plan = new ArrayList<>();
        for (Object item : Json.list(answer, "advice")) plan.add(word(Json.object(item), "action", ACTIONS));
        actions = Collections.unmodifiableList(plan);
        List<Map<String, Object>> rows = new ArrayList<>();
        for (Object item : Json.list(answer, "evidence")) rows.add(Json.object(item));
        evidence = Collections.unmodifiableList(rows);
    }

    /** The site as typed, or null. A full address is reduced to its host. */
    static String site(String typed) {
        String text = typed.trim().replaceFirst("(?i)^[a-z][a-z0-9+.-]*://", "").replaceFirst("[/?#].*$", "").replaceFirst("^.*@", "");
        if (!text.startsWith("[") && text.indexOf(':') == text.lastIndexOf(':')) text = text.replaceFirst(":[0-9]*$", "");
        try {
            String host = OpenNodes.host(text).replaceFirst("\\.$", "");
            return host.indexOf('.') > 0 || host.indexOf(':') >= 0 ? host : null;
        } catch (OpenNodes.Failure invalid) {
            return null;
        }
    }

    /** The network itself does not stop this site: it opens, or refuses on its own. */
    boolean opens() { return code.equals("ok") || code.equals("quic_blocked"); }

    /** Steps of this phone. hasKeys: the list is not empty. */
    List<Step> steps(boolean hasKeys) {
        List<Step> steps = new ArrayList<>();
        // The bypass was tried here a moment ago, so its result outweighs the general advice.
        if (Boolean.TRUE.equals(bypass)) steps.add(Step.TURN_ON_BYPASS);
        for (String action : actions) {
            Step step;
            switch (action) {
                case "encrypted_dns": case "desync": step = bypass == null ? Step.TURN_ON_BYPASS : null; break;
                case "use_node": case "use_tcp_node": step = hasKeys ? Step.CONNECT : Step.ADD_KEY; break;
                case "change_exit_ip": step = hasKeys ? Step.OTHER_KEY : Step.ADD_KEY; break;
                case "wait_retry_after": step = Step.WAIT; break;
                default: step = Step.OWN_SERVER;
            }
            if (step != null && !steps.contains(step)) steps.add(step);
        }
        return steps;
    }

    String title() { return texts(code)[0]; }

    /** One or two sentences. A weak result never sounds like a fact. */
    String detail() {
        String text = texts(code)[1];
        if (code.equals("whitelist_only") && allowed != null) text = allowed.detail();
        if (redirect != null) text = Lang.t("Сайт переводит на ", "The site leads to ") + redirect + ". " + text;
        return (text + " " + certainty()).trim();
    }

    String certainty() {
        if (code.equals("ok") || code.equals("unknown") || confidence.equals("high")) return "";
        return confidence.equals("medium") ? Lang.t("Скорее всего, это так.", "This is likely.")
            : Lang.t("Это предположение: проверка его не доказала.", "This is a guess, the check did not prove it.");
    }

    private static final Map<String, String[]> TEXTS = new LinkedHashMap<>();
    private static void text(String code, String... words) { TEXTS.put(code, words); }
    static {
        text("ok", "Сайт открывается", "The site opens",
            "Сеть его не закрывает. Если в браузере он не работает, обновите страницу или проверьте сам браузер.",
            "The network does not close it. If it fails in your browser, reload the page or check the browser itself.");
        text("dns_poisoned", "Сеть даёт неверный адрес сайта", "The network gives a wrong address for the site",
            "Настоящий адрес известен, его можно спросить по защищённому каналу.",
            "The real address is known and can be asked for over an encrypted channel.");
        text("ip_blocked", "Адрес сайта не отвечает", "The address of the site does not answer",
            "Так выглядит блокировка по адресу. Но сервер мог и просто сломаться: с одного телефона это не отличить.",
            "A block by address looks like this. The server may also be down: one phone cannot tell the difference.");
        text("sni_blocked", "Сеть обрывает связь из-за имени сайта", "The network cuts the connection because of the site name",
            "Тот же сервер отвечает, если назвать другое имя.", "The same server answers to another name.");
        text("throttled", "Сайт начинает открываться и замирает", "The site starts to open and freezes",
            "Соединение останавливается после первых килобайт. Обычный обход тут не помогает, нужен ключ.",
            "The connection stops after the first kilobytes. The usual bypass does not help here, you need a key.");
        text("tls_intercepted", "Сертификат сайта подменён или неизвестен", "The certificate of the site is replaced or unknown",
            "Не вводите на этом сайте пароли и данные карт: их может читать посторонний.",
            "Do not enter passwords or card details on this site: a stranger may read them.");
        text("block_page", "Оператор показывает страницу блокировки", "The operator shows a block page",
            "Вместо сайта открывается сообщение о запрете.", "A notice about the ban opens instead of the site.");
        text("quic_blocked", "Сайт открывается, но часть связи закрыта", "The site opens, but a part of the traffic is closed",
            "Сеть не пропускает быстрый протокол QUIC. Браузер перейдёт на обычный, видео и звонки могут начинаться дольше.",
            "The network does not pass the fast QUIC protocol. The browser falls back, videos and calls may start slower.");
        text("whitelist_only", "Сеть открывает только разрешённые сайты", "The network opens only approved sites",
            "Зарубежные сайты молчат, а сайты из списка оператора открываются.",
            "Foreign sites are silent while sites of the operator’s list open.");
        text("site_refused", "Сайт сам отказывает в доступе", "The site itself refuses access",
            "Связь с сайтом есть. Он не пускает посетителей с этого адреса, например из этой страны.",
            "The connection works. The site turns away visitors from this address, for example from this country.");
        text("site_rate_limited", "Сайт просит подождать", "The site asks you to wait",
            "С этого адреса пришло слишком много запросов.", "Too many requests came from this address.");
        text("offline", "Интернета нет", "There is no internet",
            "Не ответил ни один сайт, в том числе из этой страны. Проверьте связь и счёт.",
            "No site answered, including those of this country. Check the network and your balance.");
        text("unknown", "Причина не ясна", "The reason is not clear",
            "Проверка не нашла известного вида блокировки. Попробуйте ещё раз позже.",
            "The check found no known kind of block. Try again later.");
    }

    static String[] texts(String code) {
        String[] words = TEXTS.get(code);
        return new String[]{Lang.t(words[0], words[1]), Lang.t(words[2], words[3])};
    }

    static String button(Step step, int waitSeconds) {
        switch (step) {
            case TURN_ON_BYPASS: return Lang.t("Включить обход", "Turn on the bypass");
            case CONNECT: return Lang.t("Подключить", "Connect");
            case ADD_KEY: return Lang.t("Добавить ключ", "Add a key");
            case OTHER_KEY: return Lang.t("Выбрать другой ключ", "Choose another key");
            case WAIT: return waitSeconds < 0 ? Lang.t("Подождите и повторите", "Wait and try again")
                : Lang.t("Повторите через ", "Try again in ") + (waitSeconds < 90 ? waitSeconds + Lang.t(" с", " s")
                    : (waitSeconds + 59) / 60 + Lang.t(" мин", " min"));
            default: return Lang.t("Нужен свой сервер", "You need your own server");
        }
    }
}
