// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

public struct PWPalette: Sendable {
    public let isDark: Bool

    public var background: Color { isDark ? Color(hex: 0x080C12) : Color(hex: 0xF4F7F8) }
    public var surface: Color { isDark ? Color(hex: 0x0C1518) : Color(hex: 0xFFFFFF) }
    public var surfaceTranslucent: Color {
        isDark ? Color(hex: 0x122320).opacity(0.92) : Color.white.opacity(0.92)
    }
    public var border: Color { isDark ? Color(hex: 0x304642) : Color(hex: 0xDAE3E4) }
    public var text: Color { isDark ? Color(hex: 0xF9FCFB) : Color(hex: 0x0A1F1D) }
    public var muted: Color { isDark ? Color(hex: 0xACBEBD) : Color(hex: 0x4A605E) }
    public var accent: Color { isDark ? Color(hex: 0x36F1B0) : Color(hex: 0x06704E) }
    public var accentDeep: Color { isDark ? Color(hex: 0x0A5A42) : Color(hex: 0x0B8A61) }
    public var accentBright: Color { isDark ? Color(hex: 0x20D093) : Color(hex: 0x10B981) }
    public var warn: Color { isDark ? Color(hex: 0xFAB246) : Color(hex: 0x8A5300) }
    public var warnSurface: Color {
        isDark ? Color(hex: 0x2B2213).opacity(0.88) : Color(hex: 0xFEF6E7)
    }
    public var warnBorder: Color { isDark ? Color(hex: 0x5E471F) : Color(hex: 0xF0D5A0) }
    public var bad: Color { isDark ? Color(hex: 0xFF8DA0) : Color(hex: 0xB61C43) }
    public var badSurface: Color { isDark ? Color(hex: 0x2D1918) : Color(hex: 0xFCEEEE) }
    public var badBorder: Color { isDark ? Color(hex: 0x6E3430) : Color(hex: 0xEAB7B4) }
    public var navBar: Color {
        isDark ? Color(hex: 0x111E22) : Color.white
    }
}

public extension Color {
    init(hex: UInt32, opacity: Double = 1.0) {
        let r = Double((hex >> 16) & 0xFF) / 255.0
        let g = Double((hex >> 8) & 0xFF) / 255.0
        let b = Double(hex & 0xFF) / 255.0
        self.init(.sRGB, red: r, green: g, blue: b, opacity: opacity)
    }
}

public struct AuroraBackdropView: View {
    public let palette: PWPalette
    public let isConnected: Bool

    public init(palette: PWPalette, isConnected: Bool) {
        self.palette = palette
        self.isConnected = isConnected
    }

    public var body: some View {
        GeometryReader { geo in
            let sky = isConnected ? "aurora" : "night"
            let width = max(min(geo.size.width, 760), isConnected ? 545 : 490)
            let height = min(geo.size.height, width * 1.5)
            ZStack(alignment: .top) {
                palette.background
                if let image = palette.artwork(sky) {
                    Image(uiImage: image)
                        .resizable().scaledToFill()
                        .frame(width: width, height: height, alignment: .top)
                        .clipped()
                        .mask(LinearGradient(stops: [
                            .init(color: .clear, location: 0),
                            .init(color: .black.opacity(0.3), location: 0.21),
                            .init(color: .black, location: 0.32),
                            .init(color: .black, location: 0.48),
                            .init(color: .clear, location: 0.75)
                        ], startPoint: .top, endPoint: .bottom))
                }
            }
            .frame(width: geo.size.width, height: geo.size.height, alignment: .top)
            .clipped()
        }
        .ignoresSafeArea()
        .accessibilityHidden(true)
    }
}

extension PWPalette {
    func artwork(_ name: String) -> UIImage? {
        let directory = isDark ? "drawable-night-nodpi" : "drawable-nodpi"
        return UIImage(named: "\(directory)/\(name).webp")
    }
}

public struct SubtleArcBackdropView: View {
    public let palette: PWPalette

    public init(palette: PWPalette) {
        self.palette = palette
    }

    public var body: some View {
        Canvas { context, size in
            let w = size.width
            let h = size.height
            context.fill(Path(CGRect(origin: .zero, size: size)), with: .color(palette.background))

            var topArc = Path()
            topArc.move(to: CGPoint(x: w * 0.55, y: h * 0.14))
            topArc.addQuadCurve(to: CGPoint(x: w * 1.05, y: h * 0.03), control: CGPoint(x: w * 0.8, y: h * 0.09))
            context.stroke(topArc, with: .color(palette.accent.opacity(palette.isDark ? 0.35 : 0.18)), lineWidth: 1.5)

            var bottomArc = Path()
            bottomArc.move(to: CGPoint(x: -w * 0.05, y: h * 0.90))
            bottomArc.addQuadCurve(to: CGPoint(x: w * 1.05, y: h * 0.92), control: CGPoint(x: w * 0.45, y: h * 0.78))
            context.stroke(bottomArc, with: .color(palette.accent.opacity(palette.isDark ? 0.25 : 0.12)), lineWidth: 1.2)
        }
        .ignoresSafeArea()
    }
}

public struct SignalBarsView: View {
    public let tier: SpeedTier
    public let palette: PWPalette

    public init(tier: SpeedTier, palette: PWPalette) {
        self.tier = tier
        self.palette = palette
    }

    public var body: some View {
        VStack(spacing: 3) {
            HStack(alignment: .bottom, spacing: 3) {
                ForEach(1...4, id: \.self) { index in
                    RoundedRectangle(cornerRadius: 2)
                        .fill(index <= tier.signalBars ? barColor : palette.muted.opacity(0.28))
                        .frame(width: 4, height: CGFloat(5 + index * 4))
                }
            }
            Text(labelText)
                .font(.caption2)
                .foregroundStyle(palette.muted)
        }
        .accessibilityElement(children: .ignore)
        .accessibilityLabel(labelText)
    }

    private var barColor: Color {
        switch tier {
        case .fast, .normal: return palette.accent
        case .slow: return palette.warn
        case .unknown: return palette.muted
        }
    }

    private var labelText: String {
        switch tier {
        case .fast: return L10n.t("ios_speed_fast")
        case .normal: return L10n.t("ios_speed_normal")
        case .slow: return L10n.t("ios_speed_slow")
        case .unknown: return L10n.t("face_unchecked")
        }
    }
}

public struct FlagBadgeView: View {
    public let countryCode: String?
    public let size: CGFloat
    public let palette: PWPalette

    public init(countryCode: String?, size: CGFloat = 40, palette: PWPalette) {
        self.countryCode = countryCode
        self.size = size
        self.palette = palette
    }

    public var body: some View {
        ZStack {
            Circle()
                .fill(palette.isDark ? Color(hex: 0x162428) : Color(hex: 0xE6EFEF))
            if let code = countryCode {
                Text(L10n.flagEmoji(for: code))
                    .font(.system(size: size * 0.62))
            } else {
                Image(systemName: "bolt.fill")
                    .font(.system(size: size * 0.44, weight: .bold))
                    .foregroundStyle(palette.accent)
            }
        }
        .frame(width: size, height: size)
        .overlay(Circle().stroke(palette.border.opacity(0.6), lineWidth: 1))
    }
}
