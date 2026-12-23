// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.app.AlertDialog;
import android.net.Uri;
import android.os.SystemClock;
import android.text.InputType;
import android.text.SpannableStringBuilder;
import android.view.View;
import android.widget.Button;
import android.widget.CheckBox;
import android.widget.CompoundButton;
import android.widget.EditText;
import android.widget.LinearLayout;
import android.widget.RadioButton;
import android.widget.RadioGroup;
import android.widget.TextView;
import java.io.InputStream;
import org.proxyworkbench.vpn.MainActivity;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.check.CheckPanel;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.Pool;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.servers.Vault;
import org.proxyworkbench.vpn.session.AndroidApps;
import org.proxyworkbench.vpn.session.Recovery;
import org.proxyworkbench.vpn.session.VpnRequest;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** The private pool of one to eight Trojan servers with a strict DNS check: import, order, check, connection. */
public final class PoolScreen extends Screen {
    private Parts p;
    private LinearLayout card, scope;
    private TextView status, error, selection, title, help;
    private Button connect, cancelSwitch, stop, replace, forget, check, promote, remove;
    private View[] listed; // shown only with a saved pool
    private RadioGroup options;
    private CheckBox backup, cellularOnly, split;
    private EditText packages;
    private CheckPanel checks;
    private Vault vault;
    private boolean unreadable, importing, refreshing;
    private String problem = "";
    private int importId, lastActive = -1, checkedIndex = -1;
    private boolean checkedCellular;
    private Recovery.Change switching;

    @Override public String title() { return t("pool_title"); }

    /** Good, bad or in between, for the card here and on the main page. */
    static int tone() {
        Recovery.Phase phase = TunnelService.phase();
        if (phase == null) return TunnelService.broke() ? Ui.BAD : TunnelService.starting() ? Ui.WAIT : Ui.IDLE;
        switch (phase) {
            case WORKS: return Ui.GOOD;
            case FAILED: case HELD: case HALTED: return Ui.BAD;
            default: return Ui.WAIT;
        }
    }

    @Override public void build() {
        refreshing = true; // the fields are not ready for a refresh before the end of this method
        lastActive = checkedIndex = -1;
        checks = new CheckPanel(app);
        p = new Parts(this);
        p.head(title(), false, true);
        read();
        card = p.card(page);
        status = p.words(card, "", 18, 600, ui.text());
        status.setLineSpacing(0, 1.15f);
        status.setAccessibilityLiveRegion(View.ACCESSIBILITY_LIVE_REGION_POLITE);
        error = ui.message(page, "", Ui.BAD);
        LinearLayout first = ui.column(page), second = ui.column(page);
        connection(vault != null ? first : second);
        file(vault != null ? second : first);
        fill();
        refreshing = false;
        refresh();
    }

    private void read() {
        vault = null;
        unreadable = false;
        try { vault = Vault.load(app); }
        catch (Exception broken) {
            unreadable = true;
            problem = t("pool_unreadable");
        }
    }

    private void file(LinearLayout parent) {
        LinearLayout box = p.card(parent);
        title = head(box, "");
        p.note(box, t("polish_pool_short"));
        replace = p.second(box, "", () -> {
            if (!idle() || unreadable || app.preview != null) return;
            problem = "";
            app.pick("*/*");
        });
        LinearLayout more = p.details(box, false);
        help = p.note(more, t("pool_import_help"));
        p.note(more, t("pool_limits"));
        promote = p.second(box, t("pool_first"), () -> edit(Pool.Edit.MOVE_FIRST));
        remove = p.second(box, t("pool_remove"), () -> edit(Pool.Edit.REMOVE));
        forget = p.second(box, t("pool_delete"), this::askDelete);
    }

    private TextView head(LinearLayout box, String text) {
        TextView view = p.words(box, text, 18, 700, ui.text());
        view.setPadding(0, 0, 0, p.dp(4));
        view.setAccessibilityHeading(true);
        return view;
    }

