import AppKit
import Network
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
    private let window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 620, height: 610),
                                  styleMask: [.titled, .closable, .miniaturizable],
                                  backing: .buffered, defer: false)
    private var list: ProfileList?
    private let picker = NSPopUpButton()
    private let name = NSTextField(string: "")
    private let applyProfile = NSButton()
    private let forget = NSButton()
    private let host = NSTextField(string: "")
    private let login = NSTextField(string: "")
    private let status = NSTextField(wrappingLabelWithString: "")
    private let save = NSButton()
    private let start = NSButton()
    private let stop = NSButton()
    private let cancelRetry = NSButton()
    private var monitor: NWPathMonitor?
    private var retryTask: Task<Void, Never>?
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
        name.placeholderString = text("Home or work", "Дом или работа")
        picker.autoenablesItems = false
        picker.target = self
        picker.action = #selector(choose)
        for field in [name, host, login] {
            field.isAutomaticTextCompletionEnabled = false
            field.maximumNumberOfLines = 1
        }
        let hostLabel = text("Server and remote ID", "Сервер и удалённый ID")
        let loginLabel = text("EAP username", "Имя пользователя EAP")
        host.setAccessibilityLabel(hostLabel)
        login.setAccessibilityLabel(loginLabel)
        let listLabel = text("Connection", "Подключение")
        let nameLabel = text("Name", "Название")
        picker.setAccessibilityLabel(listLabel)
        name.setAccessibilityLabel(nameLabel)
        let settings = NSGridView(views: [[NSTextField(labelWithString: listLabel), picker],
                                          [NSTextField(labelWithString: nameLabel), name],
                                          [NSTextField(labelWithString: hostLabel), host],
                                          [NSTextField(labelWithString: loginLabel), login]])
        settings.column(at: 0).xPlacement = .trailing
        settings.column(at: 1).xPlacement = .fill
        settings.rowSpacing = 10
        let buttons = NSStackView()
        buttons.orientation = .horizontal
        buttons.spacing = 8
        let system = NSStackView()
        let connection = NSStackView()
        for row in [system, connection] {
            row.orientation = .horizontal
            row.spacing = 8
        }
        func button(_ row: NSStackView, _ control: NSButton, _ title: String, _ selector: Selector) {
            control.title = title
            control.bezelStyle = .rounded
            control.action = selector
            control.target = self
            row.addArrangedSubview(control)
        }
        button(buttons, save, text("Save to list", "Сохранить в список"), #selector(saveProfile))
        button(buttons, forget, text("Forget", "Забыть"), #selector(forgetProfile))
        button(buttons, applyProfile, text("Apply to macOS", "Применить в macOS"), #selector(installProfile))
        button(system, reload, text("Refresh", "Обновить"), #selector(refresh))
        button(system, remove, text("Remove from macOS", "Удалить из macOS"), #selector(removeProfile))
        button(connection, start, text("Connect", "Подключить"), #selector(connect))
        button(connection, stop, text("Disconnect", "Отключить"), #selector(disconnect))
        button(connection, cancelRetry, text("Cancel retry", "Отменить повтор"), #selector(disarm))
        status.isSelectable = true
        status.maximumNumberOfLines = 4
        let installed = NSTextField(labelWithString: text("System VPN", "Системный VPN"))
        installed.font = .boldSystemFont(ofSize: 14)
        let content = NSStackView(views: [title, info, settings, buttons, installed, status, connection, system])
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
        NotificationCenter.default.addObserver(self, selector: #selector(statusChanged(_:)),
                                               name: .NEVPNStatusDidChange, object: nil)
        NotificationCenter.default.addObserver(self, selector: #selector(configurationChanged(_:)),
                                               name: .NEVPNConfigurationChange, object: nil)
        let workspace = NSWorkspace.shared.notificationCenter
        workspace.addObserver(self, selector: #selector(willSleep(_:)), name: NSWorkspace.willSleepNotification, object: nil)
        workspace.addObserver(self, selector: #selector(didWake(_:)), name: NSWorkspace.didWakeNotification, object: nil)
        refresh()
    }

    private var selected: Profile? {
        let index = picker.indexOfSelectedItem - 2
        guard let list, list.entries.indices.contains(index) else { return nil }
        return list.entries[index]
    }

    private func populateList(_ snapshot: Snapshot, selecting: Profile?) {
        let folder = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first
        list = folder.flatMap { try? ProfileList(directory: $0.appendingPathComponent(identifier)) }
        picker.removeAllItems()
        picker.addItem(withTitle: text("New connection", "Новое подключение"))
        picker.addItem(withTitle: text("Installed VPN", "Установленный VPN"))
        picker.item(at: 1)?.isEnabled = snapshot.account != nil
        let entries = list?.entries ?? []
        for entry in entries { picker.addItem(withTitle: "• " + entry.name) }
        if let index = entries.firstIndex(where: { $0.account == (selecting?.account ?? snapshot.account) }) {
            picker.selectItem(at: index + 2)
        } else {
            picker.selectItem(at: snapshot.account == nil ? 0 : 1)
        }
        fillFields()
    }

    private func fillFields() {
        let account = picker.indexOfSelectedItem == 1 ? current?.account : selected?.account
        name.stringValue = selected?.name ?? ""
        host.stringValue = account?.host ?? ""
        login.stringValue = account?.user ?? ""
    }

    @objc private func choose() {
        guard !busy, current?.idle == true else { return }
        session?.cancelRetry()
        fillFields()
        show(current)
    }

    private func show(_ snapshot: Snapshot?, message: String? = nil, populate: Bool = false,
                      selecting: Profile? = nil) {
        current = snapshot
        if let message {
            status.stringValue = message
        } else if let snapshot, let account = snapshot.account {
            let enabled = snapshot.enabled ? "" : text(" · Disabled", " · Выключено")
            let retry = session?.waiting == true
                ? text("Waiting to retry once", "Ожидание повторной попытки")
                : text("One retry allowed", "Разрешена одна повторная попытка")
            status.stringValue = "\(statusText(snapshot.status))\(enabled)\n\(account.host) · \(account.user)"
                + (session?.retryEnabled == true ? "\n" + retry : "")
        } else {
            status.stringValue = text("No VPN installed by this app.", "Приложение ещё не установило VPN в macOS.")
        }
        if populate, let snapshot { populateList(snapshot, selecting: selecting) }
        if list == nil && snapshot != nil && message == nil {
            status.stringValue += "\n" + text("Cannot read the local list. Check the file and refresh.",
                                               "Список недоступен. Проверьте файл и обновите данные.")
        }
        cancelRetry.isHidden = session?.retryEnabled != true
        let idle = snapshot?.idle == true && !busy && session?.waiting != true
        let editable = idle && list != nil && selected == nil
        picker.isEnabled = idle && list != nil
        name.isEnabled = editable
        host.isEnabled = editable && picker.indexOfSelectedItem == 0
        login.isEnabled = host.isEnabled
        save.isEnabled = editable
        forget.isEnabled = idle && selected != nil
        applyProfile.isEnabled = idle && selected != nil
            && (selected?.account != snapshot?.account || snapshot?.enabled != true)
        remove.isEnabled = idle && snapshot?.account != nil
        start.isEnabled = idle && picker.indexOfSelectedItem != 0
            && (selected == nil || selected?.account == snapshot?.account) && snapshot?.enabled == true && snapshot?.account != nil && snapshot?.status == .disconnected
        stop.isEnabled = !busy && snapshot?.canStop == true
        reload.isEnabled = !busy && session != nil
        if !busy { scheduleRetry() }
    }

    private func stopMonitoring() {
        retryTask?.cancel()
        retryTask = nil
        monitor?.cancel()
        monitor = nil
        session?.pathChanged(available: false)
    }

    private func scheduleRetry() {
        guard let session, session.shouldMonitor else { stopMonitoring(); return }
        if monitor == nil {
            let path = NWPathMonitor()
            monitor = path
            path.pathUpdateHandler = { [weak self, weak path] update in
                MainActor.assumeIsolated {
                    guard let self, let path, self.monitor === path else { return }
                    self.session?.pathChanged(available: update.status == .satisfied)
                    self.observed()
                }
            }
            path.start(queue: .main)
        }
        retryTask?.cancel()
        guard let ticket = session.retryTicket else { return }
        retryTask = Task { @MainActor [weak self] in
            do { try await Task.sleep(for: .seconds(2)) } catch { return }
            guard let self, !self.busy, ticket == self.session?.retryTicket else { return }
            self.perform(nil, ticket: ticket)
        }
    }

    @objc private func disarm() {
        session?.cancelRetry()
        stopMonitoring()
        show(current)
    }

    @objc private func willSleep(_ notification: Notification) {
        session?.sleeping(true)
        stopMonitoring()
    }

    @objc private func didWake(_ notification: Notification) {
        session?.sleeping(false)
        observed()
    }

    @objc private func configurationChanged(_ notification: Notification) {
        session?.configurationChanged()
        observed()
    }

    @objc private func statusChanged(_ notification: Notification) {
        session?.statusChanged((notification.object as? NEVPNConnection)?.status)
        observed()
    }

    private func observed() {
        if busy { deferredRefresh = true } else { perform(nil) }
    }
    @objc private func refresh() { perform(nil, populate: true) }

    private func perform(_ command: (action: Operation, review: PersonalSession.Review)?,
                         password: String? = nil, populate: Bool = false,
                         retryOnce: Bool = false, ticket: Int? = nil) {
        guard let session, !busy else { return }
        let previous = current
        busy = true
        show(previous, message: text("Waiting for macOS…", "Ожидание macOS…"))
        Task { @MainActor in
            do {
                let snapshot: Snapshot
                if let command {
                    snapshot = try await session.apply(command.action, reviewed: command.review, password: password,
                                                       retryOnce: retryOnce)
                } else {
                    snapshot = try await session.refresh(retryTicket: ticket)
                }
                busy = false
                if case .keep(let profile, _) = command?.action {
                    show(snapshot, populate: true, selecting: profile)
                } else {
                    show(snapshot, populate: populate || snapshot.account != previous?.account)
                }
            } catch VPNProblem.expiredReview {
                // A notification during load also queues a refresh. Keep
                // the explanation visible until the user acknowledges it.
                explainExpiredReview()
                busy = false
                deferredRefresh = true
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

    private func explainExpiredReview() {
        let alert = NSAlert()
        alert.messageText = text("Confirmation expired", "Подтверждение устарело")
        alert.informativeText = text(
            "No action was taken. Refresh and check the system VPN before trying again.",
            "Действие отменено. Обновите данные и проверьте системный VPN перед повтором.")
        alert.beginSheetModal(for: window)
    }

    private func ask(_ title: String, _ details: String, action: Operation, populate: Bool = false,
                     input: NSSecureTextField? = nil, retry: NSButton? = nil) {
        guard let session, let snapshot = current, !busy else { return }
        let review = session.review(snapshot)
        let prompt = NSAlert()
        prompt.messageText = title
        prompt.informativeText = details
        prompt.addButton(withTitle: text("Cancel", "Отмена"))
        prompt.addButton(withTitle: title)
        if let input, let retry {
            let accessory = NSView(frame: NSRect(x: 0, y: 0, width: 340, height: 60))
            input.frame = NSRect(x: 0, y: 34, width: 340, height: 24)
            input.placeholderString = text("EAP password", "Пароль EAP")
            retry.frame = NSRect(x: 0, y: 0, width: 340, height: 24)
            accessory.addSubview(input)
            accessory.addSubview(retry)
            prompt.accessoryView = accessory
            prompt.window.initialFirstResponder = input
        }
        guard prompt.runModal() == .alertSecondButtonReturn else { return }
        guard !busy, current == snapshot else {
            input?.stringValue = ""
            explainExpiredReview()
            return
        }
        if input?.stringValue.isEmpty == true { return }
        perform((action, review), password: input?.stringValue, populate: populate, retryOnce: retry?.state == .on)
    }

    @objc private func saveProfile() {
        guard let list, let account = try? Account(host: host.stringValue, user: login.stringValue),
              let profile = try? Profile(name: name.stringValue, account: account) else {
            status.stringValue = text("Enter a name (1–48 letters, digits, spaces or .-_()), a full DNS name and an ASCII username without spaces.",
                                      "Укажите название (1–48 букв, цифр, пробелов или .-_()), полное доменное имя и логин ASCII без пробелов.")
            return
        }
        guard list.canAdd(profile) else {
            status.stringValue = text("Use a unique name and account. The list holds up to 64 connections.",
                                      "Название и учётная запись должны быть уникальными. В списке до 64 подключений.")
            return
        }
        let details = "\(profile.name)\n\(account.host) · \(account.user)\n\n" + text(
            "Save these details locally without a password. Apply separately to change the system VPN.",
            "Сведения сохранятся на этом Mac без пароля. Примените запись отдельно для изменения системного VPN.")
        ask(text("Save to list", "Сохранить в список"), details, action: .keep(profile, list))
    }

    @objc private func forgetProfile() {
        guard let list, let entry = selected else { return }
        let details = "\(entry.name)\n\(entry.account.host) · \(entry.account.user)\n\n" + text(
            "The installed VPN will stay in macOS.", "Установленный VPN останется в macOS.")
        ask(text("Forget", "Забыть"), details, action: .forget(entry, list), populate: true)
    }

    @objc private func installProfile() {
        guard let list, let entry = selected else { return }
        if let previous = current?.account, !list.entries.contains(where: { $0.account == previous }) {
            status.stringValue = text("First select Installed VPN, give it a name and save it to the list.",
                                      "Сначала выберите «Установленный VPN», дайте ему название и сохраните в список.")
            return
        }
        let previous = current?.account.map { "\($0.host) · \($0.user)\n→ " } ?? ""
        let details = previous + "\(entry.name)\n\(entry.account.host) · \(entry.account.user)\n\n" + text(
            "macOS will store the server and username. Choose Connect separately to enter the password.",
            "macOS сохранит сервер и логин. Чтобы ввести пароль, отдельно выберите «Подключить».")
        ask(text("Apply to macOS", "Применить в macOS"), details, action: .install(entry, list), populate: true)
    }

    @objc private func connect() {
        guard let account = current?.account,
              (try? Account(host: host.stringValue, user: login.stringValue)) == account else {
            status.stringValue = text("Save your changes or refresh before connecting.", "Сохраните изменения или обновите профиль.")
            return
        }
        let field = NSSecureTextField()
        let retry = NSButton(checkboxWithTitle: text("Retry once after sleep or network loss",
                                                     "Один повтор после сна или потери сети"), target: nil, action: nil)
        retry.state = .off
        defer { field.stringValue = "" }
        let details = "\(account.host) · \(account.user)\n\n" + text(
            "This changes the system routes and may interrupt access to local devices or the internet. Quitting the window does not stop the VPN. To disconnect use this app or System Settings.",
            "Изменятся системные маршруты. Возможна потеря доступа к локальным устройствам и интернету. Закрытие окна не отключает VPN. Для отключения используйте приложение или системные настройки.")
            + "\n\n" + text(
                "Optional retry keeps the password in app memory until the attempt, cancellation or exit. The VPN can restart automatically on another network.",
                "Для повтора пароль останется в памяти приложения до попытки, отмены или выхода. VPN может подключиться автоматически в другой сети.")
        ask(text("Connect", "Подключить"), details, action: .connect, input: field, retry: retry)
    }

    @objc private func disconnect() {
        guard let account = current?.account else { return }
        if session?.retryEnabled == true { disarm() }
        ask(text("Disconnect", "Отключить"), account.host + "\n" + text(
            "Traffic may resume over the ordinary connection.", "Трафик может пойти через обычное подключение."),
            action: .disconnect)
    }

    @objc private func removeProfile() {
        guard let account = current?.account else { return }
        let details = "\(account.host) · \(account.user)\n\n" + text(
            "Saved list entries will stay on this Mac.", "Записи в списке останутся на этом Mac.")
        ask(text("Remove from macOS", "Удалить из macOS"), details, action: .remove, populate: true)
    }

    func applicationWillTerminate(_ notification: Notification) {
        session?.cancelRetry()
        stopMonitoring()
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
