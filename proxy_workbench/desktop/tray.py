"""Desktop menu model and the native macOS status item and its child process."""
from __future__ import annotations

import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import tempfile
import threading
import time

from proxy_workbench.base import i18n
from .control import _parse_control_address
from proxy_workbench.base.i18n import tr
from .tray_texts import country_name, words

TRAY_HELPER_NAME = 'proxy-workbench-tray'
TRAY_READY_TIMEOUT_S = 25.0


# Keep the source embedded so login items, packaged builds and source checkouts
# use the same helper and the same cache key.
TRAY_HELPER_SOURCE = r'''
// Proxy Workbench menu bar helper.
//
// The helper owns nothing but the menu bar item.  Every label, every enabled
// flag and every piece of state comes from the application over the control
// socket, so this file holds no product knowledge and no second source of
// truth.  It exits when the socket closes, which is what keeps a menu bar icon
// from outliving the application as an orphan process.
import Cocoa
import CoreWLAN
import SystemConfiguration
import Network
import Darwin

private let maxLine = 1 << 18

func logLine(_ text: String) {
    FileHandle.standardError.write(("proxy-workbench-tray: " + text + "\n").data(using: .utf8)!)
}

func json(_ object: Any) -> Data {
    guard let data = try? JSONSerialization.data(withJSONObject: object) else { return Data("{}".utf8) }
    return data
}

func jsonObject(_ data: Data) -> NSDictionary? {
    guard let parsed = try? JSONSerialization.jsonObject(with: data, options: []),
          let object = parsed as? NSDictionary else { return nil }
    return object
}

// MARK: - Control channel

final class Channel {
    private let fd: Int32
    private let lock = NSCondition()
    private var writes: [Data] = []
    private var waiting: [(NSDictionary) -> Void] = []
    private var closed = false
    private var readingSince: TimeInterval?
    var onClose: ((String) -> Void)?

    init(path: String) throws {
        let handle = socket(AF_UNIX, SOCK_STREAM, 0)
        guard handle >= 0 else { throw NSError(domain: "tray", code: 1, userInfo: [NSLocalizedDescriptionKey: "socket() failed"]) }
        fd = handle
        var address = sockaddr_un()
        address.sun_family = sa_family_t(AF_UNIX)
        let capacity = MemoryLayout.size(ofValue: address.sun_path)
        let bytes = Array(path.utf8)
        guard bytes.count < capacity - 1 else {
            Darwin.close(fd)
            throw NSError(domain: "tray", code: 3, userInfo: [NSLocalizedDescriptionKey: "the control socket path is too long for this platform"])
        }
        withUnsafeMutablePointer(to: &address.sun_path) { raw in
            raw.withMemoryRebound(to: CChar.self, capacity: capacity) { target in
                memcpy(target, bytes, bytes.count)
                target[bytes.count] = 0
            }
        }
        let result = withUnsafePointer(to: &address) { pointer -> Int32 in
            pointer.withMemoryRebound(to: sockaddr.self, capacity: 1) { sockaddrPointer in
                Darwin.connect(fd, sockaddrPointer, socklen_t(MemoryLayout<sockaddr_un>.size))
            }
        }
        guard result == 0 else {
            Darwin.close(fd)
            throw NSError(domain: "tray", code: 2, userInfo: [NSLocalizedDescriptionKey: "connect() to the control socket failed"])
        }
        var timeout = timeval(tv_sec: 2, tv_usec: 0)
        setsockopt(fd, SOL_SOCKET, SO_RCVTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
        setsockopt(fd, SOL_SOCKET, SO_SNDTIMEO, &timeout, socklen_t(MemoryLayout<timeval>.size))
    }

    /// One background thread owns the descriptor: writes and reads are strictly
    /// paired in order, so a reply can never be handed to the wrong request.
    func start() {
        let thread = Thread { [weak self] in self?.loop() }
        thread.name = "tray.channel"
        thread.start()
    }

    /// Every line takes one slot in the reply queue, which is why the
    /// application answers every line exactly once. An event drops its reply.
    private func enqueue(_ payload: [String: Any], completion: ((NSDictionary) -> Void)?) {
        lock.lock()
        if closed {
            lock.unlock()
            return
        }
        guard waiting.count < 64 else {
            lock.unlock()
            shutdown(fd, SHUT_RDWR)
            return
        }
        writes.append(json(payload))
        waiting.append(completion ?? { _ in })
        lock.signal()
        lock.unlock()
    }

    func request(_ payload: [String: Any], completion: @escaping (NSDictionary) -> Void) {
        enqueue(payload, completion: completion)
    }

    func emit(_ payload: [String: Any]) {
        enqueue(payload, completion: nil)
    }

    private func loop() {
        var buffer = Data()
        while true {
            // While idle, wake on enqueue instead of blocking in read for
            // two seconds. A willSleep notification can have very little time.
            let pending = lock.withLock { () -> [Data] in
                while writes.isEmpty && waiting.isEmpty { lock.wait() }
                if readingSince == nil { readingSince = ProcessInfo.processInfo.systemUptime }
                let batch = writes
                writes.removeAll()
                return batch
            }
            for line in pending {
                if !writeAll(line + Data([0x0a])) {
                    return finish("the control socket was closed")
                }
            }
            var chunk = [UInt8](repeating: 0, count: 8192)
            let count = chunk.withUnsafeMutableBytes { read(fd, $0.baseAddress, 8192) }
            if count == 0 {
                return finish(errno == 0 || errno == EAGAIN ? "the control socket was closed" : "read failed: \(errno)")
            }
            if count < 0 {
                if (errno == EAGAIN || errno == EWOULDBLOCK),
                   ProcessInfo.processInfo.systemUptime - (readingSince ?? 0) < 60 { continue }
                return finish("read failed: \(errno)")
            }
            buffer.append(contentsOf: chunk[0..<count])
            if buffer.count > maxLine { return finish("the control channel sent too much data") }
            while let index = buffer.firstIndex(of: 0x0a) {
                let line = buffer.subdata(in: buffer.startIndex..<index)
                buffer.removeSubrange(buffer.startIndex...index)
                guard let object = jsonObject(line) else { continue }
                if (object["event"] as? String) != nil {
                    logLine("ignored an unsolicited line")
                    continue
                }
                let completion = lock.withLock { waiting.isEmpty ? nil : waiting.removeFirst() }
                readingSince = nil
                if let completion = completion {
                    DispatchQueue.main.async { completion(object) }
                }
            }
        }
    }

    private func writeAll(_ data: Data) -> Bool {
        var sent = 0
        return data.withUnsafeBytes { raw -> Bool in
            guard let base = raw.baseAddress else { return true }
            while sent < data.count {
                let written = write(fd, base.advanced(by: sent), data.count - sent)
                if written <= 0 {
                    if errno == EINTR { continue }
                    return false
                }
                sent += written
            }
            return true
        }
    }

    private func finish(_ reason: String) {
        lock.lock()
        if closed {
            lock.unlock()
            return
        }
        closed = true
        lock.unlock()
        Darwin.close(fd)
        DispatchQueue.main.async { [weak self] in self?.onClose?(reason) }
    }
}

extension NSCondition {
    func withLock<T>(_ body: () -> T) -> T {
        lock()
        defer { unlock() }
        return body()
    }
}

// MARK: - Menu bar item

/// The sign of the app in one colour: a power symbol in a ring. The menu bar tints a template
/// image for its light and dark looks. The lines are those of packaging/icon/workbench-mono.svg,
/// in units of 24 with y pointing down. Connected is a full disc, a lost connection a ring with a gap:
/// the bar has one colour, so the shape has to say it.
func signOfTheApp(_ state: String = "") -> NSImage {
    let image = NSImage(size: NSSize(width: 18, height: 18), flipped: true) { bounds in
        let ring = NSBezierPath()
        if state == "lost" {
            ring.appendArc(withCenter: NSPoint(x: 12, y: 12), radius: 11.2, startAngle: 80, endAngle: 10, clockwise: false)
        } else {
            ring.appendOval(in: NSRect(x: 0.8, y: 0.8, width: 22.4, height: 22.4))
        }
        ring.lineWidth = 1.6
        let power = NSBezierPath()
        power.appendArc(withCenter: NSPoint(x: 12, y: 12.59), radius: 5.3, startAngle: -42.6, endAngle: 222.6,
                        clockwise: false)
        power.move(to: NSPoint(x: 12, y: 5.8))
        power.line(to: NSPoint(x: 12, y: 11.4))
        power.lineWidth = 2.6
        power.lineCapStyle = .round
        let scale = NSAffineTransform()
        scale.scale(by: bounds.width / 24)
        scale.concat()
        NSColor.black.setStroke()
        ring.stroke()
        if state == "on" {
            NSColor.black.setFill()
            ring.fill()
            NSGraphicsContext.current?.compositingOperation = .destinationOut
        }
        power.stroke()
        return true
    }
    image.isTemplate = true
    image.accessibilityDescription = "Proxy Workbench"
    return image
}

@objc final class Tray: NSObject, NSApplicationDelegate, CWEventDelegate, NSMenuDelegate {
    private let channel: Channel
    private let statusItem: NSStatusItem
    private let monitor = NWPathMonitor()
    private let wifi = CWWiFiClient.shared()
    private let queue = DispatchQueue(label: "tray.path")
    private let token: String
    private var lastNetwork = ""
    private var refreshTimer: Timer?
    private var owner: DispatchSourceProcess?
    private var changes: DispatchSourceFileSystemObject?
    private var addresses: SCDynamicStore?
    private var refreshing = false
    private var again = false
    private var stop = false
    private var rendered = ""
    private var drawn = ""
    private var answers = 0
    private var shownItems = Data()

    init(channel: Channel, token: String) {
        self.channel = channel
        self.token = token
        self.statusItem = NSStatusBar.system.statusItem(withLength: NSStatusItem.variableLength)
        super.init()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        NSApp.setActivationPolicy(.accessory)
        statusItem.button?.image = signOfTheApp()
        statusItem.button?.imagePosition = .imageLeading
        statusItem.button?.title = "PW"
        let menu = NSMenu()
        menu.autoenablesItems = false
        menu.delegate = self
        statusItem.menu = menu
        rebuild([])
        channel.onClose = { [weak self] reason in
            guard let self = self else { return }
            logLine("exiting: " + reason)
            self.stop = true
            NSApp.terminate(nil)
        }
        let parent = getppid()
        guard parent > 1 else { NSApp.terminate(nil); return }
        let source = DispatchSource.makeProcessSource(identifier: parent, eventMask: .exit, queue: .main)
        source.setEventHandler { NSApp.terminate(nil) }
        source.resume()
        owner = source
        guard getppid() == parent else { NSApp.terminate(nil); return }

        channel.start()
        channel.request(["action": "hello", "menu_bar": true, "token": token]) { [weak self] body in
            self?.apply(body)
        }
        observePower()
        observeNetwork()
        observeAddresses()
        observeFolder()
    }

    /// Reported once, from the second answer rather than from startup: AppKit
    /// lays the item out on the run loop, and a frame measured before that is
    /// all zeros - which would prove nothing.  Every value here is a plain JSON
    /// type, because a CGRect inside a dictionary is an Objective-C exception
    /// raised inside JSONSerialization, not a Swift error, and `try?` does not
    /// catch it: the helper would die one line after drawing its item.
    private func reportReady() {
        let box = statusItem.button?.window?.frame ?? .zero
        logLine("ready " + (String(data: json([
            "status_item": true,
            "observing": addresses != nil,
            "button": statusItem.button != nil,
            "window": statusItem.button?.window != nil,
            "visible": statusItem.button?.window?.isVisible ?? false,
            "frame": [box.origin.x, box.origin.y, box.size.width, box.size.height],
            "menu_items": statusItem.menu?.numberOfItems ?? 0,
            "pid": ProcessInfo.processInfo.processIdentifier,
        ]), encoding: .utf8) ?? "{}"))
    }

    func menuWillOpen(_ menu: NSMenu) { refresh() }

    private func refresh() {
        guard !stop else { return }
        if refreshing { again = true; return }
        refreshing = true
        channel.request(["action": "status", "token": token]) { [weak self] body in
            guard let self = self else { return }
            self.refreshing = false
            self.apply(body)
            if self.again { self.again = false; self.refresh() }
        }
    }

    private func schedule(_ body: NSDictionary) {
        refreshTimer?.invalidate()
        let starting = answers < 2 || (answers < 30 && (body["url"] as? String ?? "").isEmpty)
        guard starting || body["menu_busy"] as? Bool == true else { return }
        let timer = Timer(timeInterval: starting ? 0.3 : 2.0, repeats: false) { [weak self] _ in self?.refresh() }
        RunLoop.main.add(timer, forMode: .common)
        refreshTimer = timer
    }

    // The host atomically replaces its saved connection state. Observe the directory, never read it.
    private func observeFolder() {
        changes?.cancel()
        let inside = open("unblock", O_EVTONLY | O_DIRECTORY | O_NOFOLLOW)
        let handle = inside < 0 ? open(".", O_EVTONLY) : inside
        guard handle >= 0 else { return }
        let source = DispatchSource.makeFileSystemObjectSource(fileDescriptor: handle,
            eventMask: [.write, .rename, .delete, .revoke], queue: .main)
        source.setCancelHandler { Darwin.close(handle) }
        source.setEventHandler { [weak self] in
            guard let self = self else { return }
            if inside < 0 {
                guard access("unblock", F_OK) == 0 else { return }
                self.observeFolder()
            } else if let events = self.changes?.data, !events.intersection([.rename, .delete, .revoke]).isEmpty {
                self.observeFolder()
            }
            self.refresh()
        }
        source.resume()
        changes = source
    }

    // DHCP can assign a different address without changing the Wi-Fi access point or the NWPath.
    private func observeAddresses() {
        var context = SCDynamicStoreContext(version: 0, info: Unmanaged.passUnretained(self).toOpaque(),
                                            retain: nil, release: nil, copyDescription: nil)
        let callback: SCDynamicStoreCallBack = { _, _, pointer in
            guard let pointer = pointer else { return }
            let tray = Unmanaged<Tray>.fromOpaque(pointer).takeUnretainedValue()
            tray.channel.emit(["event": "address", "token": tray.token])
        }
        let patterns = ["State:/Network/Interface/[^/]+/IPv[46]"] as CFArray
        guard let store = SCDynamicStoreCreate(nil, "Proxy Workbench" as CFString, callback, &context),
              SCDynamicStoreSetNotificationKeys(store, nil, patterns),
              SCDynamicStoreSetDispatchQueue(store, .main) else { return }
        addresses = store
    }

    private func observePower() {
        let center = NSWorkspace.shared.notificationCenter
        center.addObserver(forName: NSWorkspace.willSleepNotification, object: nil, queue: .main) { [weak self] _ in
            guard let self = self else { return }
            self.channel.emit(["event": "sleep", "token": self.token])
        }
        center.addObserver(forName: NSWorkspace.didWakeNotification, object: nil, queue: .main) { [weak self] _ in
            guard let self = self else { return }
            self.channel.emit(["event": "wake", "token": self.token])
        }
    }

    private func observeNetwork() {
        monitor.pathUpdateHandler = { [weak self] path in
            let state = path.status == .satisfied ? "satisfied"
                : (path.status == .requiresConnection ? "requires_connection" : "offline")
            // A switch between Wi-Fi and Ethernet can keep both the status
            // and the local address. Keep interface indices inside the helper.
            let interfaces = path.availableInterfaces.filter { path.usesInterfaceType($0.type) }.map { $0.index }.sorted()
            let value = "\(state):\(path.isExpensive):\(path.isConstrained):\(interfaces)"
            guard let self = self, value != self.lastNetwork else { return }
            self.lastNetwork = value
            self.channel.emit(["event": "network", "status": state, "token": self.token])
        }
        monitor.start(queue: queue)

        // Roaming between access points can leave NWPath unchanged. Register
        // independently so an unavailable event does not disable the others.
        wifi.delegate = self
        for event in [CWEventType.ssidDidChange, .bssidDidChange, .linkDidChange, .powerDidChange] {
            try? wifi.startMonitoringEvent(with: event)
        }
    }

    // Treat notifications (including loss of the notification source) as
    // invalidations only. Never query or forward any Wi-Fi identifiers here.
    private func wifiChanged() {
        channel.emit(["event": "path", "token": token])
    }

    func ssidDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func bssidDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func linkDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func powerStateDidChangeForWiFiInterface(withName _: String) { wifiChanged() }
    func clientConnectionInterrupted() { wifiChanged() }
    func clientConnectionInvalidated() { wifiChanged() }

    private func send(_ name: String, _ extra: [String: Any] = [:]) {
        var payload: [String: Any] = ["action": name, "token": token]
        payload.merge(extra) { _, new in new }
        channel.request(payload) { [weak self] body in self?.apply(body) }
    }

    private func apply(_ body: NSDictionary) {
        guard (body["ok"] as? Bool) == true else { return }
        if let title = body["badge"] as? String {
            statusItem.button?.title = title
        }
        let state = body["connection"] as? String ?? ""
        if state != drawn {
            drawn = state
            statusItem.button?.image = signOfTheApp(state)
        }
        statusItem.button?.toolTip = body["tip"] as? String
        statusItem.button?.setAccessibilityLabel(body["tip"] as? String ?? "Proxy Workbench")
        rebuild((body["menu"] as? [NSDictionary]) ?? [])
        answers += 1
        if answers == 2 { reportReady() }
        schedule(body)
        if (body["bye"] as? Bool) == true {
            stop = true
            NSApp.terminate(nil)
        }
    }

    private func fill(_ menu: NSMenu, _ items: [NSDictionary]) {
        for item in items {
            if (item["separator"] as? Bool) == true {
                menu.addItem(.separator())
                continue
            }
            let entry = NSMenuItem(title: item["label"] as? String ?? "", action: nil, keyEquivalent: "")
            entry.isEnabled = (item["enabled"] as? Bool) ?? true
            entry.state = (item["checked"] as? Bool) == true ? .on : .off
            if let action = item["action"] as? String, let selector = self.selector(for: action) {
                entry.action = selector
                entry.target = self
                entry.representedObject = action
                if action == "quit" { entry.keyEquivalent = "q" }
            }
            if let below = item["items"] as? [NSDictionary] {
                let sub = NSMenu()
                sub.autoenablesItems = false
                fill(sub, below)
                entry.submenu = sub
            }
            menu.addItem(entry)
        }
    }

    private func rebuild(_ items: [NSDictionary]) {
        let menu = statusItem.menu ?? NSMenu()
        // An open menu is asked for its state every two seconds. Unchanged, it keeps the submenu that is open in it.
        let wanted = (try? JSONSerialization.data(withJSONObject: items, options: [.sortedKeys])) ?? Data()
        if wanted == shownItems && menu.numberOfItems > 0 { return }
        shownItems = wanted
        menu.removeAllItems()
        fill(menu, items)
        // Logged only when it changes: this is how the application can see that
        // the menu really was built, without a screenshot of the menu bar.
        let signature = "\(menu.numberOfItems):\(menu.items.first?.title ?? "")"
        if signature != rendered {
            rendered = signature
            logLine("rendered " + String(data: json([
                "items": menu.numberOfItems,
                "first": menu.items.first?.title ?? "",
                "enabled": menu.items.filter { $0.isEnabled }.count,
                "actions": menu.items.compactMap { $0.action.map { NSStringFromSelector($0) } },
            ]), encoding: .utf8)!)
        }
    }

    private func selector(for action: String) -> Selector? {
        switch action {
        case "activate": return #selector(activate)
        case "version": return #selector(showVersion)
        case "update": return #selector(installUpdate)
        case "pause": return #selector(pause)
        case "resume": return #selector(resume)
        case "system-proxy-stop": return #selector(stopSystemProxy)
        case "autostart": return #selector(toggleAutostart)
        case "quit": return #selector(quit)
        default: return #selector(press(_:))
        }
    }

    /// Every other entry sends the name that the application gave it.
    @objc private func press(_ sender: NSMenuItem) {
        if let action = sender.representedObject as? String { send(action) }
    }

    @objc private func activate() { send("activate") }
    @objc private func showVersion() { send("version") }
    @objc private func installUpdate() { send("update") }
    @objc private func pause() { send("pause") }
    @objc private func resume() { send("resume") }
    @objc private func stopSystemProxy() { send("system-proxy-stop") }
    @objc private func toggleAutostart() {
        channel.request(["action": "autostart", "token": token]) { [weak self] body in
            self?.apply(body)
            if body["autostart"] is NSNull, let reason = body["reason"] as? String {
                let alert = NSAlert()
                alert.messageText = "Proxy Workbench"
                alert.informativeText = reason
                alert.runModal()
            }
        }
    }
    @objc private func quit() { send("quit") }
}

func argument(_ name: String) -> String {
    let items = CommandLine.arguments
    guard let index = items.firstIndex(of: name), index + 1 < items.count else { return "" }
    return items[index + 1]
}

func readToken() -> String {
    let fromArg = argument("--token")
    if !fromArg.isEmpty { return fromArg }
    let data = FileHandle.standardInput.readDataToEndOfFile()
    return (String(data: data, encoding: .utf8) ?? "").trimmingCharacters(in: .whitespacesAndNewlines)
}

let socketPath = argument("--socket")
guard !socketPath.isEmpty else {
    FileHandle.standardError.write(Data("proxy-workbench-tray: --socket is required\n".utf8))
    exit(2)
}

do {
    // First the application, then its item in the menu bar: macOS 15 ends a program that asks for the item before it has
    // a connection to the window server.
    let app = NSApplication.shared
    let tray = Tray(channel: try Channel(path: socketPath), token: readToken())
    app.delegate = tray
    app.run()
} catch {
    FileHandle.standardError.write(Data("proxy-workbench-tray: \(error.localizedDescription)\n".utf8))
    exit(2)
}
'''


