// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn;

import android.text.Editable;
import android.text.TextWatcher;
import android.widget.Button;

/** A link of a VPN service, or the line of a proxy, for those who type it or want to see it first. */
final class LinkScreen extends Screen {
    private final boolean proxy;
    private String typed = "";

    LinkScreen(boolean proxy) { this.proxy = proxy; }

    @Override String title() { return t(proxy ? "proxy_title" : "link_title"); }

    @Override void build() {
        Parts p = new Parts(this);
        p.head(title(), true, true);
        p.emblem(page, proxy ? "link" : "mail", Parts.GREEN);
        p.lead(page, t(proxy ? "proxy_lead" : "link_lead"), true);
        Parts.Field field = p.new Field(page, "link", title(), proxy ? "socks5://…" : "https://…", true);
        field.edit.setText(typed);
        Button[] next = new Button[1];
        next[0] = p.main(page, t(typed.isEmpty() ? "tile_paste" : "next"), () -> {
            if (typed.isEmpty()) app.clipboard(text -> field.edit.setText(text.trim()));
            else {
                AddScreen.given = true;
                app.take(typed, true);
            }
        });
        field.edit.addTextChangedListener(new TextWatcher() {
            @Override public void beforeTextChanged(CharSequence s, int start, int count, int after) { }
            @Override public void onTextChanged(CharSequence s, int start, int before, int count) { }
            @Override public void afterTextChanged(Editable text) {
                typed = text.toString().trim();
                next[0].setText(t(typed.isEmpty() ? "tile_paste" : "next"));
            }
        });
        p.calm();
    }

    @Override void leave() {
        AddScreen.given = false;
        super.leave();
    }

    @Override void closed() { typed = ""; }
}
