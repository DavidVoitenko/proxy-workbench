// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.content.Intent;
import android.graphics.Typeface;
import android.net.Uri;
import android.os.Build;
import android.text.InputType;
import android.view.View;
import android.view.inputmethod.EditorInfo;
import android.widget.LinearLayout;
import android.widget.TextView;
import java.io.IOException;
import java.util.EnumMap;
import java.util.Map;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.check.SelfCheck;
import org.proxyworkbench.vpn.search.AutoRun;
import org.proxyworkbench.vpn.search.AutoWay;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.state.Crash;
import org.proxyworkbench.vpn.state.Invite;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.state.Project;
import org.proxyworkbench.vpn.state.SupportReport;
import org.proxyworkbench.vpn.state.Trouble;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Shows the exact text to copy before anything leaves the phone. Sends nothing by itself. */
public final class WriteScreen extends Screen {
    private final Trouble.Reason reason;
    private final String pressed;
    private final SelfCheck.Report selfCheck;
    private String typed = "";
    private String report = "";

    public WriteScreen() { this(null, "more", null); }

    public WriteScreen(Trouble.Reason reason, String pressed) { this(reason, pressed, null); }

    public WriteScreen(Trouble.Reason reason, String pressed, SelfCheck.Report selfCheck) {
        this.reason = reason;
        this.pressed = pressed;
        this.selfCheck = selfCheck;
    }

    @Override public String saved() { return null; }

    @Override public String title() { return t("write_title"); }

    private Project.Contacts contacts() {
        try {
            return Project.parseContacts(ReserveKeeper.asset(app, Project.CONTACTS_FILE));
        } catch (IOException | RuntimeException missing) {
            return Project.parseContacts("");
        }
    }

    private String buildReport() {
        SupportReport.Input in = new SupportReport.Input();
        in.appVersion = app.version();
        in.androidRelease = Build.VERSION.RELEASE;
        in.sdkInt = Build.VERSION.SDK_INT;
        in.pressed = pressed;
        in.reason = reason != null ? reason : Model.now(app).reason;
        in.netKind = ClosedNetScreen.networkState(app);
        in.link = Look.link(app);
        AutoWay view = AutoRun.view();
        Map<AutoWay.Way, AutoWay.Mark> ways = new EnumMap<>(AutoWay.Way.class);
        for (AutoWay.Way way : AutoWay.Way.values()) ways.put(way, view.mark(way));
        in.ways = ways;
        in.selfCheck = selfCheck;
        in.crashText = Crash.text(app);
        return SupportReport.build(in);
    }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, true);
        report = buildReport();
        Project.Contacts contacts = contacts();

        Parts.Field note = p.new Field(page, "mail", t("write_question"), "", false);
        note.edit.setSingleLine(false);
        note.edit.setMinLines(3);
        note.edit.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_MULTI_LINE | InputType.TYPE_TEXT_FLAG_CAP_SENTENCES);
        note.edit.setImeOptions(EditorInfo.IME_ACTION_NONE);
        note.edit.setText(typed);
        note.edit.addTextChangedListener(new android.text.TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(android.text.Editable text) { typed = text.toString(); }
        });
        p.note(page, t("write_no_secrets"));

        p.section(page, t("write_preview_title"));
        p.note(page, t("write_preview_hint"));
        LinearLayout box = p.card(page);
        TextView preview = p.words(box, "", 13, 400, ui.text());
        preview.setTypeface(Typeface.MONOSPACE);
        preview.setTextDirection(View.TEXT_DIRECTION_LTR);
        preview.setTextAlignment(View.TEXT_ALIGNMENT_VIEW_START);
        preview.setText(report);

        boolean hasMail = !contacts.mail.isEmpty();
        if (hasMail) {
            p.main(page, t("write_mail"), () -> {
                String full = SupportReport.combine(typed, report);
                app.copy(full);
                String uri = SupportReport.mailto(contacts.mail, SupportReport.mailSubject(app.version()), typed, report);
                Intent send = new Intent(Intent.ACTION_SENDTO, Uri.parse(uri));
                try {
                    app.startActivity(send);
                } catch (RuntimeException missing) {
                    app.say(t("write_no_mail_app", contacts.mail), Ui.WAIT);
                }
            });
            p.second(page, t("write_telegram"), () -> {
                app.copy(SupportReport.combine(typed, report));
                app.say(t("write_paste_chat"), Ui.GOOD);
                Invite.open(app, contacts.telegram);
            });
        } else {
            p.main(page, t("write_telegram"), () -> {
                app.copy(SupportReport.combine(typed, report));
                app.say(t("write_paste_chat"), Ui.GOOD);
                Invite.open(app, contacts.telegram);
            });
        }
        p.second(page, t("write_github"), () -> {
            app.copy(SupportReport.combine(typed, report));
            app.say(t("write_paste_github"), Ui.GOOD);
            Invite.open(app, contacts.githubDiscussions);
        });
        p.quiet(page, t("write_copy_only"), () -> {
            app.copy(SupportReport.combine(typed, report));
            app.say(t("write_copied_later"), Ui.GOOD);
        });
        p.hint(page, "help", t("write_blocked_note"), Parts.AMBER);
    }
}