def tray_helper_source_digest():
    return hashlib.sha256(TRAY_HELPER_SOURCE.encode('utf-8')).hexdigest()[:16]


def tray_helper_target(layout, digest=None):
    return layout.cache / 'tray' / f'{TRAY_HELPER_NAME}-{digest or tray_helper_source_digest()}'


def ensure_tray_helper(layout, *, platform=None, finder=None, runner=None):
    """The menu bar helper for this machine: packaged, cached or compiled once.

    Returns ``(path, reason)``.  A machine without the Xcode command line tools
    gets ``(None, reason)`` - the application then runs without a menu bar and
    says why, instead of claiming a tray it does not have.
    """
    from .host import frozen, resource_path, sys
    platform = sys.platform if platform is None else platform
    if platform != 'darwin':
        return None, tr(f'меню-бар не собран для {platform}', f'no menu bar helper for {platform}')
    if frozen():
        packaged = resource_path('tray', TRAY_HELPER_NAME)
        if packaged.is_file() and os.access(packaged, os.X_OK):
            return packaged, tr('меню-бар взят из сборки', 'the menu bar helper came from the bundle')
        return None, tr('в сборке нет helper меню-бара',
                        'the bundle has no menu bar helper')
    target = tray_helper_target(layout)
    if target.is_file() and os.access(target, os.X_OK):
        return target, tr('меню-бар уже собран', 'the menu bar helper is already built')
    compiler = (finder or shutil.which)('swiftc')
    if not compiler:
        return None, tr('не найден swiftc: нужен Xcode Command Line Tools',
                        'swiftc is missing: install the Xcode Command Line Tools')
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='proxy-workbench-tray-') as folder:
        source = Path(folder) / 'tray.swift'
        source.write_text(TRAY_HELPER_SOURCE, encoding='utf-8')
        staged = Path(folder) / TRAY_HELPER_NAME
        call = runner or (lambda argv: subprocess.run(argv, capture_output=True, text=True, timeout=300))
        try:
            done = call([str(compiler), '-O', '-o', str(staged), str(source)])
        except (OSError, subprocess.SubprocessError) as exc:
            return None, f'swiftc could not be run: {exc}'
        if getattr(done, 'returncode', 1) != 0 or not staged.is_file():
            detail = (getattr(done, 'stderr', '') or '').strip().splitlines()[-1:] or ['unknown error']
            return None, f'swiftc failed: {detail[0]}'
        try:
            shutil.copy2(staged, target)
            os.chmod(target, 0o755)
        except OSError as exc:
            return None, f'the helper could not be cached: {exc}'
    return target, tr('меню-бар собран на этой машине', 'the menu bar helper was built on this machine')


