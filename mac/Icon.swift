import Cocoa

let side: CGFloat = 1024
let box = NSRect(x: 0, y: 0, width: side, height: side)
let target = URL(fileURLWithPath: CommandLine.arguments[1])
// Same four-point star and cubic controls as the sidebar, centred on (16, 16).
let star = NSBezierPath()
star.move(to: NSPoint(x: 16, y: 0))
star.curve(to: NSPoint(x: 32, y: 16), controlPoint1: NSPoint(x: 17, y: 11), controlPoint2: NSPoint(x: 21, y: 15))
star.curve(to: NSPoint(x: 16, y: 32), controlPoint1: NSPoint(x: 21, y: 17), controlPoint2: NSPoint(x: 17, y: 21))
star.curve(to: NSPoint(x: 0, y: 16), controlPoint1: NSPoint(x: 15, y: 21), controlPoint2: NSPoint(x: 11, y: 17))
star.curve(to: NSPoint(x: 16, y: 0), controlPoint1: NSPoint(x: 11, y: 15), controlPoint2: NSPoint(x: 15, y: 11))
star.close()

for points in [16, 32, 128, 256, 512] {
    for scale in [1, 2] {
        let pixels = points * scale
        let rep = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
            bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
            colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
        NSGraphicsContext.saveGraphicsState()
        NSGraphicsContext.current = NSGraphicsContext(bitmapImageRep: rep)
        let f = CGFloat(pixels) / side
        let context = NSGraphicsContext.current!.cgContext
        context.scaleBy(x: f, y: f)
        let rounded = NSBezierPath(roundedRect: box.insetBy(dx: 74, dy: 74), xRadius: 198, yRadius: 198)
        NSGradient(starting: NSColor(white: 0.16, alpha: 1),
                   ending: NSColor(white: 0.025, alpha: 1))!.draw(in: rounded, angle: -90)
        NSColor(white: 1, alpha: 0.18).setStroke()
        rounded.lineWidth = 4
        rounded.stroke()
        let diameter: CGFloat = pixels <= 32 ? 720 : 648
        context.translateBy(x: box.midX - diameter / 2, y: box.midY - diameter / 2)
        context.scaleBy(x: diameter / 32, y: diameter / 32)
        NSColor.white.setFill()
        star.fill()
        NSGraphicsContext.restoreGraphicsState()
        let name = "icon_\(points)x\(points)" + (scale == 2 ? "@2x" : "") + ".png"
        try rep.representation(using: .png, properties: [:])!.write(to: target.appendingPathComponent(name))
    }
}
