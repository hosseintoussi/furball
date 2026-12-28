import AppKit
// Makes the icon from icon.png, the whole furball (backgrounds/icon.py). Small sizes come closer, so the eyes stay. Usage: icon icon.png FOLDER.iconset
let art = NSBitmapImageRep(data: try! Data(contentsOf: URL(fileURLWithPath: CommandLine.arguments[1])))!.cgImage!
let to = URL(fileURLWithPath: CommandLine.arguments[2]), side = CGFloat(art.width)
for (points, factor) in [(16, 1), (16, 2), (32, 1), (32, 2), (128, 1), (128, 2), (256, 1), (256, 2), (512, 1), (512, 2)] {
    let px = points * factor, k = CGFloat(px) / 1024
    let c = CGContext(data: nil, width: px, height: px, bitsPerComponent: 8, bytesPerRow: 0, space: CGColorSpace(name: CGColorSpace.sRGB)!, bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue)!
    c.interpolationQuality = .high
    c.scaleBy(x: k, y: k)
    // what is seen of the picture: left, top and width, as parts of its side
    let (x, y, w) = px <= 64 ? (0.07, 0.065, 0.86) : (0.0, 0.0, 1.0)
    let seen = art.cropping(to: CGRect(x: x * side, y: y * side, width: w * side, height: w * side).integral)!
    let edge: CGFloat = px <= 32 ? 64 : 100, box = CGRect(x: edge, y: edge, width: 1024 - 2 * edge, height: 1024 - 2 * edge)
    let tile = CGPath(roundedRect: box, cornerWidth: box.width * 0.226, cornerHeight: box.width * 0.226, transform: nil)
    c.saveGState(); c.setShadow(offset: CGSize(width: 0, height: -10 * k), blur: 24 * k, color: CGColor(srgbRed: 0, green: 0, blue: 0, alpha: 0.3))
    c.addPath(tile); c.setFillColor(CGColor(srgbRed: 0.1, green: 0.25, blue: 0.3, alpha: 1)); c.fillPath(); c.restoreGState()
    c.addPath(tile); c.clip()
    c.draw(seen, in: box)
    let data = NSBitmapImageRep(cgImage: c.makeImage()!).representation(using: .png, properties: [:])!
    try! data.write(to: to.appendingPathComponent("icon_\(points)x\(points)\(factor == 2 ? "@2x" : "").png"))
}
