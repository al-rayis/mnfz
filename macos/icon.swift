import AppKit

let directory = URL(fileURLWithPath: CommandLine.arguments[1]).appendingPathComponent("Mnfz.iconset")
try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)

for size in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let px = size * scale
        let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: px, pixelsHigh: px,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        let transform = NSAffineTransform()
        transform.scale(by: CGFloat(px) / 1024)
        transform.concat()
        let tile = NSBezierPath(roundedRect: NSRect(x: 72, y: 72, width: 880, height: 880),
                                xRadius: 205, yRadius: 205)
        NSGradient(starting: NSColor(srgbRed: 0.2, green: 0.54, blue: 1, alpha: 1),
                   ending: NSColor(srgbRed: 0.02, green: 0.23, blue: 0.66, alpha: 1))!
            .draw(in: tile, angle: -75)
        NSColor.white.set()
        for (i, h) in [142, 350, 520, 300, 142].enumerated() {
            let bar = NSRect(x: 229 + i * 121, y: 512 - h / 2, width: 82, height: h)
            NSBezierPath(roundedRect: bar, xRadius: 41, yRadius: 41).fill()
        }
        let suffix = scale == 2 ? "@2x" : ""
        let file = "icon_\(size)x\(size)\(suffix).png"
        try rep.representation(using: .png, properties: [:])!.write(to: directory.appendingPathComponent(file))
    }
}
