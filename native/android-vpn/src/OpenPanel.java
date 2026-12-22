// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.app.AlertDialog;
import android.content.ClipData;
import android.content.ClipboardManager;
import android.content.Context;
import android.content.Intent;
import android.net.ConnectivityManager;
import android.net.Network;
import android.os.SystemClock;
import android.text.InputType;
import android.text.SpannableStringBuilder;
import android.text.Spanned;
import android.text.style.ForegroundColorSpan;
import android.text.style.RelativeSizeSpan;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.inputmethod.EditorInfo;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.TextView;
import java.util.ArrayList;
import java.util.List;

/**
 * The open mode: a bypass without a server, or a list of nodes. Owned by MainActivity.
 * Every change is saved before use. Nothing here stays visible as an input field.
 */
final class OpenPanel {
    private static final int ALONE = 101, AUTO = 102, PICKED = 103;
    private final MainActivity activity;
    private final RadioGroup modes;
    private final RadioButton alone, auto, picked;
    private final CheckBox everything, quic;
    private final TextView hint, warning;
    private final Button start, stop, add, choose, check, update, details, clear;
    private OpenStore store;
    private boolean broken, showing;
    private int task; // one download or test, invalidated by leaving the screen
    private boolean working;
    private CoreSession session;
    private boolean up, blocked; // an open session, or any other step of the screen
    private OpenNodes.Report last;
    private List<String> tested; // keys of the list that the last report describes

    OpenPanel(MainActivity activity, LinearLayout card) {
        this.activity = activity;
        activity.heading(card, t("Открытый интернет", "Open internet"), 16);
        hint = activity.label(card, "", 14);
        hint.setTextColor(activity.mutedColor());
        modes = new RadioGroup(activity);
        modes.setSaveFromParentEnabled(false);
        card.addView(modes);
        alone = mode(ALONE);
        auto = mode(AUTO);
        picked = mode(PICKED);
        modes.setOnCheckedChangeListener((group, id) -> select(id));
        warning = activity.label(card, "", 13);
        start = activity.button(card, t("Включить", "Turn on"), this::connect);
        stop = activity.button(card, t("Выключить", "Turn off"), () -> activity.startService(
            new Intent(activity, TunnelService.class).setAction(TunnelService.STOP)));
        add = activity.button(card, t("Добавить ссылки или подписку", "Add links or a subscription"), this::askText);
        choose = activity.button(card, t("Выбрать узел", "Choose a node"), () -> { if (ready()) pick(); });
        check = activity.button(card, "", this::test);
        update = activity.button(card, t("Обновить подписку", "Refresh the subscription"), () -> {
            if (ready() && store.state.subscription != null) download(store.state.subscription);
        });
        everything = option(card, t("Весь трафик через узлы. Иначе через них идут только заблокированные сайты, "
            + "остальное напрямую", "Send all traffic through the nodes. Otherwise only blocked sites use them "
            + "and the rest goes out directly"));
        quic = option(card, t("Разрешить QUIC (UDP 443). Без него браузеры переходят на TCP, где блокировку можно обойти",
            "Allow QUIC (UDP 443). Without it browsers use TCP, where a block can be bypassed"));
        android.widget.CompoundButton.OnCheckedChangeListener rules = (box, value) -> {
            if (!showing && ready()) save(store.state.rules(everything.isChecked(), quic.isChecked()));
            show();
        };
        everything.setOnCheckedChangeListener(rules);
        quic.setOnCheckedChangeListener(rules);
        details = activity.button(card, t("Сайты и приложения", "Sites and apps"), this::askDetails);
        clear = activity.button(card, t("Удалить узлы", "Delete the nodes"), this::askClear);
    }

    private static String t(String russian, String english) { return Lang.t(russian, english); }

    private RadioButton mode(int id) {
        RadioButton row = new RadioButton(activity);
        row.setId(id);
        row.setMinHeight(activity.dp(48));
        row.setTextSize(15);
        row.setTextColor(activity.primaryTextColor());
        row.setFilterTouchesWhenObscured(true);
        modes.addView(row, new RadioGroup.LayoutParams(
            RadioGroup.LayoutParams.MATCH_PARENT, RadioGroup.LayoutParams.WRAP_CONTENT));
        return row;
    }

