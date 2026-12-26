// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation

/// Localization and country formatting helpers backed by the 24 generated `.lproj` bundles.
public enum L10n {
    public static func t(_ key: String, bundle: Bundle = .main) -> String {
        NSLocalizedString(key, tableName: nil, bundle: bundle, value: key, comment: "")
    }

    public static func t(_ key: String, _ args: CVarArg..., bundle: Bundle = .main) -> String {
        let format = NSLocalizedString(key, tableName: nil, bundle: bundle, value: key, comment: "")
        guard !args.isEmpty else { return format }
        return String(format: format, locale: Locale.current, arguments: args)
    }

    public static func countryName(for code: String, locale: Locale = .current) -> String {
        let upper = code.uppercased()
        return locale.localizedString(forRegionCode: upper) ?? upper
    }

    public static func flagEmoji(for code: String) -> String {
        let upper = code.uppercased()
        guard upper.count == 2 else { return "🌐" }
        var scalars = String.UnicodeScalarView()
        for scalar in upper.unicodeScalars {
            guard (65...90).contains(scalar.value),
                  let flag = UnicodeScalar(0x1F1E6 + (scalar.value - 65)) else {
                return "🌐"
            }
            scalars.append(flag)
        }
        return String(scalars)
    }

    public static func formatBytes(_ bytes: UInt64) -> String {
        let mb = Double(bytes) / (1024.0 * 1024.0)
        if mb >= 1024.0 {
            return String(format: "%.1f GB", mb / 1024.0)
        }
        if mb >= 1.0 {
            return String(format: "%.0f MB", mb)
        }
        let kb = Double(bytes) / 1024.0
        return String(format: "%.0f KB", max(0, kb))
    }

    public static func formatMbps(_ mbps: Double) -> String {
        if mbps >= 10.0 {
            return String(format: "%.0f Mbit/s", mbps)
        }
        return String(format: "%.1f Mbit/s", max(0, mbps))
    }

    public static func formatDuration(seconds: Int) -> String {
        let clamped = max(0, seconds)
        let h = clamped / 3600
        let m = (clamped % 3600) / 60
        let s = clamped % 60
        if h > 0 {
            return String(format: "%02d:%02d:%02d", h, m, s)
        }
        return String(format: "%02d:%02d", m, s)
    }
}