class Tray:
    """The menu bar item, and the helper process that owns it.

    The helper is a child, so it is a candidate for an orphan; three things stop
    it: it exits by itself when the control socket closes, this object terminates
    it on an orderly quit, and a helper left over from a dead instance is reaped
    at the next start.
    """

    def __init__(self, layout, address, token, *, on_event=None, on_spawn=None, on_observing=None):
        self.layout = layout
        self.address = address
        self.token = token
        self.on_event = on_event
        self.on_spawn = on_spawn
        self.on_observing = on_observing
        self.process = None
        self.path = None
        self.reason = ''
        self.ready = {}
        self.log_path = layout.logs / 'tray.log'
        self.started_at = None
        self._stopped = False
        self._lock = threading.Lock()

    def start(self, *, wait_s=TRAY_READY_TIMEOUT_S):
        """Put the menu bar up without making anything wait for it.

        Compiling the helper and waiting for it to draw its item both happen in
        the background: the interface has to come up in the second the user asked
        for it, and a menu that appears a moment later is not noticed, while a
        window that appears twenty seconds later is.
        """
        thread = threading.Thread(target=self._bring_up, args=(wait_s,),
                                  name='desktop-tray', daemon=True)
        thread.start()
        return self.status()

    def _bring_up(self, wait_s):
        from .host import ensure_tray_helper
        path, reason = ensure_tray_helper(self.layout)
        with self._lock:
            if self._stopped:
                return
            self.reason = reason
        if path is None:
            return
        if not self.socket_path:
            with self._lock:
                self.reason = tr('нет локального сокета для меню-бара на этой платформе',
                                 'this platform has no local socket for the menu bar')
            return
        self.path = path
        self.log_path.parent.mkdir(parents=True, exist_ok=True)
        # A previous process may have reported success even when this launch fails.
        with tempfile.NamedTemporaryFile(dir=self.log_path.parent, delete=False) as log:
            try:
                os.replace(log.name, self.log_path)
            except OSError:
                Path(log.name).unlink(missing_ok=True)
                raise
            log.write(f'--- {time.strftime("%Y-%m-%d %H:%M:%S")} pid={os.getpid()} {path}\n'.encode('utf-8'))
            log.flush()
            try:
                process = subprocess.Popen(
                    [str(path), '--socket', str(self.socket_path)],
                    stdin=subprocess.PIPE, stdout=log, stderr=log,
                    cwd=str(self.layout.data), start_new_session=True)
                if process.stdin is not None:
                    with contextlib.suppress(OSError):
                        process.stdin.write((self.token + '\n').encode('utf-8'))
                        process.stdin.flush()
                    with contextlib.suppress(OSError):
                        process.stdin.close()
            except OSError as exc:
                with self._lock:
                    self.reason = f'the menu bar helper could not be started: {exc}'
                return
        with self._lock:
            # A quit that arrived while the helper was still compiling must not
            # leave a fresh menu bar item behind with nobody left to close it.
            if self._stopped:
                _terminate(process)
                return
            self.process = process
        self.started_at = time.time()
        if self.on_spawn is not None:
            with contextlib.suppress(Exception):
                self.on_spawn(process.pid)
        self._await_ready(wait_s)
        if (self.on_observing and self.ready.get('status_item') is True
                and self.ready.get('observing') is True and process.poll() is None):
            self.on_observing(True)
            try:
                process.wait()
            finally:
                self.on_observing(False)

    @property
    def socket_path(self):
        try:
            kind, target, _ = _parse_control_address(self.address)
        except (TypeError, ValueError):
            return ''
        return target if kind == 'unix' else ''

    def _await_ready(self, wait_s):
        """Wait for the helper to report what it created, so "the tray is up" is a fact."""
        from .host import journal
        deadline = time.monotonic() + float(wait_s)
        offset = 0
        report = None
        while time.monotonic() < deadline:
            if self.process is not None and self.process.poll() is not None:
                report = dict(error=f'the menu bar helper exited with {self.process.returncode}')
                break
            try:
                with self.log_path.open('rb') as handle:
                    handle.seek(offset)
                    chunk = handle.read(65536)
                    offset += chunk.rfind(b'\n') + 1
                    chunk = chunk[:chunk.rfind(b'\n') + 1]
            except OSError:
                chunk = b''
            for line in chunk.decode('utf-8', 'replace').splitlines():
                marker = line.find('ready ')
                if marker < 0:
                    continue
                try:
                    candidate = json.loads(line[marker + len('ready '):])
                    if (not isinstance(candidate, dict) or self.process is None
                            or candidate.get('pid') != self.process.pid):
                        continue
                    report = candidate
                except (ValueError, RecursionError):
                    report = dict(error='the menu bar helper reported unreadable state')
                break
            if report is not None:
                break
            time.sleep(0.2)
        if report is None:
            report = dict(error=tr('меню-бар не ответил за отведённое время',
                                   'the menu bar helper did not answer in time'))
        with self._lock:
            self.ready = report
            if not report.get('status_item'):
                # Not a reason to kill a working background: say what it said.
                self.reason = report.get('error') or tr('меню-бар не подтвердил элемент',
                                                        'the menu bar item was not confirmed')
        journal(self.layout, 'tray.ready', **{k: v for k, v in report.items() if k != 'frame'})

    def reap(self, previous=None):
        """Stop a menu bar item left behind by an instance that is gone.

        The helper exits by itself when the control socket closes, so this is
        the second line of defence, and it only ever signals a pid that the dead
        instance recorded as its own helper.
        """
        from .host import journal, stop_process
        pid = int(getattr(previous, 'tray_pid', 0) or 0)
        if not pid or (self.process is not None and pid == self.process.pid):
            return False
        if not stop_process(pid):
            return False
        journal(self.layout, 'tray.reaped', pid=pid)
        return True

    def event(self, name, body=None):
        """Forward a system event the helper reported to the observer."""
        if self.on_event is not None:
            self.on_event(name, body or {})
        return name

    def stop(self, timeout=5.0):
        with self._lock:
            self._stopped = True
            process, self.process = self.process, None
        if process is None or process.poll() is not None:
            return False
        return _terminate(process, timeout=timeout)

    def status(self):
        with self._lock:
            reason, ready = self.reason, dict(self.ready)
        alive = self.process is not None and self.process.poll() is None
        return dict(supported=self.path is not None, running=bool(alive),
                    pid=(self.process.pid if alive and self.process else 0),
                    path=str(self.path) if self.path else None,
                    reason=reason, ready=ready, started_at=self.started_at)