    private void connection(LinearLayout parent) {
        LinearLayout box = p.card(parent);
        head(box, t("pool_connection"));
        selection = p.note(box, "");
        stop = p.second(box, t("disconnect"), app::disconnect);
        cancelSwitch = p.second(box, t("pool_cancel_switch"), () -> {
            Recovery<?> controls = TunnelService.controls(vault);
            if (controls != null) controls.cancelManual();
        });
        connect = p.second(box, t("connect"), this::request);
        check = p.second(box, t("pool_check"), () -> {
            if (vault == null || !idle() || app.preview != null) return;
            boolean mobileOnly = cellularOnly.isChecked();
            checks.open(vault, mobileOnly, index -> {
                checkedIndex = index;
                checkedCellular = mobileOnly;
                options.check(index + 1);
                app.notice(t("pool_checked_choice", index + 1));
                refresh();
            });
        });
        View line = ui.divider(box);
        TextView servers = head(box, t("pool_servers"));
        options = ui.choices(box);
        options.setOnCheckedChangeListener((group, id) -> { if (!refreshing) refresh(); });
        View end = ui.divider(box);
        backup = ui.check(box, t("pool_backup"), false);
        cellularOnly = ui.check(box, t("pool_mobile_only"), false);
        split = ui.check(box, t("pool_split"), false);
        scope = ui.column(box);
        packages = ui.field(scope, t("pool_packages"), "org.example.app", 1);
        p.note(box, t("pool_traffic"));
        TextView dns = p.note(box, t("pool_dns_note"));
        split.setOnCheckedChangeListener((view, selected) -> {
            if (!selected) {
                packages.setError(null);
                packages.setText("");
            }
            if (!refreshing) refresh();
        });
        cellularOnly.setOnCheckedChangeListener((view, selected) -> {
            checks.stop();
            if (checkedIndex >= 0 && checkedCellular != selected) checkedIndex = -1;
            if (!refreshing) refresh();
        });
        listed = new View[]{line, servers, end, dns};
    }

    private void fill() {
        if (vault == null) return;
        int count = vault.pool.nodes.size();
        for (int i = 0; i < count; i++) ui.choice(options, i + 1, (i + 1) + ". " + vault.pool.nodes.get(i).label());
        int active = TunnelService.openSession() ? -1 : TunnelService.active;
        options.check(active >= 0 && active < count ? active + 1 : 1);
    }

    /** The saved pool has changed, or is no longer the reviewed one. */
    private void reload(String trouble) {
        app.dismissPreview();
        checks.stop();
        app.failure = "";
        problem = trouble;
        redraw();
    }

    private boolean idle() { return app.idle() && !importing && !checks.isOpen(); }

    @Override public void paused() {
        importId++;
        importing = false;
        checkedIndex = -1;
        switching = null;
        if (checks != null) checks.stop();
    }

    @Override public void leave() {
        if (checks != null) checks.stop();
        super.leave();
    }

    @Override public void closed() {
        if (checks != null) checks.stop();
        super.closed();
    }

    // ---- The state of the page ----

    private void show(View view, boolean on) { view.setVisibility(on ? View.VISIBLE : View.GONE); }

    private void button(Button button, boolean shown, boolean works, int style) {
        show(button, shown);
        button.setEnabled(works);
        p.style(button, style);
    }

    private void option(CompoundButton box, boolean shown, boolean works) {
        show(box, shown);
        box.setEnabled(works);
        box.setTextColor(works ? ui.text() : ui.disabled());
    }

