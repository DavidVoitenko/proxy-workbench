// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.screens;

import android.view.Gravity;
import android.view.View;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.TextView;
import org.proxyworkbench.vpn.DiscreetStore;
import org.proxyworkbench.vpn.TunnelService;
import org.proxyworkbench.vpn.screens.keys.AddScreen;
import org.proxyworkbench.vpn.screens.keys.FamilyScreen;
import org.proxyworkbench.vpn.screens.keys.GiveScreen;
import org.proxyworkbench.vpn.screens.keys.KeysScreen;
import org.proxyworkbench.vpn.screens.keys.PoolScreen;
import org.proxyworkbench.vpn.screens.keys.ReceiveScreen;
import org.proxyworkbench.vpn.screens.keys.ScanScreen;
import org.proxyworkbench.vpn.screens.settings.AppsScreen;
import org.proxyworkbench.vpn.screens.settings.AutoNetScreen;
import org.proxyworkbench.vpn.screens.settings.AutoScreen;
import org.proxyworkbench.vpn.screens.settings.ExpertScreen;
import org.proxyworkbench.vpn.screens.settings.LanguageScreen;
import org.proxyworkbench.vpn.screens.settings.LifeScreen;
import org.proxyworkbench.vpn.screens.settings.LicencesScreen;
import org.proxyworkbench.vpn.screens.settings.MustScreen;
import org.proxyworkbench.vpn.screens.settings.PhoneScreen;
import org.proxyworkbench.vpn.screens.settings.QuietScreen;
import org.proxyworkbench.vpn.screens.settings.RotateScreen;
import org.proxyworkbench.vpn.screens.settings.RoutesScreen;
import org.proxyworkbench.vpn.screens.settings.SafetyScreen;
import org.proxyworkbench.vpn.screens.settings.ServicesScreen;
import org.proxyworkbench.vpn.screens.settings.ShieldScreen;
import org.proxyworkbench.vpn.screens.settings.TorScreen;
import org.proxyworkbench.vpn.screens.settings.UpdateScreen;
import org.proxyworkbench.vpn.screens.settings.WarpScreen;
import org.proxyworkbench.vpn.search.NetState;
import org.proxyworkbench.vpn.search.ReserveKeeper;
import org.proxyworkbench.vpn.search.Shield;
import org.proxyworkbench.vpn.session.Beside;
import org.proxyworkbench.vpn.state.Lang;
import org.proxyworkbench.vpn.state.Model;
import org.proxyworkbench.vpn.ui.Parts;
import org.proxyworkbench.vpn.ui.Ui;
import org.proxyworkbench.vpn.update.AutoUpdate;

/** Everything that the main page does not need. The first card is for somebody else. */
public final class MoreScreen extends Screen {
    @Override public String title() { return t("more"); }

    @Override public void build() {
        Parts p = new Parts(this).steady();
        p.head(title(), false, false);
        share(p);
        // Only what everybody understands, read by its headings. Whatever else the app can do stands on the page for experienced people.
        LinearLayout check = group(p, "more_check");
        if (TunnelService.active < 0 || TunnelService.openSession()) // the private pool has checks of its own
            p.row(check, "gauge", Parts.GREEN, t("check_title"), () -> app.open(new ConnectionScreen()));
        p.row(check, "check", Parts.AZURE, t("opens_title"), () -> app.open(new OpensScreen()));
        p.row(check, "globe", Parts.AMBER, t("site_title"), () -> app.open(new WhyScreen()));
        p.row(check, "clock", Parts.BLUE, t("daily_ev_title"), () -> app.open(new EventsScreen()));
        p.row(check, "down", Parts.GREEN, t("daily_use_title"), () -> app.open(new TrafficScreen()));

        LinearLayout use = group(p, "ui_more_purpose");
        p.row(use, "spark", Parts.PURPLE, t("ai_title"), () -> app.open(new ServicesScreen()));
        p.row(use, "call", Parts.GREEN, t("games_title"), () -> app.open(new GamesScreen()));
        p.row(use, "apps", Parts.PINK, t("more_apps"), () -> app.open(new AppsScreen()));

        LinearLayout way = group(p, "more_connection");
        Shield.Level level = Shield.level(app);
        p.row(way, "guard", Parts.GREEN, t("seal_page"), t("seal_page_hint"),
            t(level == Shield.Level.SEALED ? "seal_name" : level == Shield.Level.TWO ? "guard_two" : "guard_one"), () -> app.open(new ShieldScreen()));
        int own = Model.ownServers(app);
        p.row(way, "server", Parts.BLUE, t("help_own_server"), "", own > 0 ? Lang.number(own) : "", () -> app.open(new AddScreen()));
        NetState.Kind net = ClosedNetScreen.networkState(app);
        ReserveKeeper.Status reserve = ReserveKeeper.status(app);
        p.row(way, "wifi", net == NetState.Kind.APPROVED_ONLY ? Parts.AMBER : Parts.AZURE, t("closed_title"),
            NetState.moreSummary(net, reserve.count, reserve.running), "", () -> app.open(new ClosedNetScreen()));
        p.row(way, "phone", Parts.PURPLE, t("beside_title"), Beside.moreSummary(TunnelService.beside()), "", () -> app.open(new ShareVpnScreen()));
        p.row(way, "swap", Parts.GREEN, t("proxies_title"), () -> app.open(new ProxiesScreen()));

        LinearLayout phone = group(p, "more_phone");
        p.row(phone, "apps", Parts.GREEN, t("phone_options"), () -> app.open(new PhoneScreen()));
        p.row(phone, "phone", Parts.AZURE, t("move_title"), () -> app.open(new MoveScreen()));
        p.row(phone, "power", Parts.GREEN, t("auto_title"), () -> app.open(new AutoScreen()));
        p.row(phone, "lock", Parts.PURPLE, t("discreet_title"), DiscreetStore.summary(app), "", () -> app.open(new QuietScreen()));
        p.row(phone, "language", Parts.PINK, t("look_title"), () -> app.open(new LanguageScreen()));
        if (AutoUpdate.known(app) != null) p.row(phone, "update", Parts.AMBER, t("menu_update"), "", t("update_badge"), () -> app.open(new UpdateScreen()));

        LinearLayout rest = p.group(page);
        p.row(rest, "help", Parts.AZURE, t("support_title"), () -> app.open(new SupportScreen()));
        p.row(rest, "mail", Parts.GREEN, t("write_button"), () -> app.open(new WriteScreen()));
        p.row(rest, "star", Parts.AMBER, t("project_title"), () -> app.open(new ProjectScreen()));
        p.row(rest, "code", Parts.BLUE, t("expert_title"), () -> app.open(new ExpertScreen()));
    }