def _terminate(process, timeout=5.0):
    """End one of our children, escalating only if it refuses to go."""
    if process is None or process.poll() is not None:
        return False
    with contextlib.suppress(OSError):
        process.terminate()
    try:
        process.wait(timeout=timeout)
        return True
    except subprocess.TimeoutExpired:
        pass
    with contextlib.suppress(OSError):
        process.kill()
    with contextlib.suppress(subprocess.TimeoutExpired, OSError):
        process.wait(timeout=2.0)
    return True


def stop_process(pid, timeout=5.0):
    """Terminate a process we started, escalating only if it refuses to go."""
    if not pid or pid <= 1:
        return False
    try:
        done = subprocess.run(['ps', '-p', str(pid), '-o', 'command='],
                              capture_output=True, text=True, timeout=timeout)
        command = (done.stdout or '').strip()
    except (OSError, subprocess.SubprocessError):
        command = ''
    if not command or not re.search(r'/proxy-workbench-tray(?:-[0-9a-f]{16})? --socket /', command):
        # The pid was reused by something that is none of our business.
        return False
    for number in (signal.SIGTERM, signal.SIGKILL):
        try:
            os.kill(pid, number)
        except OSError:
            return True
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                return True
            time.sleep(0.1)
    return False


def _headline(run, available, say):
    """The one line the menu bar shows: what is happening, in this order."""
    if run.get('error'):
        return say('unreadable')
    phase = run['phase']
    progress = run['progress'] or {}
    done, total = progress.get('done'), progress.get('total')
    if run['running']:
        if phase == 'stopping':
            return say('stopping')
        numbers = f' {done}/{total}' if isinstance(done, int) and isinstance(total, int) and total else ''
        known = phase in ('scanning', 'collecting', 'exporting', 'starting', 'waiting')
        return (say(phase) if known else phase) + numbers
    if phase == 'error':
        return say('failed')
    return say('ready', count=available) if available else say('idle')


