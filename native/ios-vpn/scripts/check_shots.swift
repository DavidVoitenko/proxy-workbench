// SPDX-License-Identifier: GPL-3.0-only WITH App-Store-exception
import Foundation
import ImageIO
import CoreGraphics

// Ignore system bars. Even a blank app can show a clock and a home indicator.
func pixels(_ path: String) -> [UInt8]? {
    let url = URL(fileURLWithPath: path)
    guard let size = try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize,
          (4097...32_000_000).contains(size),
          let source = CGImageSourceCreateWithURL(url as CFURL, nil),
          let frame = CGImageSourceCreateThumbnailAtIndex(source, 0, [
              kCGImageSourceCreateThumbnailFromImageAlways: true,
              kCGImageSourceThumbnailMaxPixelSize: 640
          ] as CFDictionary),
          frame.width >= 240, frame.height >= 240 else { return nil }
    let area = CGRect(x: 0, y: 0, width: frame.width, height: frame.height)
    guard let crop = frame.cropping(to: area.insetBy(dx: 4, dy: area.height * 0.1)),
          let ctx = CGContext(data: nil, width: 160, height: 240, bitsPerComponent: 8,
                              bytesPerRow: 160, space: CGColorSpaceCreateDeviceGray(), bitmapInfo: 0),
          let buffer = ctx.data else { return nil }
    ctx.draw(crop, in: CGRect(x: 0, y: 0, width: 160, height: 240))
    return Array(UnsafeBufferPointer(start: buffer.assumingMemoryBound(to: UInt8.self), count: 160 * 240))
}

var seen = Set<[UInt8]>()
guard CommandLine.arguments.count > 1 else { exit(2) }
for path in CommandLine.arguments.dropFirst() {
    guard let values = pixels(path), let lo = values.min(), let hi = values.max(),
          hi - lo >= 60, Set(values).count >= 24, seen.insert(values).inserted else {
        print("Invalid, blank or duplicate app screenshot: \(path)")
        exit(1)
    }
    print("OK \(path) (\(lo)...\(hi))")
}
