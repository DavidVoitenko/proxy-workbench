// SPDX-License-Identifier: AGPL-3.0-only
import Darwin
import Foundation
import Virtualization

private let usage = """
Usage:
  IsolatedLinux --help
  IsolatedLinux --check
  IsolatedLinux --kernel /path/to/Image --initramfs /path/to/tests.cpio.gz --timeout SECONDS [--interactive]

Apple Silicon, macOS 12+. Use verified local ARM64 Image and gzip initramfs
with /init. Timeout 1...3600 seconds. Guest serial output only on stdout.
Interactive stdin must be a private pipe. Use START, STATUS, APPLY or STOP, each terminated by LF.
"""

private func report(_ message: String) {
    FileHandle.standardError.write(Data(("IsolatedLinux: " + message + "\n").utf8))
}

// The guest gets a separate pipe. Never attach the caller's descriptor to hvc0.
private final class CommandInput {
    private static let stop = Array("STOP\n".utf8)
    private static let commands = ["START\n", "STATUS\n", "APPLY\n", "STOP\n"].map { Array($0.utf8) }
    private let pipe: Pipe
    // Do not create a suspended source until validation has succeeded.
    private lazy var source = DispatchSource.makeReadSource(fileDescriptor: STDIN_FILENO, queue: .main)
    private var line: [UInt8] = []
    private var ended = false
    var guest: FileHandle { pipe.fileHandleForReading }

    init() throws {
        // Darwin's anonymous pipes may have group mode bits (Python Popen
        // normally creates 0660). Check the actual owner, link count and access.
        var info = stat()
        let access = fcntl(STDIN_FILENO, F_GETFL)
        guard fstat(STDIN_FILENO, &info) == 0, info.st_uid == geteuid(),
              info.st_mode & S_IFMT == S_IFIFO, info.st_nlink == 0,
              access >= 0, access & O_ACCMODE == O_RDONLY else {
            throw CocoaError(.fileReadNoPermission)
        }
        pipe = Pipe()
        let output = pipe.fileHandleForWriting.fileDescriptor
        let flags = fcntl(output, F_GETFL)
        guard flags >= 0, fcntl(output, F_SETFL, flags | O_NONBLOCK) == 0 else {
            throw CocoaError(.fileWriteUnknown)
        }
    }

    func start(finished: @escaping (Bool) -> Void) {
        source.setEventHandler { [weak self] in
            guard let self = self, !self.ended else { return }
            var buffer = [UInt8](repeating: 0, count: 128)
            let count = buffer.withUnsafeMutableBytes { Darwin.read(STDIN_FILENO, $0.baseAddress, $0.count) }
            if count < 0 && (errno == EINTR || errno == EAGAIN) { return }
            if count <= 0 {
                self.stop()
                finished(false)
                return
            }
            for byte in buffer.prefix(count) {
                self.line.append(byte)
                guard let frame = Self.commands.first(where: { $0.starts(with: self.line) }) else {
                    self.stop()
                    finished(false)
                    return
                }
                if frame.count != self.line.count { continue }
                if frame == Self.stop {
                    finished(self.stop())
                    return
                }
                guard self.write(frame) else {
                    self.stop()
                    finished(false)
                    return
                }
                self.line.removeAll(keepingCapacity: true)
            }
        }
        source.resume()
    }

    private func write(_ frame: [UInt8]) -> Bool {
        let fd = pipe.fileHandleForWriting.fileDescriptor
        // A complete frame fits in PIPE_BUF. Refuse backpressure without blocking the VM queue.
        return frame.withUnsafeBytes { Darwin.write(fd, $0.baseAddress, $0.count) == $0.count }
    }

    @discardableResult
    func stop() -> Bool {
        guard !ended else { return false }
        ended = true
        source.cancel()
        return write(Self.stop)
    }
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

private func configuration(kernel: URL, initramfs: URL, commands: CommandInput?) throws -> VZVirtualMachineConfiguration {
    let loader = VZLinuxBootLoader(kernelURL: kernel)
    loader.initialRamdiskURL = initramfs
    loader.commandLine = "console=hvc0 rdinit=/init panic=-1"

    let console = VZVirtioConsoleDeviceSerialPortConfiguration()
    console.attachment = VZFileHandleSerialPortAttachment(
        fileHandleForReading: commands?.guest, fileHandleForWriting: .standardOutput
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
    private let commands: CommandInput?
    private var stopping = false
    private var grace = false

    init(_ configuration: VZVirtualMachineConfiguration, commands: CommandInput?) {
        self.commands = commands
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
        commands?.start { accepted in
            if !accepted {
                self.cancellation = 65
                report("interactive input ended or rejected")
            }
            self.allowShutdown()
        }
        vm.start { result in
            if case .failure(let error) = result {
                report("start failed (\((error as NSError).code))")
                exit(self.cancellation ?? 1)
            }
            // Cancellation can arrive before VZ allows a forced stop.
            if self.stopping, let code = self.cancellation { self.stopIfRunning(code) }
        }
        dispatchMain()
    }

    private func cancel(_ code: Int32) {
        guard cancellation == nil else { return }
        cancellation = code
        report(code == 124 ? "timeout" : "interrupted")
        if let commands = commands {
            commands.stop()
            allowShutdown()
        } else {
            forceStop(code)
        }
    }

    private func allowShutdown() {
        guard !grace else { return }
        grace = true
        DispatchQueue.main.asyncAfter(deadline: .now() + 10) {
            self.forceStop(self.cancellation ?? 124)
        }
    }

    private func forceStop(_ code: Int32) {
        guard !stopping else { return }
        stopping = true
        cancellation = code
        DispatchQueue.global().asyncAfter(deadline: .now() + 5) { _exit(code) }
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
let interactive = args.count == 7 && args.last == "--interactive"
guard (args.count == 6 || interactive), args[0] == "--kernel", args[2] == "--initramfs", args[4] == "--timeout",
      let seconds = Int(args[5]), (1...3600).contains(seconds) else {
    report(usage)
    exit(64)
}
do {
    let kernel = try input(args[1], kernel: true)
    let initramfs = try input(args[3], kernel: false)
    if interactive { signal(SIGPIPE, SIG_IGN) }
    let commands = interactive ? try CommandInput() : nil
    let config = try configuration(kernel: kernel, initramfs: initramfs, commands: commands)
    Lab(config, commands: commands).run(seconds: seconds)
} catch {
    report("invalid boot input or VM configuration (\((error as NSError).code))")
    exit(1)
}