    private LinearLayout group(Parts p, String title) {
        p.section(page, t(title));
        return p.group(page);
    }

    /** The emerald card. The phones lie on it and reach a little over its edge. */
    private void share(Parts p) {
        LinearLayout card = new LinearLayout(app);
        boolean stack = p.large() || (p.narrow() && app.getResources().getConfiguration().fontScale >= 1.25f);
        boolean tight = p.narrow() || p.shortScreen();
        card.setOrientation(stack ? LinearLayout.VERTICAL : LinearLayout.HORIZONTAL);
        card.setGravity(Gravity.CENTER_VERTICAL);
        card.setPadding(p.dp(16), p.dp(16), p.dp(16), p.dp(16));
        card.setMinimumHeight(p.dp(tight ? 112 : 128));
        card.setBackground(new Parts.Pane(p, Parts.Pane.PROMO, Ui.RADIUS_CARD, null));
        card.setClipChildren(false);
        card.setClipToPadding(false);
        LinearLayout words = new LinearLayout(app);
        words.setOrientation(LinearLayout.VERTICAL);
        card.addView(words, stack ? Ui.wide(0) : Ui.share());
        TextView title = p.words(words, t("share_title"), tight ? 19 : 21, 700, 0xFFFFFFFF);
        title.setLetterSpacing(Lang.spacing(-.012f));
        title.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        Parts.whole(title);
        TextView hint = p.words(words, t("share_hint"), 15, 400, 0xFFD5F7E8);
        hint.setPadding(0, p.dp(8), 0, 0);
        hint.setLineSpacing(0, 1.15f);
        hint.setBreakStrategy(android.text.Layout.BREAK_STRATEGY_BALANCED);
        int artH = tight ? 88 : 104;
        ImageView phones = p.art(card, "share", artH);
        LinearLayout.LayoutParams place = new LinearLayout.LayoutParams(stack ? -1 : p.dp(tight ? 96 : 112), p.dp(artH));
        if (!stack) place.setMarginStart(p.dp(12));
        else place.topMargin = p.dp(12);
        phones.setLayoutParams(place);
        p.press(card, Ui.RADIUS_CARD, () -> app.open(new LinkScreen()));
        page.addView(card, Ui.wide(p.dp(12)));
        card.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_YES);
        card.setContentDescription(Lang.join(t("share_title") + ".", t("share_hint")));
    }

    /** Pages that are restored after a change of the language, the theme or the font. The others hold somebody's data. */
    public static Screen page(String name) {
        switch (name) {
            case "FirstScreen": return new FirstScreen();
            case "MoreScreen": return new MoreScreen();
            case "MoveScreen": return new MoveScreen();
            case "AddScreen": return new AddScreen();
            case "NoKeyScreen": return new NoKeyScreen();
            case "KeysScreen": return new KeysScreen();
            case "RoutesScreen": return new RoutesScreen();
            case "RotateScreen": return new RotateScreen();
            case "AwayScreen": return new AwayScreen();
            case "EventsScreen": return new EventsScreen();
            case "TrafficScreen": return new TrafficScreen();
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
            case "FamilyScreen": return new FamilyScreen(null);
            case "EntryScreen": return new EntryScreen(null);
            case "ScanScreen": return new ScanScreen(null);
            case "AppsScreen": return new AppsScreen();
            case "AutoNetScreen": return new AutoNetScreen();
            case "AutoScreen": return new AutoScreen();
            case "LifeScreen": return new LifeScreen();
            case "LanguageScreen": return new LanguageScreen();
            case "ServicesScreen": return new ServicesScreen();
            case "SupportScreen": return new SupportScreen();
            case "HealthScreen": return new HealthScreen();
            case "HowScreen": return new HowScreen();
            case "OpensScreen": return new OpensScreen();
            case "ShareVpnScreen": return new ShareVpnScreen();
            case "GamesScreen": return new GamesScreen();
            case "TaskScreen": return new TaskScreen();
            case "RiskScreen": return new RiskScreen();
            case "LicencesScreen": return new LicencesScreen();
            case "ExpertScreen": return new ExpertScreen();
            case "ConnectionScreen": return new ConnectionScreen();
            case "ClosedNetScreen": return new ClosedNetScreen();
            case "PoolScreen": return new PoolScreen();
            case "ProxiesScreen": return new ProxiesScreen();
            case "TorScreen": return new TorScreen();
            case "WarpScreen": return new WarpScreen();
            case "PhoneScreen": return new PhoneScreen();
            case "QuietScreen": return new QuietScreen();
            default: return HelpTreeScreen.restored(name);
        }
    }
}