def _open_internet(state, say):
    """The connection of the page "Internet": with the page closed this menu is the only place that shows it."""
    if not state or state['phase'] == 'stopped' and not state['ready']:
        return []
    if state['phase'] == 'stopped':
        why = [dict(label=say('internetFailed'), enabled=False)] if state['failed'] else []
        return [*why, dict(label=say('internetConnect'), action='open-internet-start', enabled=True), *_places(state, say)]
    if state['stopping']:
        return [dict(label=say('internetStopping'), enabled=False)]
    off = dict(label=say('internetDisconnect'), action='open-internet-stop', enabled=True)
    pause = state.get('pause') or {}
    if state['phase'] == 'paused':
        return [dict(label=say('pausedUntil', time=clock(pause.get('until'))), enabled=False),
                dict(label=say('resume'), action='open-internet-resume', enabled=True), off]
    now = dict(connected='internetOn', starting='internetStarting', checking='internetSearching').get(state['phase'], 'internetLost')
    label, more = say(now), []
    if state.get('moving'):
        label = say('internetMoving')
    elif state.get('server'):                   # The way without a server has no country.
        code = state.get('country')
        label = say('internetOnIn', country=country_name(code, say.language)) if code else say('internetOnUnknown')
        if state.get('previous'):
            more = [dict(label=say('previous'), action='open-internet-back', enabled=True)]
        if state.get('other'):
            more.append(dict(label=say('internetOther'), action='open-internet-other', enabled=True))
    lines = [dict(label=label, enabled=False)]
    if pause.get('kind') == 'off':
        lines.append(dict(label=say('offAt', time=clock(pause['until'])), enabled=False))
    if state['phase'] == 'connected' and pause.get('can'):
        later = dict(label=say('offCancel'), action='open-internet-later-off') if pause.get('kind') == 'off' else dict(
            label=say('offHour'), action='open-internet-later')
        more.append(dict(label=say('pause'), items=[
            *(dict(label=say(f'pause{minutes}'), action=f'open-internet-pause:{minutes}') for minutes in (5, 15, 60)),
            dict(separator=True), later]))
    return [*lines, *more, *_places(state, say), off]


