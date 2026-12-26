// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import SwiftUI
#if canImport(AVFoundation) && canImport(UIKit)
import AVFoundation
import CoreImage
import PhotosUI
import UIKit
#endif

public struct QRScannerView: View {
    public let palette: PWPalette
    public let onCodeScanned: (String) -> Void
    @Environment(\.dismiss) private var dismiss

    @ViewState private var manualText = ""
    @ViewState private var errorText: String?
    #if canImport(PhotosUI) && canImport(UIKit)
    @ViewState private var pickedPhoto: PhotosPickerItem?
    #endif

    public init(palette: PWPalette, onCodeScanned: @escaping (String) -> Void) {
        self.palette = palette
        self.onCodeScanned = onCodeScanned
    }

    public var body: some View {
        NavigationStack {
            ZStack {
                palette.background.ignoresSafeArea()
                VStack(spacing: 18) {
                    #if canImport(AVFoundation) && canImport(UIKit) && !targetEnvironment(simulator)
                    CameraQRPreview(onScanned: onCodeScanned)
                        .frame(maxWidth: .infinity, minHeight: 280, maxHeight: 340)
                        .clipShape(RoundedRectangle(cornerRadius: 20, style: .continuous))
                        .overlay(RoundedRectangle(cornerRadius: 20).stroke(palette.accent, lineWidth: 2))
                    #else
                    VStack(spacing: 12) {
                        Image(systemName: "qrcode.viewfinder")
                            .font(.system(size: 56))
                            .foregroundStyle(palette.accent)
                        Text(L10n.t("ios_qr_simulator_hint"))
                            .font(.subheadline)
                            .foregroundStyle(palette.muted)
                            .multilineTextAlignment(.center)
                    }
                    .frame(maxWidth: .infinity)
                    .padding(28)
                    .background(RoundedRectangle(cornerRadius: 20).fill(palette.surface))
                    .overlay(RoundedRectangle(cornerRadius: 20).stroke(palette.border, lineWidth: 1))
                    #endif

                    #if canImport(PhotosUI) && canImport(UIKit)
                    PhotosPicker(selection: $pickedPhoto, matching: .images) {
                        Label(L10n.t("ios_qr_pick_photo"), systemImage: "photo")
                            .font(.headline.weight(.semibold))
                            .foregroundStyle(palette.text)
                            .frame(maxWidth: .infinity)
                            .padding(.vertical, 14)
                            .background(RoundedRectangle(cornerRadius: 16).fill(palette.surface))
                            .overlay(RoundedRectangle(cornerRadius: 16).stroke(palette.border, lineWidth: 1))
                    }
                    .task(id: pickedPhoto) {
                        if let pickedPhoto { await decodePhotoItem(pickedPhoto) }
                    }
                    #endif

                    HStack(spacing: 8) {
                        TextField(L10n.t("own_line"), text: $manualText)
                            .padding(12)
                            .background(RoundedRectangle(cornerRadius: 12).fill(palette.surface))
                            .overlay(RoundedRectangle(cornerRadius: 12).stroke(palette.border, lineWidth: 1))
                            .foregroundStyle(palette.text)
                        Button(L10n.t("add")) {
                            let cleaned = manualText.trimmingCharacters(in: .whitespacesAndNewlines)
                            if !cleaned.isEmpty {
                                onCodeScanned(cleaned)
                            }
                        }
                        .padding(.horizontal, 16)
                        .padding(.vertical, 12)
                        .background(RoundedRectangle(cornerRadius: 12).fill(palette.accent))
                        .foregroundStyle(palette.isDark ? Color(hex: 0x062018) : .white)
                        .font(.headline)
                    }

                    if let errorText {
                        Text(errorText)
                            .font(.caption)
                            .foregroundStyle(palette.bad)
                    }

                    Spacer()
                }
                .padding(18)
            }
            .navigationTitle(L10n.t("ios_qr_title"))
            #if canImport(UIKit)
            .navigationBarTitleDisplayMode(.inline)
            #endif
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button(L10n.t("close")) { dismiss() }
                }
            }
        }
    }

    #if canImport(PhotosUI) && canImport(UIKit)
    private func decodePhotoItem(_ item: PhotosPickerItem) async {
        guard let data = try? await item.loadTransferable(type: Data.self),
              !Task.isCancelled, data.count <= 16 * 1024 * 1024,
              let source = CGImageSourceCreateWithData(data as CFData, nil),
              let image = CGImageSourceCreateThumbnailAtIndex(source, 0, [
                  kCGImageSourceCreateThumbnailFromImageAlways: true,
                  kCGImageSourceThumbnailMaxPixelSize: 2048,
                  kCGImageSourceCreateThumbnailWithTransform: true
              ] as CFDictionary),
              let detector = CIDetector(ofType: CIDetectorTypeQRCode, context: nil, options: [CIDetectorAccuracy: CIDetectorAccuracyHigh]) else {
            errorText = L10n.t("error_key")
            return
        }
        let features = detector.features(in: CIImage(cgImage: image)).compactMap { ($0 as? CIQRCodeFeature)?.messageString }
        if let first = features.first, !first.isEmpty {
            onCodeScanned(first)
        } else {
            errorText = L10n.t("error_key")
        }
    }
    #endif
}

#if canImport(AVFoundation) && canImport(UIKit) && !targetEnvironment(simulator)
private struct CameraQRPreview: UIViewControllerRepresentable {
    let onScanned: (String) -> Void

    func makeUIViewController(context: Context) -> CameraQRViewController {
        let controller = CameraQRViewController()
        controller.onScanned = onScanned
        return controller
    }

    func updateUIViewController(_ uiViewController: CameraQRViewController, context: Context) {}
}

private final class CameraQRViewController: UIViewController, AVCaptureMetadataOutputObjectsDelegate {
    var onScanned: ((String) -> Void)?
    private let session = AVCaptureSession()
    private var previewLayer: AVCaptureVideoPreviewLayer?
    private var didEmit = false

    override func viewDidLoad() {
        super.viewDidLoad()
        guard let device = AVCaptureDevice.default(for: .video),
              let input = try? AVCaptureDeviceInput(device: device),
              session.canAddInput(input) else {
            return
        }
        session.addInput(input)
        let output = AVCaptureMetadataOutput()
        if session.canAddOutput(output) {
            session.addOutput(output)
            output.setMetadataObjectsDelegate(self, queue: .main)
            output.metadataObjectTypes = [.qr]
        }
        let preview = AVCaptureVideoPreviewLayer(session: session)
        preview.videoGravity = .resizeAspectFill
        preview.frame = view.bounds
        view.layer.addSublayer(preview)
        previewLayer = preview
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            self?.session.startRunning()
        }
    }

    override func viewDidLayoutSubviews() {
        super.viewDidLayoutSubviews()
        previewLayer?.frame = view.bounds
    }

    override func viewWillDisappear(_ animated: Bool) {
        super.viewWillDisappear(animated)
        if session.isRunning {
            session.stopRunning()
        }
    }

    func metadataOutput(_ output: AVCaptureMetadataOutput, didOutput metadataObjects: [AVMetadataObject], from connection: AVCaptureConnection) {
        guard !didEmit,
              let item = metadataObjects.first as? AVMetadataMachineReadableCodeObject,
              let value = item.stringValue, !value.isEmpty else {
            return
        }
        didEmit = true
        session.stopRunning()
        onScanned?(value)
    }
}
#endif
