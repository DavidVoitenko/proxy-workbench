// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens.keys;

import android.text.Editable;
import android.widget.EditText;
import org.proxyworkbench.vpn.check.Look;
import org.proxyworkbench.vpn.screens.Screen;
import org.proxyworkbench.vpn.servers.Handoff;
import org.proxyworkbench.vpn.servers.OpenNodes;
import org.proxyworkbench.vpn.servers.PoolFile;
import org.proxyworkbench.vpn.state.Problem;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;

/** Opens protected servers from a file or from a series of codes. */
public final class PasswordScreen extends Screen {
    private final PoolFile file;
    private EditText password;

    public PasswordScreen(PoolFile file) { this.file = file; }

    @Override public String saved() { return null; }

    @Override public String title() { return t("password_title"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, "lock", Parts.AMBER);
        p.lead(page, t("password_hint"), true);
        Parts.Field field = p.new Field(page, "lock", t("password"), t("password"), false);
        field.password();
        password = field.edit;
        p.main(page, t("password_open"), this::open);
        p.calm();
    }

    /** The characters without a String that would stay in memory. The field is emptied. */
    static char[] take(EditText field) {
        Editable text = field.getText();
        char[] chars = new char[text.length()];
        text.getChars(0, chars.length, chars, 0);
        text.clear();
        // The app makes passwords of digits. Read out and typed on a Persian or Arabic keyboard, they are other characters.
        boolean digits = true;
        for (char c : chars) digits &= Character.isDigit(c) || c == '-' || c == ' ';
        for (int i = 0; digits && i < chars.length; i++) if (Character.isDigit(chars[i])) chars[i] = (char) ('0' + Character.digit(chars[i], 10));
        return chars;
    }

    private void open() {
        if (working()) return;
        if (password.length() == 0) {
            Ui.missing(password);
            return;
        }
        char[] typed = take(password);
        password.setEnabled(false);
        run(() -> {
            // A printed password may come with other spaces, dashes or similar letters.
            for (char[] spelling : Handoff.spellings(typed)) {
                try { return OpenNodes.parse(file.version == 2 ? file.unlockOpen(spelling) : file.unlock(spelling).text); }
                catch (java.security.GeneralSecurityException wrong) { /* The next spelling. */ }
                catch (IllegalArgumentException broken) {
                    if (broken instanceof OpenNodes.Failure) throw broken;
                }
            }
            throw new OpenNodes.Failure("wrong_password");
        }, null, new Look.Answer<OpenNodes.Import>() {
            @Override public void done(OpenNodes.Import list) { app.replace(new ReviewScreen(list, null)); }
            @Override public void failed(String code) {
                redraw();
                app.say(Problem.text(code), Ui.BAD);
            }
        });
        app.say(t("password_checking"), Ui.IDLE);
    }

    @Override public void leave() {
        super.leave();
        if (password != null) password.setEnabled(true);
    }
}
