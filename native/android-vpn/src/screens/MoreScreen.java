// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.keys.GiveScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.keys.PoolScreen;
import org.proxyworkbench.vpn.screens.keys.ReceiveScreen;
import org.proxyworkbench.vpn.screens.keys.ScanScreen;
import org.proxyworkbench.vpn.screens.settings.AppsScreen;
import org.proxyworkbench.vpn.screens.settings.AutoScreen;
import org.proxyworkbench.vpn.screens.settings.ExpertScreen;
import org.proxyworkbench.vpn.screens.settings.LanguageScreen;
import org.proxyworkbench.vpn.screens.settings.LicencesScreen;
import org.proxyworkbench.vpn.screens.settings.MustScreen;
import org.proxyworkbench.vpn.screens.settings.RoutesScreen;
import org.proxyworkbench.vpn.screens.settings.SafetyScreen;
import org.proxyworkbench.vpn.screens.settings.ServicesScreen;
import org.proxyworkbench.vpn.screens.settings.ShieldScreen;
import org.proxyworkbench.vpn.screens.settings.TorScreen;
import org.proxyworkbench.vpn.screens.settings.UpdateScreen;
import org.proxyworkbench.vpn.screens.settings.WarpScreen;
import org.proxyworkbench.vpn.search.NetState;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** Everything that the main page does not need. The first card is for somebody else. */
public final class MoreScreen extends Screen {
    @Override public String title() { return t("more"); }

    @Override public void build() {
        Parts p = new Parts(this);
        p.head(title(), false, false);
        share(p);
        // Only what everybody understands, read by its headings. Whatever else the app can do stands on the page for experienced people.
        LinearLayout check = group(p, "more_check");
        if (TunnelService.active < 0 || TunnelService.openSession()) // the private pool has checks of its own
            slim(p, p.row(check, "gauge", Parts.GREEN, t("check_title"), () -> app.open(new ConnectionScreen())));
        slim(p, p.row(check, "globe", Parts.AMBER, t("site_title"), () -> app.open(new WhyScreen())));

        LinearLayout way = group(p, "more_connection");
        int own = Model.ownServers(app);
        slim(p, p.row(way, "server", Parts.BLUE, t("help_own_server"), "", own > 0 ? Lang.number(own) : "", () -> app.open(new AddScreen())));
        NetState.Kind net = ClosedNetScreen.networkState(app);
        ReserveKeeper.Status reserve = ReserveKeeper.status(app);
        slim(p, p.row(way, "wifi", net == NetState.Kind.APPROVED_ONLY ? Parts.AMBER : Parts.AZURE, t("closed_title"),
            NetState.moreSummary(net, reserve.count, reserve.running), "", () -> app.open(new ClosedNetScreen())));
        slim(p, p.row(way, "swap", Parts.GREEN, t("proxies_title"), () -> app.open(new ProxiesScreen())));
        slim(p, p.row(way, "spark", Parts.PURPLE, t("ai_title"), () -> app.open(new ServicesScreen())));
        slim(p, p.row(way, "apps", Parts.PINK, t("more_apps"), () -> app.open(new AppsScreen())));

        LinearLayout phone = group(p, "more_phone");
        slim(p, p.row(phone, "power", Parts.GREEN, t("auto_title"), () -> app.open(new AutoScreen())));
        slim(p, p.row(phone, "language", Parts.PINK, t("look_title"), () -> app.open(new LanguageScreen())));
        if (AutoUpdate.known(app) != null) slim(p, p.row(phone, "update", Parts.AMBER, t("menu_update"), "", t("update_badge"), () -> app.open(new UpdateScreen())));

        LinearLayout rest = p.group(page);
        slim(p, p.row(rest, "help", Parts.AZURE, t("support_title"), () -> app.open(new SupportScreen())));
        slim(p, p.row(rest, "star", Parts.AMBER, t("project_title"), () -> app.open(new ProjectScreen())));
        slim(p, p.row(rest, "code", Parts.BLUE, t("expert_title"), () -> app.open(new ExpertScreen())));
    }

