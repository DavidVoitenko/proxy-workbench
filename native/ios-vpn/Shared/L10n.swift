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
        if locale.language.languageCode?.identifier == "ru" {
            let short = ["US": "США", "GB": "Великобритания", "AE": "ОАЭ",
                         "ZA": "ЮАР", "KR": "Южная Корея", "CZ": "Чехия", "MD": "Молдова"]
            if let name = short[upper] { return name }
        }
        let name = locale.localizedString(forRegionCode: upper) ?? upper
        return name.replacingOccurrences(of: "Соединенные", with: "Соединённые")
            .replacingOccurrences(of: "Объединенные", with: "Объединённые")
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

    public static func formatBytes(_ bytes: UInt64, bundle: Bundle = .main) -> String {
        let mb = Double(bytes) / 1_048_576
        if mb >= 1024 {
            return t("ui_size_gb", (mb / 1024).formatted(.number.precision(.fractionLength(1))), bundle: bundle)
        }
        return t(mb >= 1 ? "size_mb" : "size_kb",
                 (mb >= 1 ? mb : mb * 1024).formatted(.number.precision(.fractionLength(0))), bundle: bundle)
    }

    public static func formatMbps(_ mbps: Double, bundle: Bundle = .main) -> String {
        let speed = max(0, mbps)
        let number = speed.formatted(.number.precision(.fractionLength(speed >= 10 ? 0 : 1)))
        return t("rate_mbit", number, bundle: bundle)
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
