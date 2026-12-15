// Generate a macOS iconset entirely from vector primitives. Run with the output directory.
import AppKit

typealias Point = NSPoint

func color(_ rgb: Int, _ opacity: CGFloat = 1) -> NSColor {
    NSColor(srgbRed: CGFloat(rgb >> 16) / 255,
            green: CGFloat((rgb >> 8) & 255) / 255,
            blue: CGFloat(rgb & 255) / 255, alpha: opacity)
}

func polygon(_ points: [Point], corner: CGFloat) -> NSBezierPath {
    let path = NSBezierPath()
    let a = points[0], b = points.last!
    path.move(to: Point(x: (a.x + b.x) / 2, y: (a.y + b.y) / 2))
    for (i, p) in points.enumerated() {
        path.appendArc(from: p, to: points[(i + 1) % points.count], radius: corner)
    }
    path.close()
    return path
}

func shade(_ path: NSBezierPath, _ start: Int, _ end: Int, angle: CGFloat = 65) {
    NSGradient(starting: color(start), ending: color(end))!.draw(in: path, angle: angle)
}

func stroke(_ points: [Point], _ width: CGFloat, _ ink: NSColor) {
    let line = NSBezierPath()
    line.move(to: points[0])
    for p in points.dropFirst() { line.line(to: p) }
    line.lineWidth = width
    line.lineCapStyle = .round
    line.lineJoinStyle = .round
    ink.setStroke()
    line.stroke()
}

func draw(_ pixels: Int) -> Data {
    let bitmap = NSBitmapImageRep(bitmapDataPlanes: nil, pixelsWide: pixels, pixelsHigh: pixels,
                                  bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true,
                                  isPlanar: false, colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0)!
    NSGraphicsContext.saveGraphicsState()
    defer { NSGraphicsContext.restoreGraphicsState() }
    let graphics = NSGraphicsContext(bitmapImageRep: bitmap)!
    NSGraphicsContext.current = graphics
    let context = graphics.cgContext
    let scale = CGFloat(pixels) / 1024
    context.translateBy(x: 0, y: CGFloat(pixels))
    context.scaleBy(x: scale, y: -scale)
    func drop(_ path: NSBezierPath, _ offset: CGFloat, _ blur: CGFloat, _ opacity: CGFloat) {
        context.saveGState()
        context.setShadow(offset: CGSize(width: 0, height: -offset * scale),
                          blur: blur * scale, color: color(0x001a1c, opacity).cgColor)
        color(0x103e3d).setFill()
        path.fill()
        context.restoreGState()
    }
    let small = pixels <= 32
    let tile = NSBezierPath(roundedRect: NSRect(x: 100, y: 100, width: 824, height: 824),
                            xRadius: 187, yRadius: 187)
    drop(tile, 17, 31, 0.32)
    shade(tile, 0x25766c, 0x082d32)
    if !small {
        tile.lineWidth = 4
        color(0xaaffea, 0.28).setStroke()
        tile.stroke()
    }

    let top = Point(x: 512, y: 202), bottom = Point(x: 512, y: 822)
    let left = Point(x: 244, y: 357), right = Point(x: 780, y: 357)
    let lowLeft = Point(x: 244, y: 667), lowRight = Point(x: 780, y: 667)
    let center = Point(x: 512, y: 512)
    let cube = polygon([top, right, lowRight, bottom, lowLeft, left], corner: 41)
    drop(cube, 24, 32, 0.55)
    context.saveGState()
    cube.addClip()
    shade(cube, 0xfffef5, 0xf6eedb)
    shade(polygon([left, center, right, top], corner: 0), 0xffffff, 0xd6fdea)
    shade(polygon([center, right, lowRight, bottom], corner: 0), 0xbaf4dc, 0x5bc8ad)
    let seam = color(0x10433f)
    stroke([left, center, right], small ? 34 : 19, seam)
    stroke([center, bottom], small ? 34 : 19, seam)
    context.restoreGState()

    // A highlighted source line becomes a check on the facing page.
    if !small {
        stroke([Point(x: 299, y: 476), Point(x: 442, y: 559)], 18, color(0x82a39b))
        stroke([Point(x: 299, y: 626), Point(x: 396, y: 682)], 18, color(0x82a39b))
    }
    let band = polygon([Point(x: 226, y: 469), Point(x: 475, y: 613),
                        Point(x: 475, y: 700), Point(x: 226, y: 556)], corner: 14)
    drop(band, 7, 10, 0.24)
    shade(band, 0xffea83, 0xffbd3f)
    if !small {
        stroke([Point(x: 283, y: 545), Point(x: 422, y: 625)], 16, color(0x91621c))
    }
    stroke([Point(x: 581, y: 593), Point(x: 628, y: 622), Point(x: 719, y: 465)],
           small ? 48 : 38, color(0x0d5149))
    return bitmap.representation(using: .png, properties: [:])!
}

guard CommandLine.arguments.count == 2 else {
    fatalError("Pass a destination ending in .iconset")
}
let output = URL(fileURLWithPath: CommandLine.arguments[1], isDirectory: true)
try FileManager.default.createDirectory(at: output, withIntermediateDirectories: true)
for points in [16, 32, 128, 256, 512] {
    for density in 1...2 {
        let suffix = density == 2 ? "@2x" : ""
        let name = "icon_\(points)x\(points)\(suffix).png"
        try draw(points * density).write(to: output.appendingPathComponent(name))
    }
}
