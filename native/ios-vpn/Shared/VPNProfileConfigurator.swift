// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
#if canImport(NetworkExtension)
import NetworkExtension
#endif

/// Pure representation of iOS VPN system settings so On Demand & kill switch rules are testable without NetworkExtension entitlements.
public struct VPNSystemProfile: Equatable, Sendable {
    public let isOnDemandEnabled: Bool
    public let hasConnectOnDemandRule: Bool
    public let includeAllNetworks: Bool
    public let enforceRoutes: Bool
    public let excludeLocalNetworks: Bool

    public init(
        isOnDemandEnabled: Bool,
        hasConnectOnDemandRule: Bool,
        includeAllNetworks: Bool,
        enforceRoutes: Bool,
        excludeLocalNetworks: Bool
    ) {
        self.isOnDemandEnabled = isOnDemandEnabled
        self.hasConnectOnDemandRule = hasConnectOnDemandRule
        self.includeAllNetworks = includeAllNetworks
        self.enforceRoutes = enforceRoutes
        self.excludeLocalNetworks = excludeLocalNetworks
    }

    public static let baseline = VPNSystemProfile(
        isOnDemandEnabled: false,
        hasConnectOnDemandRule: false,
        includeAllNetworks: false,
        enforceRoutes: false,
        excludeLocalNetworks: true
    )

    public static func from(settings: AppSettings) -> VPNSystemProfile {
        VPNSystemProfile(
            isOnDemandEnabled: settings.alwaysOnDemand,
            hasConnectOnDemandRule: settings.alwaysOnDemand,
            includeAllNetworks: settings.killSwitchEnabled,
            enforceRoutes: settings.killSwitchEnabled,
            excludeLocalNetworks: !settings.killSwitchEnabled
        )
    }
}

public protocol VPNManagerControlling: Sendable {
    func applyProfile(_ profile: VPNSystemProfile) async throws
    func currentProfile() async -> VPNSystemProfile
}

/// In-memory controller used by XCTests and Simulator.
public actor StubVPNManagerController: VPNManagerControlling {
    private var profile: VPNSystemProfile = .baseline

    public init() {}

    public func applyProfile(_ profile: VPNSystemProfile) async throws {
        self.profile = profile
    }

    public func currentProfile() async -> VPNSystemProfile {
        profile
    }
}

#if canImport(NetworkExtension) && !os(macOS)
/// Real iOS NETunnelProviderManager configurator (used on device when signed with Network Extension entitlement).
public final class AppleVPNManagerController: VPNManagerControlling, @unchecked Sendable {
    public static let tunnelBundleID = "org.proxyworkbench.vpn.tunnel"
    public static let localizedName = "Workbench VPN"

    public init() {}

    public func applyProfile(_ profile: VPNSystemProfile) async throws {
        let managers = try await NETunnelProviderManager.loadAllFromPreferences()
        let manager = managers.first(where: {
            ($0.protocolConfiguration as? NETunnelProviderProtocol)?.providerBundleIdentifier == Self.tunnelBundleID
        }) ?? NETunnelProviderManager()

        let proto = (manager.protocolConfiguration as? NETunnelProviderProtocol) ?? NETunnelProviderProtocol()
        proto.providerBundleIdentifier = Self.tunnelBundleID
        proto.serverAddress = "Workbench VPN"
        proto.includeAllNetworks = profile.includeAllNetworks
        proto.enforceRoutes = profile.enforceRoutes
        proto.excludeLocalNetworks = profile.excludeLocalNetworks

        manager.protocolConfiguration = proto
        manager.localizedDescription = Self.localizedName
        manager.isEnabled = true
        manager.isOnDemandEnabled = profile.isOnDemandEnabled
        if profile.hasConnectOnDemandRule {
            let rule = NEOnDemandRuleConnect()
            rule.interfaceTypeMatch = .any
            manager.onDemandRules = [rule]
        } else {
            manager.onDemandRules = []
        }

        try await manager.saveToPreferences()
    }

    public func currentProfile() async -> VPNSystemProfile {
        guard let managers = try? await NETunnelProviderManager.loadAllFromPreferences(),
              let manager = managers.first(where: {
                  ($0.protocolConfiguration as? NETunnelProviderProtocol)?.providerBundleIdentifier == Self.tunnelBundleID
              }),
              let proto = manager.protocolConfiguration as? NETunnelProviderProtocol else {
            return .baseline
        }
        let hasConnectRule = (manager.onDemandRules ?? []).contains { $0 is NEOnDemandRuleConnect }
        return VPNSystemProfile(
            isOnDemandEnabled: manager.isOnDemandEnabled,
            hasConnectOnDemandRule: hasConnectRule,
            includeAllNetworks: proto.includeAllNetworks,
            enforceRoutes: proto.enforceRoutes,
            excludeLocalNetworks: proto.excludeLocalNetworks
        )
    }
}
#endif
