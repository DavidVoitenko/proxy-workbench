// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

@main
struct WorkbenchVPNApp: App {
    @StateObject private var viewModel: AppViewModel

    init() {
        #if canImport(NetworkExtension) && !targetEnvironment(simulator) && !os(macOS)
        let vm = AppViewModel(vpnController: AppleVPNManagerController())
        #else
        let vm = AppViewModel()
        #endif
        if let arg = ProcessInfo.processInfo.arguments.first(where: { $0.hasPrefix("--ui-snapshot-state=") }) {
            let value = String(arg.dropFirst("--ui-snapshot-state=".count))
            vm.seedSnapshotState(value)
        }
        _viewModel = StateObject(wrappedValue: vm)
    }

    var body: some Scene {
        WindowGroup {
            RootView(viewModel: viewModel)
        }
    }
}
