import AppKit
import NetworkExtension

private func text(_ en: String, _ ru: String) -> String {
    Locale.preferredLanguages.first?.hasPrefix("ru") == true ? ru : en
}

private func statusText(_ status: NEVPNStatus) -> String {
    switch status {
    case .disconnected: return text("Disconnected", "Отключено")
    case .connecting: return text("Connecting…", "Подключение…")
    case .connected: return text("Connected", "Подключено")
    case .reasserting: return text("Reconnecting…", "Восстановление соединения…")
    case .disconnecting: return text("Disconnecting…", "Отключение…")
    case .invalid: return text("Inactive", "Неактивно")
    @unknown default: return text("Unknown", "Неизвестно")
    }
}

@MainActor final class PersonalApp: NSObject, NSApplicationDelegate {
    private let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 540, height: 410),
                                  styleMask: [.titled, .closable, .miniaturizable],
                                  backing: .buffered, defer: false)
    private let host = NSTextField(string: "")
    private let login = NSTextField(string: "")
    private let status = NSTextField(wrappingLabelWithString: "")
    private let save = NSButton()
    private let start = NSButton()
    private let stop = NSButton()
    private let remove = NSButton()
    private let reload = NSButton()
    private var session: PersonalSession?
    private var current: Snapshot?
    private var busy = false
    private var deferredRefresh = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        let appMenu = NSMenu()
        let quit = NSMenuItem(title: text("Quit Proxy Workbench VPN", "Закрыть Proxy Workbench VPN"),
                              action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appMenu.addItem(quit)
        menu.addItem(withTitle: "Proxy Workbench VPN", action: nil, keyEquivalent: "").submenu = appMenu
        let edit = NSMenu(title: text("Edit", "Правка"))
        for (caption, key, selector) in [(text("Cut", "Вырезать"), "x", #selector(NSText.cut(_:))),
                                         (text("Copy", "Копировать"), "c", #selector(NSText.copy(_:))),
                                         (text("Paste", "Вставить"), "v", #selector(NSText.paste(_:))),
                                         (text("Select All", "Выбрать всё"), "a", #selector(NSText.selectAll(_:)))] {
            edit.addItem(withTitle: caption, action: selector, keyEquivalent: key)
        }
        menu.addItem(withTitle: edit.title, action: nil, keyEquivalent: "").submenu = edit
        NSApp.mainMenu = menu
        window.title = serviceName
        window.isRestorable = false
        window.isReleasedWhenClosed = false
        let title = NSTextField(labelWithString: text("Personal VPN", "Личный VPN"))
        title.font = .systemFont(ofSize: 22, weight: .semibold)
        let info = NSTextField(wrappingLabelWithString: text(
            "Use your own IKEv2 service with a trusted server certificate and an EAP login. The server name must match its certificate. HTTP and SOCKS addresses cannot be used here.",
            "Нужен ваш сервер IKEv2 с доверенным сертификатом и входом EAP. Имя сервера должно соответствовать сертификату. Адреса HTTP и SOCKS сюда не подходят."))
        host.placeholderString = "vpn.example.org"
        login.placeholderString = text("Account name", "Имя пользователя")
        for field in [host, login] {
            field.isAutomaticTextCompletionEnabled = false
            field.maximumNumberOfLines = 1
        }
        let hostLabel = text("Server and remote ID", "Сервер и удалённый ID")
        let loginLabel = text("EAP username", "Имя пользователя EAP")
        host.setAccessibilityLabel(hostLabel)
        login.setAccessibilityLabel(loginLabel)
        let settings = NSGridView(views: [[NSTextField(labelWithString: hostLabel), host],
                                          [NSTextField(labelWithString: loginLabel), login]])
        settings.column(at: 0).xPlacement = .trailing
        settings.column(at: 1).xPlacement = .fill
        settings.rowSpacing = 10
        let buttons = NSStackView()
        buttons.orientation = .horizontal
        buttons.spacing = 8
        func button(_ control: NSButton, _ title: String, _ selector: Selector) {
            control.title = title
            control.bezelStyle = .rounded
            control.action = selector
            control.target = self
            buttons.addArrangedSubview(control)
        }
        button(save, text("Save", "Сохранить"), #selector(saveProfile))
        button(reload, text("Refresh", "Обновить"), #selector(refresh))
        button(remove, text("Remove", "Удалить"), #selector(removeProfile))
        let connection = NSStackView()
        connection.orientation = .horizontal
        connection.spacing = 8
        for (control, title, action) in [(start, text("Connect", "Подключить"), #selector(connect)),
                                         (stop, text("Disconnect", "Отключить"), #selector(disconnect))] {
            control.title = title
            control.bezelStyle = .rounded
            control.target = self
            control.action = action
            connection.addArrangedSubview(control)
        }
        status.isSelectable = true
        status.maximumNumberOfLines = 4
        let content = NSStackView(views: [title, info, settings, buttons, status, connection])
        content.orientation = .vertical
        content.alignment = .leading
        content.spacing = 15
        content.translatesAutoresizingMaskIntoConstraints = false
        let view = window.contentView!
        view.addSubview(content)
        NSLayoutConstraint.activate([
            content.leadingAnchor.constraint(equalTo: view.leadingAnchor, constant: 24),
            content.trailingAnchor.constraint(equalTo: view.trailingAnchor, constant: -24),
            content.topAnchor.constraint(equalTo: view.topAnchor, constant: 22),
            content.bottomAnchor.constraint(lessThanOrEqualTo: view.bottomAnchor, constant: -18),
            info.widthAnchor.constraint(equalTo: content.widthAnchor),
            status.widthAnchor.constraint(equalTo: content.widthAnchor),
            settings.widthAnchor.constraint(equalTo: content.widthAnchor)
        ])
        window.center()
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        guard let native = SystemVPN() else {
            show(nil, message: text("Unavailable. Use a provisioned, signed Personal VPN build as a regular user.",
                                    "Режим недоступен. Нужна подписанная сборка с правом Personal VPN и обычная учётная запись."))
            return
        }
        session = PersonalSession(native)
        NotificationCenter.default.addObserver(self, selector: #selector(observed),
                                               name: .NEVPNStatusDidChange, object: nil)
        refresh()
    }

    private func show(_ snapshot: Snapshot?, message: String? = nil, populate: Bool = false) {
        current = snapshot
        if let message {
            status.stringValue = message
        } else if let snapshot, let account = snapshot.account {
            let enabled = snapshot.enabled ? "" : text(" · Disabled", " · Выключено")
            status.stringValue = "\(statusText(snapshot.status))\(enabled)\n\(account.host) · \(account.user)"
        } else {
            status.stringValue = text("No profile saved by this app.", "У приложения нет сохранённого профиля.")
        }
        if populate {
            host.stringValue = snapshot?.account?.host ?? ""
            login.stringValue = snapshot?.account?.user ?? ""
        }
        let idle = snapshot?.idle == true && !busy
        host.isEnabled = idle
        login.isEnabled = idle
        save.isEnabled = idle
        remove.isEnabled = idle && snapshot?.account != nil
        start.isEnabled = idle && snapshot?.enabled == true && snapshot?.account != nil && snapshot?.status == .disconnected
        stop.isEnabled = !busy && snapshot?.canStop == true
        reload.isEnabled = !busy && session != nil
    }

    @objc private func observed() {
        if busy { deferredRefresh = true } else { perform(nil) }
    }
    @objc private func refresh() { perform(nil, populate: true) }

    private func perform(_ action: Operation?, password: String? = nil, populate: Bool = false) {
        guard let session, !busy else { return }
        let reviewed = current
        busy = true
        show(reviewed, message: text("Waiting for macOS…", "Ожидание macOS…"))
        Task { @MainActor in
            do {
                let snapshot: Snapshot
                if let action {
                    guard let reviewed else { throw VPNProblem.changed }
                    snapshot = try await session.apply(action, reviewed: reviewed, password: password)
                } else {
                    snapshot = try await session.refresh()
                }
                busy = false
                show(snapshot, populate: populate)
            } catch {
                busy = false
                show(nil, message: text(
                    "The operation could not be confirmed. Refresh and check the profile in System Settings before retrying.",
                    "Действие не подтверждено. Обновите состояние и проверьте профиль в системных настройках перед повтором."))
            }
            if deferredRefresh {
                deferredRefresh = false
                perform(nil)
            }
        }
    }

    private func ask(_ title: String, _ details: String, input: NSSecureTextField? = nil) -> Bool {
        let prompt = NSAlert()
        prompt.messageText = title
        prompt.informativeText = details
        prompt.addButton(withTitle: text("Cancel", "Отмена"))
        prompt.addButton(withTitle: title)
        if let input {
            input.frame = NSRect(x: 0, y: 0, width: 290, height: 24)
            input.placeholderString = text("EAP password", "Пароль EAP")
            prompt.accessoryView = input
            prompt.window.initialFirstResponder = input
        }
        let reviewed = current
        let approved = prompt.runModal() == .alertSecondButtonReturn
        return approved && !busy && current == reviewed
    }

    @objc private func saveProfile() {
        guard let account = try? Account(host: host.stringValue, user: login.stringValue) else {
            status.stringValue = text("Enter a full DNS name and an ASCII username without spaces.",
                                      "Укажите полное доменное имя и логин латиницей без пробелов.")
            return
        }
        let previous = current?.account.map { "\($0.host) · \($0.user)\n→ " } ?? ""
        let details = previous + "\(account.host) · \(account.user)\n\n" + text(
            "macOS will store the server and username. This does not connect. The password is requested each time you connect.",
            "macOS сохранит сервер и логин. Подключение выполняется отдельно. Пароль запрашивается при каждом подключении.")
        if ask(text("Save VPN", "Сохранить VPN"), details) { perform(.save(account), populate: true) }
    }

    @objc private func connect() {
        guard let account = current?.account,
              (try? Account(host: host.stringValue, user: login.stringValue)) == account else {
            status.stringValue = text("Save your changes or refresh before connecting.", "Сохраните изменения или обновите профиль.")
            return
        }
        let field = NSSecureTextField()
        defer { field.stringValue = "" }
        let details = "\(account.host) · \(account.user)\n\n" + text(
            "This changes the system routes and may interrupt access to local devices or the internet. Quitting the window does not stop the VPN. To disconnect use this app or System Settings.",
            "Изменятся системные маршруты. Возможна потеря доступа к локальным устройствам и интернету. Закрытие окна не отключает VPN. Для отключения используйте приложение или системные настройки.")
        if ask(text("Connect", "Подключить"), details, input: field), !field.stringValue.isEmpty {
            perform(.connect, password: field.stringValue)
        }
    }

    @objc private func disconnect() {
        guard let account = current?.account else { return }
        if ask(text("Disconnect", "Отключить"), account.host + "\n" + text(
            "Traffic may resume over the ordinary connection.", "Трафик может пойти через обычное подключение.")) {
            perform(.disconnect)
        }
    }

    @objc private func removeProfile() {
        guard let account = current?.account else { return }
        if ask(text("Remove saved VPN", "Удалить сохранённый VPN"), "\(account.host) · \(account.user)") {
            perform(.remove, populate: true)
        }
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
}

if CommandLine.arguments.dropFirst().elementsEqual(["--preflight"]) {
    // No preferences, sockets or session calls. Safe for offline packaging checks.
    let available = getuid() != 0 && authorizedApp()
    print(available ? #"{"personal_vpn":true}"# : #"{"personal_vpn":false}"#)
    exit(available ? 0 : 2)
}
MainActor.assumeIsolated {
    let app = NSApplication.shared
    let delegate = PersonalApp()
    app.delegate = delegate
    app.setActivationPolicy(.regular)
    withExtendedLifetime(delegate) { app.run() }
}
