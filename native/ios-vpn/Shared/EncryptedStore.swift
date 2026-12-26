// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
#if canImport(Security)
import Security
#endif

public protocol SecureKeyValueStore: Sendable {
    func read(key: String) -> Data?
    func write(key: String, data: Data) throws
    func delete(key: String)
}

/// In-memory secure store used in XCTests and Simulator previews.
public final class InMemorySecureStore: SecureKeyValueStore, @unchecked Sendable {
    private let lock = NSLock()
    private var storage: [String: Data] = [:]

    public init() {}

    public func read(key: String) -> Data? {
        lock.lock()
        defer { lock.unlock() }
        return storage[key]
    }

    public func write(key: String, data: Data) throws {
        lock.lock()
        defer { lock.unlock() }
        storage[key] = data
    }

    public func delete(key: String) {
        lock.lock()
        defer { lock.unlock() }
        storage[key] = nil
    }
}

#if canImport(Security)
/// Device Keychain store scoped to this device (`AfterFirstUnlockThisDeviceOnly`).
public struct KeychainSecureStore: SecureKeyValueStore {
    private let service: String

    private let accessGroup: String?
    static let tunnel = KeychainSecureStore(service: "org.proxyworkbench.vpn.tunnel",
                                            accessGroup: VPNSystemProfile.appGroupID)

    public init(service: String = "org.proxyworkbench.vpn.store", accessGroup: String? = nil) {
        self.accessGroup = accessGroup
        self.service = service
    }

    public func read(key: String) -> Data? {
        var query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: key,
            kSecReturnData as String: true,
            kSecMatchLimit as String: kSecMatchLimitOne,
        ]
        if let accessGroup { query[kSecAttrAccessGroup as String] = accessGroup }
        var result: AnyObject?
        guard SecItemCopyMatching(query as CFDictionary, &result) == errSecSuccess else {
            return nil
        }
        return result as? Data
    }

    public func write(key: String, data: Data) throws {
        var query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: key,
        ]
        if let accessGroup { query[kSecAttrAccessGroup as String] = accessGroup }
        let attributes: [String: Any] = [
            kSecValueData as String: data,
            kSecAttrAccessible as String: kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly,
        ]
        let status = SecItemUpdate(query as CFDictionary, attributes as CFDictionary)
        if status == errSecItemNotFound {
            var newItem = query
            newItem[kSecValueData as String] = data
            newItem[kSecAttrAccessible as String] = kSecAttrAccessibleAfterFirstUnlockThisDeviceOnly
            let addStatus = SecItemAdd(newItem as CFDictionary, nil)
            guard addStatus == errSecSuccess else {
                throw StoreError.keychainStatus(Int(addStatus))
            }
        } else if status != errSecSuccess {
            throw StoreError.keychainStatus(Int(status))
        }
    }

    public func delete(key: String) {
        var query: [String: Any] = [
            kSecClass as String: kSecClassGenericPassword,
            kSecAttrService as String: service,
            kSecAttrAccount as String: key,
        ]
        if let accessGroup { query[kSecAttrAccessGroup as String] = accessGroup }
        SecItemDelete(query as CFDictionary)
    }
}
#endif

public enum StoreError: Error, Equatable, Sendable {
    case keychainStatus(Int)
}

/// Encrypted persistence for app settings, own servers, and subscriptions. Never logs credentials.
public struct EncryptedStore: Sendable {
    private static let settingsKey = "settings-v1"
    private static let ownServersKey = "own-servers-v1"
    private static let subscriptionsKey = "subscriptions-v1"

    private let backend: any SecureKeyValueStore
    private let encoder = JSONEncoder()
    private let decoder = JSONDecoder()

    public init(backend: any SecureKeyValueStore) {
        self.backend = backend
    }

    public static func defaultStore() -> EncryptedStore {
        #if canImport(Security) && !targetEnvironment(simulator) && !os(macOS)
        return EncryptedStore(backend: KeychainSecureStore())
        #else
        return EncryptedStore(backend: InMemorySecureStore())
        #endif
    }

    public func loadSettings() -> AppSettings {
        guard let data = backend.read(key: Self.settingsKey),
              let settings = try? decoder.decode(AppSettings.self, from: data) else {
            return .default
        }
        return settings
    }

    public func saveSettings(_ settings: AppSettings) throws {
        let data = try encoder.encode(settings)
        try backend.write(key: Self.settingsKey, data: data)
    }

    public func loadOwnServers() -> [ServerNode] {
        guard let data = backend.read(key: Self.ownServersKey),
              let nodes = try? decoder.decode([ServerNode].self, from: data) else {
            return []
        }
        return nodes
    }

    public func saveOwnServers(_ servers: [ServerNode]) throws {
        let trimmed = Array(servers.prefix(ShareLinkParser.maxServers))
        let data = try encoder.encode(trimmed)
        try backend.write(key: Self.ownServersKey, data: data)
    }

    public func loadSubscriptions() -> [SubscriptionEntry] {
        guard let data = backend.read(key: Self.subscriptionsKey),
              let subs = try? decoder.decode([SubscriptionEntry].self, from: data) else {
            return []
        }
        return subs
    }

    public func saveSubscriptions(_ subs: [SubscriptionEntry]) throws {
        let data = try encoder.encode(subs)
        try backend.write(key: Self.subscriptionsKey, data: data)
    }

    public func eraseAll() {
        backend.delete(key: Self.settingsKey)
        backend.delete(key: Self.ownServersKey)
        backend.delete(key: Self.subscriptionsKey)
    }
}
