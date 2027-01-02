import AppKit

// The links of servers that somebody clicks arrive here, and each one goes to the program as the last word of a command line.
// This part shows nothing, writes nothing and ends after a moment. It is an application of its own because macOS gives the link
// that starts an application, and every event after it, only to a program with windows. The person's switch puts it into the
// system and takes it out again, see proxy_workbench/desktop/link_handler.py.

private let longest = 32 * 1024
private let atOnce = 4
private let pause = 3.0

final class Links: NSObject, NSApplicationDelegate {
    /// The command of the program, one word in a line, in a file next to this application.
    private let command: [String] = {
        let file = Bundle.main.bundleURL.deletingLastPathComponent().appendingPathComponent("program")
        let text = (try? String(contentsOf: file, encoding: .utf8)) ?? ""
        return text.split(separator: "\n").map(String.init)
    }()
    private var running = 0
    private var step = 0

    func applicationWillFinishLaunching(_ notification: Notification) {
        NSAppleEventManager.shared().setEventHandler(
            self, andSelector: #selector(open(_:reply:)),
            forEventClass: AEEventClass(kInternetEventClass), andEventID: AEEventID(kAEGetURL))
    }

    func applicationDidFinishLaunching(_ notification: Notification) { rest() }

    @objc func open(_ event: NSAppleEventDescriptor, reply: NSAppleEventDescriptor) {
        defer { rest() }
        guard running < atOnce, let program = command.first, program.hasPrefix("/"),
              let link = event.paramDescriptor(forKeyword: keyDirectObject)?.stringValue,
              link.utf8.count <= longest, !link.utf8.contains(0) else { return }
        let task = Process()
        task.executableURL = URL(fileURLWithPath: program)
        task.arguments = Array(command.dropFirst()) + [link]
        task.standardInput = FileHandle.nullDevice
        task.standardOutput = FileHandle.nullDevice
        task.standardError = FileHandle.nullDevice
        task.terminationHandler = { _ in
            DispatchQueue.main.async {
                self.running -= 1
                self.rest()
            }
        }
        if (try? task.run()) != nil { running += 1 }
    }

    /// Ends this application when nothing has happened for a moment.
    private func rest() {
        step += 1
        let now = step
        DispatchQueue.main.asyncAfter(deadline: .now() + pause) {
            if self.running == 0, now == self.step { NSApplication.shared.terminate(nil) }
        }
    }
}

private let links = Links()
NSApplication.shared.delegate = links
NSApplication.shared.setActivationPolicy(.prohibited)
NSApplication.shared.run()