    @Override public void refresh() {
        if (refreshing || connect == null) return;
        refreshing = true;
        try {
            boolean open = TunnelService.openSession(), up = TunnelService.active >= 0 && !open;
            boolean busy = app.starting() || importing || open, saved = vault != null, many = saved && vault.pool.nodes.size() > 1;
            Recovery<?> controls = TunnelService.controls(vault);
            if (switching != null && (controls == null || !controls.valid(switching))) app.dismissPreview();
            if (up) {
                problem = "";
                checkedIndex = -1;
            }
            if (up || busy) checks.stop();

            int shown = up ? TunnelService.active : -1;
            if (lastActive != shown) {
                lastActive = shown;
                if (up && saved && shown < vault.pool.nodes.size()) options.check(shown + 1);
                else if (!up) {
                    backup.setChecked(false);
                    cellularOnly.setChecked(false);
                }
            }
            if (up) {
                backup.setChecked(TunnelService.usesBackup);
                cellularOnly.setChecked(TunnelService.usesCellularOnly);
                split.setChecked(false);
            }
            int choice = options.getCheckedRadioButtonId() - 1;
            state(up, open, busy, saved);
            ui.tell(error, !app.failure.isEmpty() ? app.failure : problem, Ui.BAD);
            for (View view : listed) show(view, saved);
            title.setText(t(saved ? "pool_saved" : "pool_import"));
            help.setTextColor(saved ? ui.muted() : ui.text());
            option(backup, many, !up && !busy);
            option(cellularOnly, saved, !up && !busy);
            option(split, saved && !up, !busy);
            show(scope, split.isChecked() && !up);
            packages.setEnabled(!busy);
            for (int i = 0; i < options.getChildCount(); i++) {
                RadioButton row = (RadioButton) options.getChildAt(i);
                row.setEnabled(!busy);
                row.setTextColor(busy ? ui.disabled() : ui.text());
            }
            selected(choice, up, saved);
            connect.setText(t(!up ? "connect" : choice == TunnelService.active ? "pool_reconnect" : "pool_switch"));
            button(connect, true, choice >= 0 && saved && !busy && (!up || controls != null && controls.canSelect()),
                up ? Ui.TONAL : saved ? Ui.PRIMARY : Ui.SECONDARY);
            button(stop, up, true, Ui.DANGER);
            button(cancelSwitch, controls != null && controls.checkingManually(), true, Ui.WARNING);
            button(check, saved && !up, !busy, Ui.SECONDARY);
            button(promote, many, !up && !busy && choice > 0, Ui.SECONDARY);
            button(remove, many, !up && !busy && choice >= 0, Ui.DANGER_OUTLINED);
            replace.setText(t(saved ? "pool_replace" : "pool_open_file"));
            button(replace, true, !up && !busy && !unreadable, saved || unreadable ? Ui.SECONDARY : Ui.PRIMARY);
            button(forget, saved || unreadable, !up && !busy, unreadable ? Ui.DANGER : Ui.DANGER_OUTLINED);
        } finally {
            refreshing = false;
        }
    }

    private void state(boolean up, boolean open, boolean busy, boolean saved) {
        String text = importing ? t("pool_reading") : open ? t("pool_other_mode") : TunnelService.status();
        if (!up && !busy && !TunnelService.broke()) text = Lang.join(text, saved ? t("pool_loaded", vault.pool.nodes.size()) : t("pool_empty"));
        SpannableStringBuilder words = new SpannableStringBuilder(text);
        if (!open) ui.small(words, (saved ? "\nDNS  " + vault.dns : "") + TunnelService.appDetails());
        if (!words.toString().contentEquals(status.getText())) status.setText(words);
        int tone = open ? Ui.IDLE : tone();
        card.setBackground(tone == Ui.IDLE ? new Parts.Pane(p, Parts.Pane.CARD, Ui.RADIUS_CARD, null)
            : new Parts.Pane(p, Parts.Pane.TINTED, Ui.RADIUS_CARD, p.tints()[tone == Ui.GOOD ? Parts.GREEN : tone == Ui.BAD ? Parts.RED : Parts.AMBER]));
    }

    private void selected(int choice, boolean up, boolean saved) {
        selection.setTextColor(ui.text());
        if (!saved) {
            selection.setText(t("pool_no_servers"));
        } else if (choice < 0 || choice >= vault.pool.nodes.size()) {
            selection.setText(t("pool_select"));
        } else {
            String server = (choice + 1) + " · " + vault.pool.nodes.get(choice).label();
            boolean proven = !up && checkedIndex == choice && checkedCellular == cellularOnly.isChecked();
            selection.setText(t(!up ? "pool_selected" : choice == TunnelService.active ? "pool_active" : "pool_next", server)
                + (proven ? "\n" + t("pool_proven") : ""));
            if (proven) selection.setTextColor(ui.good());
        }
    }

    // ---- Changes, each after a review of its own ----

    private AlertDialog review(AlertDialog.Builder builder, String yes, Runnable action) {
        AlertDialog window = app.window(builder.setNegativeButton(t("cancel"), null).setPositiveButton(yes, null));
        window.getButton(AlertDialog.BUTTON_POSITIVE).setOnClickListener(v -> {
            if (app.preview != window || !window.isShowing()) return;
            action.run();
        });
        return window;
    }

