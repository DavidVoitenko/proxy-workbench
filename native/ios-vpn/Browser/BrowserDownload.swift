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
    private static let limit = 64 * 1024 * 1024

    func start(_ url: URL, proxy: BrowserProxy) {
        guard !busy, file == nil, BrowserAddress.allowed(url) else { return }
        busy = true
        failed = false
        task = Task {
            let session = proxy.session(timeout: 90)
            defer { session.invalidateAndCancel() }
            let folder = FileManager.default.temporaryDirectory.appendingPathComponent(UUID().uuidString)
            do {
                let (bytes, response) = try await session.bytes(from: url)
                guard let http = response as? HTTPURLResponse, http.statusCode == 200,
                      response.expectedContentLength <= Self.limit else { throw URLError(.badServerResponse) }
                let ext = response.mimeType.flatMap { UTType(mimeType: $0)?.preferredFilenameExtension } ?? "bin"
                let target = folder.appendingPathComponent("Download").appendingPathExtension(ext)
                try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: false)
                try Data().write(to: target, options: [.withoutOverwriting, .completeFileProtection])
                let handle = try FileHandle(forWritingTo: target)
                defer { try? handle.close() }
                var count = 0
                var block = Data()
                for try await byte in bytes {
                    guard count < Self.limit else { throw URLError(.dataLengthExceedsMaximum) }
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
                file = target
                exporting = true
            } catch {
                try? FileManager.default.removeItem(at: folder)
                if !Task.isCancelled { failed = true }
            }
            busy = false
        }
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

struct DownloadPicker: UIViewControllerRepresentable {
    let file: URL
    func makeUIViewController(context: Context) -> UIDocumentPickerViewController {
        UIDocumentPickerViewController(forExporting: [file], asCopy: true)
    }
    func updateUIViewController(_ controller: UIDocumentPickerViewController, context: Context) {}
}
