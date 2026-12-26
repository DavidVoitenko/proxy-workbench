// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

/// Selects server candidates while strictly respecting own-first priority, consent, country, pin, and bans.
public enum FailoverEngine {
    public static let watchedHosts = [
        "wikipedia.org",
        "apple.com",
        "github.com",
        "mozilla.org",
        "microsoft.com",
        "cloudflare.com",
    ]

    public static func candidates(
        ownServers: [ServerNode],
        publicServers: [ServerNode],
        settings: AppSettings,
        excluding transientFailedIDs: Set<String> = []
    ) -> [ServerNode] {
        // Explicit consent gate: stranger servers are never tried when allowPublicServers is false.
        let allowedPublic = settings.allowPublicServers ? publicServers : []
        var combined = ownServers.filter { !$0.origin.isStranger } + allowedPublic.filter { $0.origin.isStranger }

        combined.removeAll { node in
            settings.bannedServerIDs.contains(node.id)
                || settings.bannedPlaces.contains(node.placeKey)
                || transientFailedIDs.contains(node.id)
        }

        // If user pinned a specific server, use only that server (never silently fall over).
        if let pinnedID = settings.pinnedServerID {
            return combined.filter { $0.id == pinnedID }
        }

        // Country filter applies strictly when chosen; own servers still come first within the match.
        if let country = settings.selectedCountryCode?.uppercased(), !country.isEmpty {
            let matching = combined.filter { $0.countryCode == country }
            if !matching.isEmpty {
                combined = matching
            } else {
                // Keep own servers from any country ahead of refusing, never mix unrelated stranger countries.
                combined = combined.filter { !$0.origin.isStranger }
            }
        }

        return combined.sorted { lhs, rhs in
            if lhs.origin.isStranger != rhs.origin.isStranger {
                return !lhs.origin.isStranger
            }
            let ld = lhs.delayMs ?? Int.max
            let rd = rhs.delayMs ?? Int.max
            if ld != rd {
                return ld < rd
            }
            return lhs.id < rhs.id
        }
    }
}