    private void askDelete() {
        if (!idle() || app.preview != null || vault == null && !unreadable) return;
        Vault original = vault;
        review(new AlertDialog.Builder(app).setMessage(t("pool_delete_ask")), t("delete"), () -> {
            if (!idle() || vault != original) return;
            String trouble = "";
            try {
                Vault.clear(app);
                app.notice(t("pool_deleted"));
            } catch (Exception failed) { trouble = t("pool_delete_failed"); }
            reload(trouble);
        });
    }

    private void edit(Pool.Edit action) {
        if (!idle() || vault == null || app.preview != null) return;
        Vault original = vault;
        Pool.Change change;
        try { change = original.pool.new Change(options.getCheckedRadioButtonId() - 1, action); }
        catch (IllegalArgumentException invalid) { return; }
        review(new AlertDialog.Builder(app).setTitle(t("pool_change"))
            .setMessage(change.preview + "\nDNS  " + original.dns + "\n\n" + t("pool_change_note")), t("save"), () -> {
            if (vault != original || !idle()) return;
            String trouble = "";
            try {
                Vault.save(app, original, change.result, original.dns);
                app.notice(t("pool_saved_first"));
            } catch (Exception failed) { trouble = t("pool_not_confirmed"); }
            reload(trouble);
        });
    }

    private void switchTo(int index) {
        Recovery<?> controls = TunnelService.controls(vault);
        Recovery.Change change = controls == null ? null : controls.review(index);
        if (change == null) {
            refresh();
            return;
        }
        int from = change.from.index;
        String text = t("pool_switch_from", (from + 1) + "  " + vault.pool.nodes.get(from).label()) + "\n"
            + t("pool_switch_to", (index + 1) + "  " + vault.pool.nodes.get(index).label()) + "\nDNS  " + vault.dns + TunnelService.appDetails()
            + "\n\n" + t("pool_switch_note") + "\n" + mode(controls.cellularOnly, TunnelService.usesBackup);
        AlertDialog window = review(new AlertDialog.Builder(app).setTitle(t("pool_switch_title")).setMessage(text),
            t(from == index ? "pool_retry_number" : "pool_switch_number", index + 1), () -> {
            if (switching != change) return;
            app.dismissPreview();
            if (TunnelService.controls(vault) != controls || options.getCheckedRadioButtonId() != index + 1 || !controls.confirm(change)) {
                refresh();
                app.notice(t("pool_state_changed"));
            }
        });
        switching = change;
        window.setOnDismissListener(d -> {
            if (app.preview == window) app.preview = null;
            if (switching == change) switching = null;
        });
    }

    private String mode(boolean mobile, boolean backups) {
        return Lang.join(t(mobile ? "pool_mode_mobile" : "pool_mode_any"), t(backups ? "pool_mode_backup" : "pool_mode_single"));
    }

    private void request() {
        if (vault == null || app.starting() || app.preview != null) return;
        int index = options.getCheckedRadioButtonId() - 1;
        if (index < 0 || index >= vault.pool.nodes.size()) return;
        if (TunnelService.active >= 0) {
            if (!TunnelService.openSession()) switchTo(index);
            return;
        }
        if (!idle()) return;
        VpnRequest request;
        try {
            request = new VpnRequest(vault.identity(), index, backup.isChecked(), cellularOnly.isChecked(), split.isChecked(),
                packages.getText().toString(), app.getPackageName(), android.os.Process.myUid(), new AndroidApps(app), SystemClock.elapsedRealtime());
        } catch (Exception invalid) {
            packages.setError(t("pool_packages_invalid"));
            packages.requestFocus();
            return;
        }
        packages.setError(null);
        if (!request.split) {
            prepare(request);
            return;
        }
        String text = t("pool_split_note") + "\n\n" + request.names() + "\n\n"
            + t("note_server", (index + 1) + "  " + vault.pool.nodes.get(index).label()) + "\nDNS  " + vault.dns
            + "\n" + mode(request.cellularOnly, request.backup);
        review(new AlertDialog.Builder(app).setTitle(t("pool_split_title")).setMessage(text), t("pool_split_connect"), () -> {
            app.dismissPreview();
            prepare(request);
        });
    }

    private void prepare(VpnRequest request) {
        if (!idle() || vault == null) return;
        try {
            request.confirm(vault.identity(), options.getCheckedRadioButtonId() - 1, backup.isChecked(), cellularOnly.isChecked(),
                split.isChecked(), packages.getText().toString(), SystemClock.elapsedRealtime(), new AndroidApps(app));
        } catch (Exception stale) {
            problem = t("pool_choice_stale");
            refresh();
            return;
        }
        problem = "";
        app.start(request);
    }

