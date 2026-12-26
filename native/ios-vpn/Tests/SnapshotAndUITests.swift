// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI
import XCTest
@testable import WorkbenchVPN

#if canImport(UIKit)
import UIKit

@MainActor
final class SnapshotAndUITests: XCTestCase {
    func testRenderSimulatorScreenshotsAndCheckLocalization() throws {
        // Verify core localized strings resolve from the app bundle in English.
        XCTAssertFalse(L10n.t("face_home").isEmpty)
        XCTAssertNotEqual(L10n.t("ios_on_demand_title"), "ios_on_demand_title")
        XCTAssertNotEqual(L10n.t("ios_kill_switch_title"), "ios_kill_switch_title")

        let shotsPath = ProcessInfo.processInfo.environment["SIM_SHOTS_DIR"]
        guard let shotsPath, !shotsPath.isEmpty else {
            // Still instantiate views to verify rendering without crashing.
            let vm = AppViewModel(store: EncryptedStore(backend: InMemorySecureStore()))
            vm.seedSnapshotState("connected")
            _ = RootView(viewModel: vm)
            return
        }

        let dir = URL(fileURLWithPath: shotsPath, isDirectory: true)
        try FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)

        let cases: [(name: String, state: String, size: CGSize)] = [
            ("iphone-home-connected-dark", "connected", CGSize(width: 393, height: 852)),
            ("iphone-home-off-dark", "off", CGSize(width: 393, height: 852)),
            ("iphone-home-light", "light", CGSize(width: 393, height: 852)),
            ("iphone-countries-dark", "countries", CGSize(width: 393, height: 852)),
            ("iphone-more-dark", "more", CGSize(width: 393, height: 852)),
            ("iphone-own-server-dark", "own", CGSize(width: 393, height: 852)),
            ("ipad-home-connected-dark", "connected", CGSize(width: 1024, height: 768)),
        ]

        for item in cases {
            let vm = AppViewModel(store: EncryptedStore(backend: InMemorySecureStore()))
            vm.seedSnapshotState(item.state)
            let view: AnyView
            if item.state == "own" {
                let palette = PWPalette(isDark: true)
                view = AnyView(OwnServerView(viewModel: vm, palette: palette))
            } else {
                view = AnyView(RootView(viewModel: vm))
            }
            let image = renderView(view, size: item.size, dark: item.state != "light")
            if let png = image.pngData() {
                try png.write(to: dir.appendingPathComponent("\(item.name).png"))
            }
        }
    }

    private func renderView(_ view: AnyView, size: CGSize, dark: Bool) -> UIImage {
        let controller = UIHostingController(rootView: view.environment(\.colorScheme, dark ? .dark : .light))
        controller.overrideUserInterfaceStyle = dark ? .dark : .light
        let window = UIWindow(frame: CGRect(origin: .zero, size: size))
        window.rootViewController = controller
        window.makeKeyAndVisible()
        controller.view.frame = window.bounds
        controller.view.setNeedsLayout()
        controller.view.layoutIfNeeded()
        RunLoop.current.run(until: Date().addingTimeInterval(0.05))

        let renderer = UIGraphicsImageRenderer(size: size)
        return renderer.image { _ in
            window.drawHierarchy(in: window.bounds, afterScreenUpdates: true)
        }
    }
}
#endif