    private CheckBox option(LinearLayout card, String text) {
        CheckBox box = new CheckBox(activity);
        box.setSaveEnabled(false);
        box.setFilterTouchesWhenObscured(true);
        box.setText(text);
        activity.styleCheckBox(box);
        card.addView(box);
        return box;
    }

    boolean isBusy() { return working; }

    /** Leaving the screen ends a download or a test. */
    void stop() {
        task++;
        working = false;
        if (session != null) session.cancel();
        session = null;
    }

    void load() {
        stop();
        try {
            store = OpenStore.load(activity);
            broken = false;
        } catch (Exception unreadable) {
            store = null;
            broken = true;
        }
        show();
    }

    private boolean ready() { return store != null && activity.idle() && activity.preview == null; }

    private boolean save(OpenNodes next) {
        try {
            store = OpenStore.save(activity, store, next);
            return true;
        } catch (Exception failed) {
            activity.notice(t("Не удалось сохранить узлы", "The nodes could not be saved"));
            load();
            return false;
        }
    }

    private void select(int id) {
        if (showing || id < 0) return;
        if (!ready()) {
            show();
            return;
        }
        OpenNodes state = store.state;
        if (id == ALONE) save(state.choose(OpenNodes.Mode.ALONE, null));
        else if (id == AUTO && !state.nodes.isEmpty()) save(state.choose(OpenNodes.Mode.AUTO, null));
        else if (id == PICKED && state.nodes.size() == 1) save(state.choose(OpenNodes.Mode.PICKED, state.nodes.get(0).key));
        else if (id == PICKED && !state.nodes.isEmpty()) pick();
        show();
    }

    void refresh(boolean running, boolean unavailable) {
        up = running;
        blocked = unavailable;
        show();
    }

    private void show() {
        if (showing) return;
        showing = true;
        try {
            OpenNodes state = store == null ? OpenNodes.EMPTY : store.state;
            boolean any = !state.nodes.isEmpty(), free = !up && !blocked && !working && !broken;
            hint.setText(broken ? t("Сохранённые узлы не читаются. Удалите их и добавьте заново.",
                    "The saved nodes cannot be read. Delete them and add them again.")
                : any ? t("Узлов: ", "Nodes: ") + state.nodes.size()
                    + (state.subscription == null ? "" : t(" · есть подписка", " · with a subscription"))
                : t("Работает и без сервера: телефон сам скрывает имя сайта от блокировки. Если этого мало, "
                    + "добавьте ссылку на свой узел или подписку.", "Works without a server: the phone hides the site "
                    + "name from the filter. If that is not enough, add a link to your node or a subscription."));
            alone.setText(t("Без сервера: обход блокировок на телефоне", "No server: bypass on this phone"));
            auto.setText(t("Автоматически: самый быстрый рабочий узел", "Automatic: the fastest working node"));
            int index = state.index();
            picked.setText(index < 0 ? t("Один узел на выбор", "One node of your choice")
                : t("Узел: ", "Node: ") + state.nodes.get(index).name);
            auto.setVisibility(any ? View.VISIBLE : View.GONE);
            picked.setVisibility(any ? View.VISIBLE : View.GONE);
            modes.check(state.mode == OpenNodes.Mode.ALONE ? ALONE : state.mode == OpenNodes.Mode.AUTO ? AUTO : PICKED);
            boolean nodes = state.mode != OpenNodes.Mode.ALONE;
            for (RadioButton row : new RadioButton[]{alone, auto, picked}) row.setEnabled(free);
            everything.setChecked(state.everything);
            everything.setVisibility(nodes ? View.VISIBLE : View.GONE);
            quic.setChecked(state.quic);
            warning.setText(nodes ? t("Владелец узла видит адреса сайтов. Добавляйте узлы, которым доверяете.",
                    "The owner of a node sees which sites you visit. Add nodes you trust.")
                : t("IP-адрес не меняется: сайты видят ваш настоящий адрес. Блокировка по IP так не обходится.",
                    "Your IP address does not change and sites see it. A block by IP address needs a node."));
            warning.setTextColor(activity.mutedColor());
            check.setText(nodes ? t("Проверить узлы", "Test the nodes") : t("Проверить обход", "Test the bypass"));
            update.setVisibility(state.subscription == null ? View.GONE : View.VISIBLE);
            choose.setVisibility(state.nodes.size() > 1 ? View.VISIBLE : View.GONE);
            clear.setVisibility(any || broken ? View.VISIBLE : View.GONE);
            start.setVisibility(up ? View.GONE : View.VISIBLE);
            stop.setVisibility(up ? View.VISIBLE : View.GONE);
            for (View control : new View[]{everything, quic, start, add, choose, check, update, details}) control.setEnabled(free);
            clear.setEnabled(!up && !blocked && !working);
            activity.styleButton(start, MainActivity.BTN_PRIMARY);
            activity.styleButton(stop, MainActivity.BTN_DANGER_FILLED);
            for (Button b : new Button[]{add, choose, check, update, details}) activity.styleButton(b, MainActivity.BTN_SECONDARY);
            activity.styleButton(clear, broken ? MainActivity.BTN_DANGER_FILLED : MainActivity.BTN_DANGER_OUTLINED);
        } finally {
            showing = false;
        }
    }