def clock(stamp):
    """The time of day on this computer."""
    return time.strftime('%H:%M', time.localtime(stamp)) if stamp else ''


def _places(state, say):
    """The menu of countries: the fastest one, the last three and those with a server that answers."""
    places = state.get('places')
    if not places:
        return []
    chosen = places['chosen']

    def rows(codes, by_name=False):
        named = [(country_name(code, say.language), code) for code in codes]
        named = sorted(named, key=lambda row: row[0].casefold()) if by_name else named
        return [dict(label=name, action='open-internet-country:' + code, checked=code == chosen) for name, code in named]
    recent, others = rows(places['recent']), rows(places['others'], by_name=True)     # Every test changes who is the fastest.
    items = [dict(label=say('countryFastest'), action='open-internet-country:', checked=not chosen)]
    for group in (recent, others):
        items += [dict(separator=True), *group] if group else []
    items += [dict(separator=True), dict(label=say('countryAll'), action='open-internet-countries')]
    if recent:
        items.append(dict(label=say('countryForget'), action='open-internet-forget'))
    return [dict(label=say('country'), items=items)]


def connection_state(state):
    """What the icon shows: `on`, `off`, `lost`, or None when nobody uses the page "Internet"."""
    if not state or state['phase'] == 'stopped' and not state['ready']:
        return None
    return {'connected': 'on', 'reconnecting': 'lost', 'blocked': 'lost'}.get(state['phase'], 'off')


