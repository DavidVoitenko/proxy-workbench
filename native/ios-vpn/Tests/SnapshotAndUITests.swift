// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI
import Combine
import XCTest
@testable import WorkbenchVPN

#if canImport(UIKit)
import UIKit

@MainActor
final class SnapshotAndUITests: XCTestCase {
    func testConsentGateRequiresExplicitApproval() async {
        let core = StubCore()
        let vm = AppViewModel(store: EncryptedStore(backend: InMemorySecureStore()), core: core)
        XCTAssertTrue(vm.ownServers.isEmpty)
        XCTAssertFalse(vm.settings.allowPublicServers)
        XCTAssertFalse(vm.showPublicConsentSheet)

        XCTAssertTrue(vm.publicServers.isEmpty)
        XCTAssertTrue(vm.countries.isEmpty)
        let asked = expectation(description: "Consent requested")
        let observer = vm.$showPublicConsentSheet.first(where: { $0 }).sink { _ in asked.fulfill() }
        defer { observer.cancel() }
        vm.toggleConnection()
        await fulfillment(of: [asked], timeout: 5)

        XCTAssertTrue(vm.showPublicConsentSheet)
        XCTAssertFalse(vm.settings.allowPublicServers)
        XCTAssertFalse(vm.connectionState.isConnected)

        vm.declinePublicServersConsent()
        XCTAssertFalse(vm.showPublicConsentSheet)
        XCTAssertFalse(vm.settings.allowPublicServers)

        vm.publicServers = [ServerNode(proto: .trojan, title: "Test", host: "test.invalid", port: 443, origin: .publicList)]
        let connected = expectation(description: "Verified through stub")
        let result = vm.$connectionState.first(where: { $0.isConnected }).sink { _ in connected.fulfill() }
        defer { result.cancel() }
        vm.acceptPublicServersAndConnect()
        await fulfillment(of: [connected], timeout: 5)
        XCTAssertTrue(vm.settings.allowPublicServers)
        XCTAssertTrue(vm.connectionState.isConnected)
    }

    func testRussianCountryAndTrafficUnits() throws {
        let locale = Locale(identifier: "ru_RU")
        let path = try XCTUnwrap(Bundle.main.path(forResource: "ru", ofType: "lproj"))
        let bundle = try XCTUnwrap(Bundle(path: path))
        XCTAssertEqual(L10n.countryName(for: "US", locale: locale), "США")
        XCTAssertEqual(L10n.formatBytes(47 * 1024 * 1024, bundle: bundle), "47 МБ")
        XCTAssertEqual(L10n.formatMbps(18, bundle: bundle), "18 Мбит/с")
        for dark in [true, false] {
            for name in ["aurora", "night", "art_server"] {
                XCTAssertNotNil(PWPalette(isDark: dark).artwork(name))
            }
        }
    }

    func testFailureAndConnectingScreens() {
        let vm = AppViewModel()
        vm.seedSnapshotState("connecting")
        XCTAssertTrue(vm.connectionState.isBusy)
        vm.seedSnapshotState("offline")
        XCTAssertEqual(vm.connectionState, .failed(reason: "offline"))
        vm.seedSnapshotState("failed")
        XCTAssertEqual(vm.connectionState, .failed(reason: "no_server_answered"))
        vm.seedSnapshotState("home-on")
        let previous = vm.connectionState.activeServer?.id
        vm.seedSnapshotState("switched")
        XCTAssertNotEqual(previous, vm.connectionState.activeServer?.id)
        vm.setAllowPublicServers(false)
        XCTAssertTrue(vm.publicServers.isEmpty)
        XCTAssertTrue(vm.countries.isEmpty)
        XCTAssertEqual(vm.connectionState, .disconnected)
    }

    func testRenderSimulatorScreenshotsAndCheckLocalization() throws {
        // Verify core localized strings resolve from the app bundle in English.
        XCTAssertFalse(L10n.t("face_home").isEmpty)
        XCTAssertNotEqual(L10n.t("ios_on_demand_title"), "ios_on_demand_title")
        XCTAssertNotEqual(L10n.t("ios_kill_switch_title"), "ios_kill_switch_title")

        // simctl captures these states in a real window and check_shots.swift validates every PNG.
        for screen in ["home-off", "home-on", "countries", "own", "more", "light"] {
            let vm = AppViewModel(store: EncryptedStore(backend: InMemorySecureStore()))
            vm.seedSnapshotState(screen)
            XCTAssertEqual(vm.selectedTab, screen == "countries" ? .countries :
                ["more", "own"].contains(screen) ? .more : .home)
            XCTAssertEqual(vm.showOwnServerSheet, screen == "own")
            XCTAssertEqual(vm.connectionState.isConnected, ["home-on", "countries"].contains(screen))
            XCTAssertEqual(vm.settings.theme == .light, screen == "light")
            _ = RootView(viewModel: vm).body
        }
    }
}
#endif
