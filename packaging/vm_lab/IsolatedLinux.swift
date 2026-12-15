// SPDX-License-Identifier: MIT
import Darwin
import Foundation
import Virtualization

private let usage = """
Usage:
  IsolatedLinux --help
  IsolatedLinux --check
  IsolatedLinux --kernel /path/to/Image --initramfs /path/to/tests.cpio.gz --timeout SECONDS

Apple Silicon, macOS 12+. Use verified local ARM64 Image and gzip initramfs
with /init. Timeout 1...3600 seconds. Guest serial output only on stdout.
"""

private func report(_ message: String) {
    FileHandle.standardError.write(Data(("IsolatedLinux: " + message + "\n").utf8))
}

// These format checks do not replace the caller's prior approval of both inputs.
private func input(_ path: String, kernel: Bool) throws -> URL {
    guard path.hasPrefix("/") else { throw CocoaError(.fileReadInvalidFileName) }
    let url = URL(fileURLWithPath: path)
    let info = try url.resourceValues(forKeys: [.isRegularFileKey, .isSymbolicLinkKey, .volumeIsLocalKey])
    guard info.isRegularFile == true, info.isSymbolicLink == false, info.volumeIsLocal == true else {
        throw CocoaError(.fileReadUnsupportedScheme)
    }
    let file = try FileHandle(forReadingFrom: url)
    defer { try? file.close() }
    let prefix = try file.read(upToCount: 64) ?? Data()
    let magic: [UInt8] = kernel ? [0x41, 0x52, 0x4d, 0x64] : [0x1f, 0x8b, 0x08]
    guard prefix.dropFirst(kernel ? 56 : 0).starts(with: magic) else {
        throw CocoaError(.fileReadCorruptFile)
    }
    return url
}

private func configuration(kernel: URL, initramfs: URL) throws -> VZVirtualMachineConfiguration {
    let loader = VZLinuxBootLoader(kernelURL: kernel)
    loader.initialRamdiskURL = initramfs
    loader.commandLine = "console=hvc0 rdinit=/init panic=-1"

    let console = VZVirtioConsoleDeviceSerialPortConfiguration()
    console.attachment = VZFileHandleSerialPortAttachment(
        fileHandleForReading: nil, fileHandleForWriting: .standardOutput
    )

    // A fresh generic configuration has empty device lists. Add only hvc0.
    let config = VZVirtualMachineConfiguration()
    config.platform = VZGenericPlatformConfiguration()
    config.bootLoader = loader
    config.cpuCount = 2
    config.memorySize = 1 << 30
    config.serialPorts = [console]
    config.networkDevices = []
    config.storageDevices = []
    config.directorySharingDevices = []
    config.socketDevices = []
    config.graphicsDevices = []
    try config.validate()
    return config
}

// All VM operations, signals and delegate callbacks are serialized on the main queue.
private final class Lab: NSObject, VZVirtualMachineDelegate {
    private let vm: VZVirtualMachine
    private var signals: [DispatchSourceSignal] = []
    private var cancellation: Int32?

    init(_ configuration: VZVirtualMachineConfiguration) {
        vm = VZVirtualMachine(configuration: configuration)
        super.init()
        vm.delegate = self
    }

    func run(seconds: Int) -> Never {
        for number in [SIGINT, SIGTERM, SIGHUP] {
            signal(number, SIG_IGN)
            let source = DispatchSource.makeSignalSource(signal: number, queue: .main)
            source.setEventHandler { self.cancel(128 + number) }
            signals.append(source)
            source.resume()
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + .seconds(seconds)) { self.cancel(124) }
        vm.start { result in
            if case .failure(let error) = result {
                report("start failed (\((error as NSError).code))")
                exit(self.cancellation ?? 1)
            }
            // Cancellation can arrive before VZ allows a forced stop.
            if let code = self.cancellation { self.stopIfRunning(code) }
        }
        dispatchMain()
    }

    private func cancel(_ code: Int32) {
        guard cancellation == nil else { return }
        cancellation = code
        DispatchQueue.global().asyncAfter(deadline: .now() + 5) { _exit(code) }
        report(code == 124 ? "timeout" : "interrupted")
        stopIfRunning(code)
    }

    private func stopIfRunning(_ code: Int32) {
        if vm.canStop {
            vm.stop { _ in exit(code) }
        }
    }

    func guestDidStop(_ virtualMachine: VZVirtualMachine) {
        exit(cancellation ?? 0)
    }

    func virtualMachine(_ virtualMachine: VZVirtualMachine, didStopWithError error: Error) {
        report("guest stopped with error (\((error as NSError).code))")
        exit(cancellation ?? 1)
    }
}

let args = Array(CommandLine.arguments.dropFirst())
if args == ["--help"] {
    print(usage)
    exit(0)
}
guard getuid() != 0, geteuid() != 0, VZVirtualMachine.isSupported else {
    report("requires an unprivileged user and Virtualization.framework support")
    exit(69)
}
if args == ["--check"] {
    print("Virtualization.framework supported")
    exit(0)
}
guard args.count == 6, args[0] == "--kernel", args[2] == "--initramfs", args[4] == "--timeout",
      let seconds = Int(args[5]), (1...3600).contains(seconds) else {
    report(usage)
    exit(64)
}
do {
    let kernel = try input(args[1], kernel: true)
    let initramfs = try input(args[3], kernel: false)
    let config = try configuration(kernel: kernel, initramfs: initramfs)
    Lab(config).run(seconds: seconds)
} catch {
    report("invalid boot input or VM configuration (\((error as NSError).code))")
    exit(1)
}
