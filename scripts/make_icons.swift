// Erzeugt die PWA-Icons (PNG) passend zu apps/web/public/icon.svg. Aufruf: swift scripts/make_icons.swift <ausgabeordner>
import AppKit

func render(size: Int, to url: URL) {
    let s = CGFloat(size), k = s / 512
    let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: size, pixelsHigh: size, bitsPerSample: 8,
                               samplesPerPixel: 4, hasAlpha: true, isPlanar: false, colorSpaceName: .deviceRGB,
                               bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
    let rect = NSRect(x: 0, y: 0, width: s, height: s)
    let bg = NSBezierPath(roundedRect: rect, xRadius: 112 * k, yRadius: 112 * k)
    NSGradient(starting: NSColor(red: 0.078, green: 0.722, blue: 0.651, alpha: 1),
               ending: NSColor(red: 0.059, green: 0.463, blue: 0.431, alpha: 1))!.draw(in: bg, angle: -45)
    let pts: [(CGFloat, CGFloat)] = [(72, 272), (168, 272), (204, 176), (268, 368), (316, 240), (344, 272), (440, 272)]
    let p = NSBezierPath()
    for (i, pt) in pts.enumerated() {
        let q = NSPoint(x: pt.0 * k, y: s - pt.1 * k)
        i == 0 ? p.move(to: q) : p.line(to: q)
    }
    p.lineWidth = 30 * k; p.lineCapStyle = .round; p.lineJoinStyle = .round
    NSColor.white.setStroke(); p.stroke()
    NSGraphicsContext.restoreGraphicsState()
    try! rep.representation(using: .png, properties: [:])!.write(to: url)
}

let out = URL(fileURLWithPath: CommandLine.arguments.count > 1 ? CommandLine.arguments[1] : ".")
render(size: 192, to: out.appendingPathComponent("icon-192.png"))
render(size: 512, to: out.appendingPathComponent("icon-512.png"))
render(size: 180, to: out.appendingPathComponent("apple-touch-icon.png"))
