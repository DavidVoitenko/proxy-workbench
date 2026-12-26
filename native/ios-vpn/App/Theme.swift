// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

public struct PWPalette: Sendable {
    public let isDark: Bool

    public var background: Color { isDark ? Color(hex: 0x080C12) : Color(hex: 0xF4F7F8) }
    public var surface: Color { isDark ? Color(hex: 0x0C1518) : Color(hex: 0xFFFFFF) }
    public var surfaceTranslucent: Color {
        isDark ? Color(hex: 0x0C1518).opacity(0.84) : Color.white.opacity(0.92)
    }
    public var border: Color { isDark ? Color(hex: 0x263546) : Color(hex: 0xDAE3E4) }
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
        isDark ? Color(hex: 0x111E22).opacity(0.92) : Color.white.opacity(0.94)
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
        Canvas { context, size in
            let w = size.width
            let h = size.height
            let base = CGRect(origin: .zero, size: size)
            context.fill(Path(base), with: .color(palette.background))

            // Top-right soft emerald glow matching Android screens.
            let glowCenter = CGPoint(x: w * 0.5, y: h * 0.24)
            let glowRadius = max(w, h) * 0.62
            let glowColor = isConnected ? palette.accentBright : palette.accentDeep
            let glowAlpha = palette.isDark ? (isConnected ? 0.42 : 0.22) : (isConnected ? 0.20 : 0.08)
            context.fill(
                Path(ellipseIn: CGRect(x: glowCenter.x - glowRadius, y: glowCenter.y - glowRadius, width: glowRadius * 2, height: glowRadius * 2)),
                with: .radialGradient(
                    Gradient(colors: [glowColor.opacity(glowAlpha), .clear]),
                    center: glowCenter,
                    startRadius: 10,
                    endRadius: glowRadius
                )
            )

            // Secondary aurora ribbon sweeping behind the power button.
            var ribbon = Path()
            ribbon.move(to: CGPoint(x: -w * 0.1, y: h * 0.28))
            ribbon.addCurve(
                to: CGPoint(x: w * 1.1, y: h * 0.16),
                control1: CGPoint(x: w * 0.28, y: h * 0.06),
                control2: CGPoint(x: w * 0.68, y: h * 0.36)
            )
            context.stroke(
                ribbon,
                with: .linearGradient(
                    Gradient(colors: [.clear, palette.accent.opacity(palette.isDark ? 0.28 : 0.14), .clear]),
                    startPoint: CGPoint(x: 0, y: h * 0.2),
                    endPoint: CGPoint(x: w, y: h * 0.2)
                ),
                lineWidth: isConnected ? 62 : 28
            )

            // Minimal mountain ridge silhouette below hero on Home when dark.
            if palette.isDark {
                var ridge = Path()
                ridge.move(to: CGPoint(x: 0, y: h * 0.44))
                ridge.addLine(to: CGPoint(x: w * 0.18, y: h * 0.36))
                ridge.addLine(to: CGPoint(x: w * 0.34, y: h * 0.41))
                ridge.addLine(to: CGPoint(x: w * 0.52, y: h * 0.39))
                ridge.addLine(to: CGPoint(x: w * 0.72, y: h * 0.34))
                ridge.addLine(to: CGPoint(x: w * 0.88, y: h * 0.31))
                ridge.addLine(to: CGPoint(x: w, y: h * 0.38))
                ridge.addLine(to: CGPoint(x: w, y: h * 0.56))
                ridge.addLine(to: CGPoint(x: 0, y: h * 0.56))
                ridge.closeSubpath()
                context.fill(
                    ridge,
                    with: .linearGradient(
                        Gradient(colors: [Color(hex: 0x0A1A1B).opacity(isConnected ? 0.88 : 0.55), palette.background]),
                        startPoint: CGPoint(x: w * 0.5, y: h * 0.31),
                        endPoint: CGPoint(x: w * 0.5, y: h * 0.56)
                    )
                )
            }
        }
        .ignoresSafeArea()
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