    // ---- Import ----

    @Override public void picked(Uri uri) {
        if (!"content".equals(uri.getScheme())) {
            problem = t("pool_file_refused");
            refresh();
            return;
        }
        if (!idle() || unreadable || app.preview != null) return;
        Vault original = vault;
        MainActivity owner = app;
        int id = ++importId;
        importing = true;
        problem = "";
        refresh();
        new Thread(() -> {
            PoolFile found = null;
            try (InputStream input = owner.getContentResolver().openInputStream(uri)) { found = new PoolFile(input); }
            catch (Exception refused) { /* The page reports it. */ }
            PoolFile file = found;
            owner.runOnUiThread(() -> {
                if (id != importId || app.top() != this) return;
                importing = false;
                if (file == null) {
                    problem = t("pool_file_refused");
                    app.notice(problem);
                }
                refresh();
                if (file == null || vault != original || !idle() || app.preview != null) return;
                if (file.open != null || file.version == 2) app.openFile(uri); // keys of the main list
                else if (file.plain == null) unlock(file);
                else confirm(file.plain, false);
            });
        }, "import").start();
    }

    private LinearLayout form() {
        LinearLayout box = ui.column(null);
        box.setPadding(ui.dp(24), ui.dp(12), ui.dp(24), ui.dp(4));
        return box;
    }

    private void unlock(PoolFile file) {
        Vault original = vault;
        LinearLayout box = form();
        EditText password = ui.password(box, t("pool_phrase"));
        AlertDialog window = review(new AlertDialog.Builder(app).setTitle(t("pool_protected")).setMessage(t("pool_phrase_hint")).setView(box),
            t("pool_unlock"), () -> { });
        Button open = window.getButton(AlertDialog.BUTTON_POSITIVE);
        open.setOnClickListener(v -> {
            if (app.preview != window || !window.isShowing() || vault != original || !idle() || !open.isEnabled()) return;
            int count = Character.codePointCount(password.getText(), 0, password.length());
            if (count < 16 || count > 128) {
                password.setError(t("pool_phrase_length"));
                return;
            }
            char[] typed = PasswordScreen.take(password);
            password.setEnabled(false);
            open.setEnabled(false);
            open.setText(t("pool_checking"));
            MainActivity owner = app;
            new Thread(() -> {
                Pool found = null;
                try { found = file.unlock(typed); }
                catch (Exception wrong) { /* The field reports it. */ }
                Pool pool = found;
                owner.runOnUiThread(() -> {
                    if (app.preview != window || !window.isShowing() || vault != original || !idle()) return;
                    if (pool != null) {
                        app.dismissPreview();
                        confirm(pool, true);
                        return;
                    }
                    open.setText(t("pool_unlock"));
                    open.setEnabled(true);
                    password.setEnabled(true);
                    password.setError(t("pool_phrase_wrong"));
                });
            }, "unlock").start();
        });
    }

    private void confirm(Pool pool, boolean encrypted) {
        if (!idle() || app.preview != null) return;
        Vault original = vault;
        StringBuilder text = new StringBuilder(Lang.join(t(encrypted ? "pool_unlocked" : "pool_open_text"), t("pool_owner"))).append('\n');
        for (Pool.Node node : pool.nodes) text.append('\n').append(node.label());
        LinearLayout box = form();
        EditText dns = ui.field(box, t("pool_dns"), "", 1);
        dns.setInputType(InputType.TYPE_CLASS_PHONE);
        if (vault != null) dns.setText(vault.dns);
        review(new AlertDialog.Builder(app).setTitle(t("pool_review")).setMessage(text).setView(box), t("pool_confirm"), () -> {
            if (vault != original || !idle()) return;
            dns.setError(null);
            String trouble = "";
            try {
                Vault.save(app, original, pool, dns.getText().toString());
                app.notice(t("pool_saved_first"));
            } catch (IllegalArgumentException invalid) {
                dns.setError(t("pool_dns_invalid"));
                dns.requestFocus();
                return;
            } catch (Exception failed) { trouble = t("pool_not_confirmed"); }
            reload(trouble);
        });
    }
}