    private void connect() {
        if (!ready()) return;
        try {
            VpnRequest request = VpnRequest.open(store.identity(), store.state.outside, activity.getPackageName(),
                android.os.Process.myUid(), new AndroidApps(activity), SystemClock.elapsedRealtime());
            request.confirmOpen(OpenStore.load(activity).identity());
            activity.start(request);
        } catch (Exception stale) {
            load();
            activity.notice(t("Список узлов изменился. Повторите", "The list of nodes changed. Try again"));
        }
    }

    // ---- Dialogs. One at a time, shared with the rest of the screen through activity.preview. ----

    private AlertDialog open(AlertDialog.Builder builder) {
        AlertDialog window = builder.create();
        activity.preview = window;
        window.setOnDismissListener(d -> { if (activity.preview == window) activity.preview = null; });
        window.getWindow().addFlags(WindowManager.LayoutParams.FLAG_SECURE);
        window.show();
        Button approve = window.getButton(AlertDialog.BUTTON_POSITIVE);
        if (approve != null) approve.setFilterTouchesWhenObscured(true);
        return window;
    }

    private boolean current(AlertDialog window) {
        return activity.preview == window && window.isShowing() && activity.idle() && store != null;
    }

    private EditText field(LinearLayout box, String hintText, int lines) {
        EditText field = new EditText(activity);
        field.setHint(hintText);
        field.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE
            | InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS | InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD);
        field.setImeOptions(EditorInfo.IME_FLAG_NO_PERSONALIZED_LEARNING);
        field.setMinLines(lines);
        field.setMaxLines(8);
        field.setGravity(Gravity.TOP | Gravity.START);
        field.setSaveEnabled(false);
        field.setImportantForAutofill(View.IMPORTANT_FOR_AUTOFILL_NO);
        field.setImportantForContentCapture(View.IMPORTANT_FOR_CONTENT_CAPTURE_NO);
        activity.styleInput(field);
        LinearLayout.LayoutParams params = new LinearLayout.LayoutParams(
            LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT);
        params.topMargin = activity.dp(8);
        box.addView(field, params);
        return field;
    }

    private LinearLayout column() {
        LinearLayout box = new LinearLayout(activity);
        box.setOrientation(LinearLayout.VERTICAL);
        box.setPadding(activity.dp(24), activity.dp(8), activity.dp(24), activity.dp(4));
        return box;
    }

    private static String reason(OpenNodes.Failure failure) {
        switch (failure.code) {
            case "unsupported_format": return t("Это файл другой программы. Нужны ссылки, подписка, pool.pwb или WireGuard .conf",
                "This file belongs to another app. Use links, a subscription, pool.pwb or a WireGuard .conf");
            case "too_large": return t("Слишком большой список", "The list is too large");
            case "subscription_unreachable": return t("Адрес подписки не отвечает. Возможно, он заблокирован",
                "The subscription address does not answer. It may be blocked");
            case "subscription_refused": return t("Сервер подписки отказал", "The subscription server refused");
            case "invalid_link": return t("Подписка должна начинаться с https://", "A subscription must start with https://");
            default: return t("Ссылки не распознаны", "No links were recognized");
        }
    }

    private void askText() {
        if (!ready()) return;
        LinearLayout box = column();
        activity.label(box, t("Ссылки vless, vmess, trojan, ss, hysteria2, tuic, anytls, текст WireGuard или AmneziaWG, "
            + "либо один адрес подписки https.", "Links vless, vmess, trojan, ss, hysteria2, tuic, anytls, the text of a "
            + "WireGuard or AmneziaWG file, or one https subscription address."), 14);
        EditText input = field(box, "vless://… / https://…", 3);
        Button paste = activity.button(box, t("Вставить из буфера обмена", "Paste from the clipboard"), () -> {
            ClipData clip = ((ClipboardManager) activity.getSystemService(Context.CLIPBOARD_SERVICE)).getPrimaryClip();
            CharSequence text = clip == null || clip.getItemCount() == 0 ? null : clip.getItemAt(0).coerceToText(activity);
            if (text != null && text.length() <= OpenNodes.MAX_BYTES) input.setText(text);
        });
        activity.styleButton(paste, MainActivity.BTN_SECONDARY);
        AlertDialog window = open(new AlertDialog.Builder(activity).setTitle(t("Новые узлы", "New nodes")).setView(box)
            .setNegativeButton(t("Отмена", "Cancel"), null).setNeutralButton(t("Из файла", "From a file"), (d, w) -> activity.pickNodes())
            .setPositiveButton(t("Далее", "Next"), null));
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (!current(window)) return;
            String text = input.getText().toString(), address = OpenNodes.subscription(text);
            try {
                if (address == null) OpenNodes.parse(text);
            } catch (OpenNodes.Failure failure) {
                input.setError(reason(failure));
                return;
            }
            activity.dismissPreview();
            if (address != null) download(address);
            else review(text, null);
        });
    }

    private void download(String address) {
        int id = ++task;
        working = true;
        activity.refresh();
        // The core goes around a block of the address by itself, and then tries the keys that are already here.
        Look.Download network = new Look.Download(activity, store.state, 2 * 60_000L, null);
        AlertDialog window = open(new AlertDialog.Builder(activity).setMessage(t("Загрузка подписки…", "Loading the subscription…"))
            .setNegativeButton(t("Отмена", "Cancel"), null));
        window.setOnDismissListener(d -> {
            if (activity.preview == window) activity.preview = null;
            network.cancel();
            if (id == task) stop();
            activity.refresh();
        });
        new Thread(() -> {
            OpenNodes.Import list = null;
            String failure = null;
            try { list = OpenNodes.fetch(address, network); }
            catch (OpenNodes.Failure known) { failure = reason(known); }
            catch (RuntimeException unexpected) { failure = t("Подписка не прочитана", "The subscription was not read"); }
            OpenNodes.Import result = list;
            String message = failure;
            activity.runOnUiThread(() -> {
                if (id != task) return;
                stop();
                activity.dismissPreview();
                activity.refresh();
                if (result == null) activity.notice(message);
                else review(result, address);
            });
        }).start();
    }

    /** Text from a file, a protected pool or the input field. */
    void review(String text, String address) {
        try { review(OpenNodes.parse(text), address); }
        catch (OpenNodes.Failure failure) { activity.notice(reason(failure)); }
    }

    private void review(OpenNodes.Import list, String address) {
        if (broken) activity.notice(t("Сначала удалите повреждённый список узлов", "Delete the damaged list of nodes first"));
        if (!ready()) return;
        OpenStore reviewed = store;
        String source = address != null ? address : list.subscription;
        StringBuilder text = new StringBuilder();
        int unverified = 0;
        for (OpenNodes.Node node : list.nodes) if (node.unverified()) unverified++;
        for (int i = 0; i < Math.min(list.nodes.size(), 12); i++)
            text.append(i == 0 ? "" : "\n").append(list.nodes.get(i).name).append("\n    ").append(list.nodes.get(i).detail());
        if (list.nodes.size() > 12) text.append(t("\nи ещё ", "\nand more: ")).append(list.nodes.size() - 12);
        if (list.skipped > 0) text.append(t("\n\nПропущено неподдерживаемых: ", "\n\nUnsupported entries skipped: ")).append(list.skipped);
        if (unverified > 0) text.append(t("\n\nБез проверки сертификата: ", "\n\nWithout a certificate check: ")).append(unverified)
            .append(t(". Такой узел может подменить посторонний.", ". Someone on the way could impersonate such a node."));
        if (!list.strangers.isEmpty()) text.append(t("\n\nИз открытых списков: ", "\n\nFrom public lists: ")).append(list.strangers.size())
            .append(t(". Кто держит такой узел, неизвестно. Не вводите через него пароли и данные карт.",
                ". Nobody knows who runs such a node. Do not enter passwords or card details through it."));
        if (source != null) text.append(t("\n\nПодписка ", "\n\nSubscription ")).append(android.net.Uri.parse(source).getHost())
            .append(t(" заменит узлы прежней подписки. Добавленные вручную останутся.",
                " replaces the nodes of the previous one. Nodes added by hand stay."));
        AlertDialog window = open(new AlertDialog.Builder(activity)
            .setTitle(t("Узлов: ", "Nodes: ") + list.nodes.size()).setMessage(text)
            .setNegativeButton(t("Отмена", "Cancel"), null).setPositiveButton(t("Добавить узлы", "Add the nodes"), null));
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (!current(window) || store != reviewed) return;
            activity.dismissPreview();
            if (save(source == null ? store.state.add(list) : store.state.subscribe(list, source)))
                activity.notice(t("Узлы сохранены", "The nodes are saved"));
            show();
        });
    }

    private void test() {
        if (!ready()) return;
        OpenNodes state = store.state;
        ConnectivityManager networks = activity.getSystemService(ConnectivityManager.class);
        Network network = networks.getActiveNetwork();
        if (!CoreSession.current(networks, network, false)) {
            activity.notice(t("Нужна доступная сеть без VPN", "A network without a VPN is required"));
            return;
        }
        int id = ++task;
        working = true;
        activity.refresh();
        boolean sites = state.mode == OpenNodes.Mode.ALONE;
        AlertDialog window = open(new AlertDialog.Builder(activity).setMessage(t("Проверка…", "Testing…"))
            .setNegativeButton(t("Отмена", "Cancel"), null));
        window.setOnDismissListener(d -> {
            if (activity.preview == window) activity.preview = null;
            if (id == task) stop();
            activity.refresh();
        });
        OpenNodes.Report[] latest = new OpenNodes.Report[1];
        session = new CoreSession(activity, state, null, network, SystemClock.elapsedRealtime() + 5 * 60_000L, report -> {
            if (id != task) return;
            latest[0] = report;
            window.setMessage(t("Проверено: ", "Tested: ") + report.delays.size() + t(", работают: ", ", working: ") + report.alive());
        }, null, result -> {
            if (id != task) return;
            stop();
            activity.dismissPreview();
            activity.refresh();
            if (latest[0] == null) activity.notice(t("Проверка не удалась", "The test failed"));
            else if (sites) showSites(latest[0]);
            else {
                last = latest[0];
                tested = keys(state);
                pick();
            }
        });
        new Thread(session).start();
    }

    private void showSites(OpenNodes.Report report) {
        if (!ready()) return;
        StringBuilder text = new StringBuilder();
        for (int i = 0; i < Health.SITES.length; i++) {
            int delay = report.delays.getOrDefault(i, 0);
            text.append(Health.SITES[i]).append(delay == -2 ? t(": начинает открываться и замирает", ": starts to open and freezes")
                : delay <= 0 ? t(": не открывается", ": does not open")
                : (report.forms.getOrDefault(i, 0) == 0 ? t(": открывается и без обхода, ", ": opens without the bypass too, ")
                    : t(": открывается через обход, ", ": opens with the bypass, ")) + delay + t(" мс", " ms")).append('\n');
        }
        if (report.alive() < Health.SITES.length) text.append(t("\nЧто не открылось, то закрыто по адресу или сильнее. Для этого нужен ключ.",
            "\nA site that does not open is closed by address or more strictly. It needs a key."));
        open(new AlertDialog.Builder(activity).setTitle(t("Проверка без сервера", "Test without a server")).setMessage(text)
            .setPositiveButton(t("Понятно", "Got it"), null));
    }

    /** Tested nodes first, the fastest on top. */
    private void pick() {
        if (!ready()) return;
        OpenNodes state = store.state;
        OpenNodes.Report report = keys(state).equals(tested) ? last : null;
        List<Integer> order = new ArrayList<>();
        for (int i = 0; i < state.nodes.size(); i++) order.add(i);
        if (report != null) order.sort(java.util.Comparator.comparingInt(i -> {
            int delay = report.delays.getOrDefault(i, 0);
            return delay > 0 ? delay : Integer.MAX_VALUE;
        }));
        CharSequence[] rows = new CharSequence[order.size()];
        int checked = -1;
        for (int row = 0; row < rows.length; row++) {
            int index = order.get(row);
            OpenNodes.Node node = state.nodes.get(index);
            Integer delay = report == null ? null : report.delays.get(index);
            SpannableStringBuilder text = new SpannableStringBuilder(node.name);
            int from = text.length();
            text.append("\n").append(node.detail()).append(delay == null ? "" : delay > 0 ? " · " + delay + t(" мс", " ms")
                : delay == 0 ? t(" · не отвечает", " · no answer") : t(" · не поддерживается", " · not supported"));
            text.setSpan(new RelativeSizeSpan(0.8f), from, text.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            text.setSpan(new ForegroundColorSpan(activity.mutedColor()), from, text.length(), Spanned.SPAN_EXCLUSIVE_EXCLUSIVE);
            rows[row] = text;
            if (index == state.index()) checked = row;
        }
        int[] choice = {checked};
        OpenStore reviewed = store;
        AlertDialog window = open(new AlertDialog.Builder(activity).setTitle(t("Узел", "Node"))
            .setSingleChoiceItems(rows, checked, (d, row) -> choice[0] = row)
            .setNegativeButton(t("Отмена", "Cancel"), null).setNeutralButton(t("Автоматически", "Automatic"), (d, w) -> {
                if (store == reviewed && activity.idle()) save(store.state.choose(OpenNodes.Mode.AUTO, null));
                show();
            }).setPositiveButton(t("Использовать", "Use"), null));
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (choice[0] < 0 || !current(window) || store != reviewed) return;
            activity.dismissPreview();
            save(store.state.choose(OpenNodes.Mode.PICKED, state.nodes.get(order.get(choice[0])).key));
            show();
        });
    }

    private static List<String> keys(OpenNodes state) {
        List<String> keys = new ArrayList<>();
        for (OpenNodes.Node node : state.nodes) keys.add(node.key);
        return keys;
    }

    private void askDetails() {
        if (!ready()) return;
        OpenStore reviewed = store;
        LinearLayout box = column();
        activity.label(box, t("Сайты, которые всегда идут через узлы. Поддомены включены.",
            "Sites that always use the nodes, with their subdomains."), 14);
        EditText sites = field(box, "example.com", 2);
        sites.setText(String.join("\n", store.state.sites));
        activity.label(box, t("Приложения вне VPN: до 8 имён пакетов через запятую. Пригодится банкам и сервисам, "
            + "которые не работают при включённом VPN.", "Apps outside the VPN: up to 8 package names separated by commas. "
            + "Useful for banks and services that refuse to work with a VPN."), 14);
        EditText apps = field(box, "org.example.bank", 1);
        apps.setText(store.state.outside);
        AlertDialog window = open(new AlertDialog.Builder(activity).setTitle(t("Сайты и приложения", "Sites and apps")).setView(box)
            .setNegativeButton(t("Отмена", "Cancel"), null).setPositiveButton(t("Готово", "Done"), null));
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (!current(window) || store != reviewed) return;
            String packages = apps.getText().toString().trim();
            try {
                int names = packages.isEmpty() ? 0 : packages.split(",").length;
                VpnRequest known = VpnRequest.open(store.identity(), packages, activity.getPackageName(),
                    android.os.Process.myUid(), new AndroidApps(activity), 0);
                if (known.count() != names) throw new IllegalArgumentException();
            } catch (IllegalArgumentException invalid) {
                apps.setError(t("Нужны имена установленных приложений через запятую", "Enter names of installed apps separated by commas"));
                return;
            }
            OpenNodes next;
            try { next = store.state.details(sites.getText().toString(), packages); }
            catch (OpenNodes.Failure invalid) {
                sites.setError(t("Нужны имена сайтов, например example.com", "Enter site names such as example.com"));
                return;
            }
            activity.dismissPreview();
            save(next);
            show();
        });
    }

    private void askClear() {
        if (!activity.idle() || activity.preview != null) return;
        AlertDialog window = open(new AlertDialog.Builder(activity)
            .setMessage(t("Удалить узлы, адрес подписки и ключ шифрования с телефона?",
                "Delete the nodes, the subscription address and the encryption key from this phone?"))
            .setNegativeButton(t("Отмена", "Cancel"), null).setPositiveButton(t("Удалить", "Delete"), null));
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (activity.preview != window || !window.isShowing() || !activity.idle()) return;
            activity.dismissPreview();
            try { OpenStore.clear(activity); }
            catch (Exception failed) { activity.notice(t("Не удалось удалить узлы", "The nodes could not be deleted")); }
            load();
        });
    }
}