def tray_menu(status):
    """The menu, built here so the helper has no product knowledge at all."""
    say = words(status.get('language') or i18n.LANG)
    run, pool = status['run'], status['pool']
    autostart = status['autostart'] or {}
    platform = status['platform'] or {}
    vault = status['vault'] or {}
    notice = status.get('migration')
    internet = _open_internet(status.get('open_internet'), say)
    # Who uses only the VPN and has never checked a proxy would read "start the check" as a check of the VPN.
    only_vpn = bool(internet) and not run.get('job') and status['headline'] == say('idle') and not any(
        pool[name] for name in ('available', 'in_use', 'expired'))
    lines = [] if only_vpn else [dict(label=status['headline'], enabled=False)]
    lines += internet
    proxy = status.get('system_proxy') or {}
    phase = proxy.get('state')
    if phase == 'active':
        label = say('systemProxyPersonal' if proxy.get('personal') else 'systemProxyShared')
        port = proxy.get('port')
        if type(port) is int and 1 <= port <= 65535:
            label += ' · ' + say('port', port=port)
        lines.append(dict(label=label, enabled=False))
        lines.append(dict(label=say('systemProxyOff'), action='system-proxy-stop', enabled=True))
    elif phase in ('starting', 'stopping', 'recovery', 'error'):
        lines.append(dict(label=say('systemProxy' + phase.capitalize()), enabled=False))
    if (status.get('gateway') or {}).get('lan'):
        lines.append(dict(label=say('lan'), enabled=False))
    parts = [say('pool', count=pool['available'])]
    if pool['in_use']:
        parts.append(say('used', count=pool['in_use']))
    if pool['expired']:
        parts.append(say('expired', count=pool['expired']))
    if not only_vpn:
        lines.append(dict(label=' · '.join(parts), enabled=False))
    extra = []
    if platform.get('last_wake'):
        extra.append(say('slept', seconds=f'{platform.get("slept_s") or 0:.0f}'))
    if platform.get('network_changed_at'):
        extra.append(say('network'))
    if vault.get('state') in ('locked', 'unavailable'):
        extra.append(say('secrets'))
    if extra:
        lines.append(dict(label=' · '.join(extra), enabled=False))
    if notice and notice.get('reason'):
        lines.append(dict(label=notice['reason'], enabled=False))
    version = status.get('available_version')
    if version and status.get('url'):
        ready = bool(status.get('update_ready'))        # Then one click is enough.
        lines.append(dict(label=say('update' if ready else 'version', version=version), enabled=True,
                          action='update' if ready else 'version'))
    menu = list(lines) + [dict(separator=True),
                          dict(label=say('open'), action='activate', enabled=bool(status.get('url')))]
    gateway = status.get('gateway') or {}
    if gateway.get('controllable'):
        if gateway.get('running'):
            menu.append(dict(label=say('gatewayPause'), action='gateway-pause'))
        else:
            menu.append(dict(label=say('gatewayStart'), action='gateway-resume'))
    if not only_vpn:
        menu += [dict(label=say('checkPause'), action='pause',
                      enabled=bool(run.get('running')) and run.get('phase') != 'stopping'),
                 dict(label=say('checkStart'), action='resume',
                      enabled=not run.get('running') and not run.get('error'))]
    menu += [dict(label=say('login'), action='autostart',
                  checked=bool(autostart.get('enabled')), enabled=bool(autostart.get('supported'))),
             dict(separator=True),
             dict(label=say('project'), action='project'),
             dict(label=say('quit'), action='quit')]
    return menu
