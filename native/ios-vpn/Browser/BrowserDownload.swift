// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI
import UniformTypeIdentifiers

@MainActor
final class BrowserDownload: ObservableObject {
    @Published var busy = false
    @Published var failed = false
    @Published var exporting = false
    private(set) var file: URL?
    private var task: Task<Void, Never>?

    func start(_ url: URL, proxy: BrowserProxy) {
        guard !busy, file == nil, BrowserAddress.allowed(url) else { return }
        busy = true
        failed = false
        task = Task {
            let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            do {
                let target = try await Self.fetch(url, proxy: proxy, folder: folder)
                try Task.checkCancellation()
                file = target
                exporting = true
            } catch {
                try? FileManager.default.removeItem(at: folder)
                if !Task.isCancelled { failed = true }
            }
            busy = false
        }
    }

    // Stream large responses and write files off the UI actor.
    nonisolated static func fetch(_ url: URL, proxy: BrowserProxy, folder: URL) async throws -> URL {
        guard BrowserAddress.allowed(url) else { throw URLError(.unsupportedURL) }
        try Task.checkCancellation()
        let limit = 64 * 1024 * 1024
        let session = proxy.session(timeout: 90)
        defer { session.invalidateAndCancel() }
        let (bytes, response) = try await session.bytes(from: url)
        guard let http = response as? HTTPURLResponse, http.statusCode == 200,
              response.expectedContentLength <= limit else { throw URLError(.badServerResponse) }
        let ext = response.mimeType.flatMap { UTType(mimeType: $0)?.preferredFilenameExtension } ?? "bin"
        let target = folder.appendingPathComponent("Download").appendingPathExtension(ext)
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
        var options: Data.WritingOptions = .withoutOverwriting
        #if os(iOS)
        options.insert(.completeFileProtection)
        #endif
        try Data().write(to: target, options: options)
        let handle = try FileHandle(forWritingTo: target)
        var closed = false
        defer { if !closed { try? handle.close() } }
        var count = 0
        var block = Data()
        for try await byte in bytes {
            guard count < limit else { throw URLError(.dataLengthExceedsMaximum) }
            count += 1
            block.append(byte)
            if block.count == 65536 {
                try Task.checkCancellation()
                try handle.write(contentsOf: block)
                block.removeAll(keepingCapacity: true)
            }
        }
        try Task.checkCancellation()
        try handle.write(contentsOf: block)
        try handle.close()
        closed = true
        return target
    }

    func cancel() {
        task?.cancel()
        failed = false
        if let file {
            try? FileManager.default.removeItem(at: file.deletingLastPathComponent())
            self.file = nil
        }
        exporting = false
    }
}

#if os(iOS)
struct DownloadPicker: UIViewControllerRepresentable {
    let file: URL
    func makeUIViewController(context: Context) -> UIDocumentPickerViewController {
        UIDocumentPickerViewController(forExporting: [file], asCopy: true)
    }
    func updateUIViewController(_ controller: UIDocumentPickerViewController, context: Context) {}
}
#endif
