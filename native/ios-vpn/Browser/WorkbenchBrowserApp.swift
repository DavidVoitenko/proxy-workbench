// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI

@main
struct WorkbenchBrowserApp: App {
    @StateObject private var model: AppViewModel
    @Environment(\.scenePhase) private var phase

    init() {
        let core = BrowserCore()
        let vm = AppViewModel(manager: ConnectionManager(core: core))
        vm.browser.core = core
        #if DEBUG && targetEnvironment(simulator)
        let args = ProcessInfo.processInfo.arguments
        if let i = args.firstIndex(of: "--screen"), args.indices.contains(i + 1) {
            let screen = args[i + 1]
            vm.seedSnapshotState(screen)
            if args.contains("--light") { vm.settings.theme = .light }
            if screen == "browser" { vm.selectedTab = .browser }
        }
        #endif
        _model = StateObject(wrappedValue: vm)
    }

    var body: some Scene {
        WindowGroup {
            RootView(viewModel: model)
                #if DEBUG && targetEnvironment(simulator)
                .onAppear {
                    let args = ProcessInfo.processInfo.arguments
                    if args.contains("--screen"), !model.browser.snapshot {
                        model.browser.simulatorSetup(args)
                    }
                }
                #endif
                .task(id: phase) {
                    if phase == .active { await model.browser.monitor() }
                }
        }
    }
}