    private LinearLayout group(Parts p, String title) {
        p.section(page, t(title));
        return p.group(page);
    }

    /** Rows of a group stand closer than those of other pages, because there are many. */
    private static void slim(Parts p, LinearLayout row) {
        row.setMinimumHeight(p.dp(60));
        row.setPadding(row.getPaddingLeft(), p.dp(8), row.getPaddingRight(), p.dp(8));
    }

    /** The emerald card. The phones lie on it and reach a little over its edge. */
    private void share(Parts p) {
        LinearLayout card = new LinearLayout(app);
        boolean stack = p.large();
        card.setOrientation(stack ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPaddingRelative(p.dp(20), p.dp(16), p.dp(stack ? 20 : 12), p.dp(16));
        card.setMinimumHeight(p.dp(152));
        card.setBackground(new Parts.Pane(p, Parts.Pane.PROMO, 26, null));
        card.setClipChildren(false);
        card.setClipToPadding(false);
        LinearLayout words = new LinearLayout(app);
        words.setOrientation(LinearLayout.VERTICAL);
        card.addView(words, stack ? Ui.wide(0) : Ui.share());
        TextView title = p.words(words, t("share_title"), p.narrow() ? 21 : 24, 700, 0xFFFFFFFF);
        title.setLetterSpacing(Lang.spacing(-.012f));
        title.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        Parts.whole(title);
        TextView hint = p.words(words, t("share_hint"), 16, 400, 0xFFD5F7E8);
        hint.setPadding(0, p.dp(9), 0, 0);
        hint.setLineSpacing(0, 1.12f);
        hint.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        ImageView phones = p.art(card, "share", p.narrow() ? 104 : 142);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(stack ? -1 : p.dp(p.narrow() ? 116 : 142), p.dp(p.narrow() ? 104 : 142));
        phones.setLayoutParams(place);
        p.press(card, 26, () -> app.open(new LinkScreen()));
        LinearLayout.LayoutParams wide = Ui.wide(p.dp(4));
        wide.bottomMargin = p.dp(8);
        page.addView(card, wide);
        card.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        card.setContentDescription(Lang.join(t("share_title") + ".", t("share_hint")));
        p.appear(card);
    }

    /** Pages that are restored after a change of the language, the theme or the font. The others hold somebody's data. */
    public static Screen page(String name) {
        switch (name) {
            case "FirstScreen": return new FirstScreen();
            case "MoreScreen": return new MoreScreen();
            case "AddScreen": return new AddScreen();
            case "NoKeyScreen": return new NoKeyScreen();
            case "KeysScreen": return new KeysScreen();
            case "RoutesScreen": return new RoutesScreen();
            case "MustScreen": return new MustScreen();
            case "ShieldScreen": return new ShieldScreen();
            case "SafetyScreen": return new SafetyScreen();
            case "WhyScreen": return new WhyScreen();
            case "GiveScreen": return new GiveScreen(null);
            case "LinkScreen": return new LinkScreen();
            case "ProjectScreen": return new ProjectScreen();
            case "ReportScreen": return new ReportScreen();
            case "UpdateScreen": return new UpdateScreen();
            case "ReceiveScreen": return new ReceiveScreen(null);
            case "EntryScreen": return new EntryScreen(null);
            case "ScanScreen": return new ScanScreen(null);
            case "AppsScreen": return new AppsScreen();
            case "AutoScreen": return new AutoScreen();
            case "LanguageScreen": return new LanguageScreen();
            case "ServicesScreen": return new ServicesScreen();
            case "SupportScreen": return new SupportScreen();
            case "HowScreen": return new HowScreen();
            case "RiskScreen": return new RiskScreen();
            case "LicencesScreen": return new LicencesScreen();
            case "ExpertScreen": return new ExpertScreen();
            case "ConnectionScreen": return new ConnectionScreen();
            case "ClosedNetScreen": return new ClosedNetScreen();
            case "PoolScreen": return new PoolScreen();
            case "ProxiesScreen": return new ProxiesScreen();
            case "TorScreen": return new TorScreen();
            case "WarpScreen": return new WarpScreen();
            default: return null;
        }
    }
}
