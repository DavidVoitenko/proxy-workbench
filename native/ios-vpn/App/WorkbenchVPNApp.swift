// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

@main
struct WorkbenchVPNApp: App {
    @StateObject private var viewModel: AppViewModel

    init() {
        #if canImport(NetworkExtension) && !targetEnvironment(simulator) && !os(macOS)
        let vm = AppViewModel(manager: AppleVPNManagerController())
        #else
        let vm = AppViewModel(core: StubCore(stepDelay: 1_500_000_000))
        #endif
        #if DEBUG && targetEnvironment(simulator)
        let args = ProcessInfo.processInfo.arguments
        if let i = args.firstIndex(of: "--screen"), args.indices.contains(i + 1) {
            vm.seedSnapshotState(args[i + 1])
            if args.contains("--light") { vm.settings.theme = .light }
        }
        #endif
        _viewModel = StateObject(wrappedValue: vm)
    }

    var body: some Scene {
        WindowGroup {
            RootView(viewModel: viewModel)
                #if !targetEnvironment(simulator)
                .task { await viewModel.observeSystemTunnel() }
                #endif
        }
    }
}
