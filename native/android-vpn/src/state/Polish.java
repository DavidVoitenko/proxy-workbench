// SPDX-License-Identifier: GPL-3.0-only
package org.proxyworkbench.vpn.state;

import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import org.proxyworkbench.vpn.search.Countries;
import org.proxyworkbench.vpn.search.Finds;

/** Pure helpers for country/server ordering, signal bars, and quiet bottom scene eligibility. No Android imports. */
public final class Polish {
    private Polish() { }

    /** Returns an unmodifiable copy with the country in use moved to index 0, keeping relative order for the rest. */
    public static List<Countries.Country> orderCountries(List<Countries.Country> list, String inUseCode) {
        if (list == null || list.isEmpty()) return Collections.emptyList();
        if (inUseCode == null || inUseCode.isEmpty()) return Collections.unmodifiableList(new ArrayList<>(list));
        int found = -1;
        for (int i = 0; i < list.size(); i++) {
            Countries.Country item = list.get(i);
            if (item != null && inUseCode.equals(item.code)) {
                found = i;
                break;
            }
        }
        if (found <= 0) return Collections.unmodifiableList(new ArrayList<>(list));
        List<Countries.Country> result = new ArrayList<>(list.size());
        result.add(list.get(found));
        for (int i = 0; i < list.size(); i++) {
            if (i != found) result.add(list.get(i));
        }
        return Collections.unmodifiableList(result);
    }

    /** Returns an unmodifiable copy with the server currently in use moved to index 0. */
    public static List<Finds.Found> orderServers(List<Finds.Found> servers, String usingKey) {
        if (servers == null || servers.isEmpty()) return Collections.emptyList();
        if (usingKey == null || usingKey.isEmpty()) return Collections.unmodifiableList(new ArrayList<>(servers));
        int found = -1;
        for (int i = 0; i < servers.size(); i++) {
            Finds.Found item = servers.get(i);
            if (item != null && item.node != null && usingKey.equals(item.node.key)) {
                found = i;
                break;
            }
        }
        if (found <= 0) return Collections.unmodifiableList(new ArrayList<>(servers));
        List<Finds.Found> result = new ArrayList<>(servers.size());
        result.add(servers.get(found));
        for (int i = 0; i < servers.size(); i++) {
            if (i != found) result.add(servers.get(i));
        }
        return Collections.unmodifiableList(result);
    }

    /** Signal bar count out of 4 for a measured speed class. */
    public static int signalBars(Countries.Speed speed) {
        if (speed == null) return 0;
        switch (speed) {
            case FAST: return 4;
            case NORMAL: return 3;
            case SLOW: return 1;
            default: return 0;
        }
    }

    /** Whether a quiet decorative bottom scene has room without crowding content, big fonts, low screens, TV, or keyboard. */
    public static boolean showQuietScene(int availableHeightDp, int screenHeightDp, float fontScale, boolean tv, boolean keyboardOpen) {
        return availableHeightDp >= 170 && screenHeightDp >= 700 && fontScale <= 1.35f && !tv && !keyboardOpen;
    }

    /** Existing art name for the quiet bottom scene on short sub-pages, or null when a page should not show one. */
    public static String quietArt(String screenSimpleName) {
        if (screenSimpleName == null || screenSimpleName.isEmpty()) return null;
        switch (screenSimpleName) {
            case "HomeScreen":
            case "CountriesScreen":
            case "MoreScreen":
            case "WelcomeScreen":
            case "LinkScreen":
            case "CardScreen":
            case "FirstScreen":
            case "ScanScreen":
            case "SignInScreen":
            case "TestScreen":
            case "ReportScreen":
            case "RiskScreen":
            case "AppsScreen":
            case "LicencesScreen":
            case "ExpertScreen":
            case "KeysScreen":
            case "PoolScreen":
            case "GiveScreen":
            case "ReviewScreen":
            case "PlacesScreen":
            case "ClosedNetScreen":
            case "OpensScreen":
            case "ServicesScreen":
            case "ShareVpnScreen":
            case "GamesScreen":
                return null;
            case "SupportScreen":
            case "HowScreen":
            case "ProjectScreen":
            case "LanguageScreen":
                return "welcome";
            case "WhyScreen":
            case "ConnectionScreen":
            case "HealthScreen":
            case "RoutesScreen":
            case "MustScreen":
                return "open";
            case "ShieldScreen":
            case "ProxiesScreen":
            case "AddScreen":
            case "UpdateScreen":
            case "RotateScreen":
            case "AutoScreen":
            case "TorScreen":
            case "WarpScreen":
            case "SafetyScreen":
            case "ServerScreen":
            case "KeyScreen":
            case "LoadScreen":
            case "PasswordScreen":
                return "server";
            case "CountryScreen":
                return "empty";
            case "NoKeyScreen":
            case "EntryScreen":
            case "ReceiveScreen":
            case "KitScreen":
            case "FamilyScreen":
            case "MovedScreen":
                return "gift";
            default:
                return "welcome";
        }
    }
}
