import Accelerate
import AppKit
import CommonCrypto

/// Speaks RFB to the virtual computer's screen, which only this Mac can reach.
final class Remote {
    private(set) var width = 0, height = 0
    private var pixels = UnsafeMutablePointer<UInt32>.allocate(capacity: 1)
    private var socket: Int32 = -1
    private let sending = DispatchQueue(label: "furball.send")
    private let lock = NSLock(), redrawing = DispatchQueue(label: "furball.draw", qos: .userInteractive)
    private var closed = false
    private var shownWidth = 0, shownHeight = 0  // how large the picture is on this Mac, in real pixels

    var onFrame: ((CGImage) -> Void)?
    var onCursor: ((CGImage?, CGPoint) -> Void)?
    var onEnd: ((String) -> Void)?

    struct Broken: LocalizedError { let errorDescription: String?; init(_ s: String) { errorDescription = s } }

    func connect(port: UInt16, password: String) {
        Thread.detachNewThread { [self] in
            do { try open(port, password); while true { try message() } } catch {
                lock.lock(); let mine = closed; lock.unlock()
                Darwin.close(socket)
                if !mine { DispatchQueue.main.async { self.onEnd?(error.localizedDescription) } }
            }
        }
    }

    func close() { lock.lock(); closed = true; lock.unlock(); if socket >= 0 { shutdown(socket, SHUT_RDWR) } }

    // MARK: bytes

    private func read(_ into: UnsafeMutableRawPointer, _ count: Int) throws {
        var got = 0
        while got < count {
            let n = Darwin.read(socket, into + got, count - got)
            if n < 0 && errno == EINTR { continue }
            if n <= 0 { throw Broken("The connection to the screen ended.") }
            got += n
        }
    }

    private func bytes(_ count: Int) throws -> [UInt8] {
        guard count >= 0, count < 1 << 26 else { throw Broken("The screen sent something unexpected.") }
        var b = [UInt8](repeating: 0, count: count)
        if count > 0 { try b.withUnsafeMutableBytes { try read($0.baseAddress!, count) } }
        return b
    }

    private func u16() throws -> Int { let b = try bytes(2); return Int(b[0]) << 8 | Int(b[1]) }
    private func u32() throws -> UInt32 { try bytes(4).reduce(0) { $0 << 8 | UInt32($1) } }

    private func send(_ b: [UInt8]) {
        sending.async { [self] in
            var sent = 0
            while sent < b.count {
                let n = b.withUnsafeBytes { Darwin.write(socket, $0.baseAddress! + sent, b.count - sent) }
                if n < 0 && errno == EINTR { continue }
                if n <= 0 { return }
                sent += n
            }
        }
    }

    private static func two(_ v: Int) -> [UInt8] { [UInt8(v >> 8 & 255), UInt8(v & 255)] }

    // MARK: getting in

    private func open(_ port: UInt16, _ password: String) throws {
        socket = Darwin.socket(AF_INET, SOCK_STREAM, 0)
        var on: Int32 = 1
        setsockopt(socket, IPPROTO_TCP, TCP_NODELAY, &on, 4)
        setsockopt(socket, SOL_SOCKET, SO_NOSIGPIPE, &on, 4)
        var a = sockaddr_in()
        a.sin_family = sa_family_t(AF_INET)
        a.sin_port = port.bigEndian
        a.sin_addr.s_addr = inet_addr("127.0.0.1")
        let ok = withUnsafePointer(to: &a) { $0.withMemoryRebound(to: sockaddr.self, capacity: 1) { Darwin.connect(socket, $0, socklen_t(MemoryLayout<sockaddr_in>.size)) } }
        guard ok == 0 else { throw Broken("The screen isn’t there yet.") }

        guard String(decoding: try bytes(12), as: UTF8.self).hasPrefix("RFB 003.") else { throw Broken("That isn’t the screen.") }
        send(Array("RFB 003.008\n".utf8))
        let kinds = try bytes(Int(try bytes(1)[0]))
        guard kinds.contains(2) else { throw Broken("The screen refused the connection.") }
        send([2])
        send(Remote.answer(try bytes(16), password))
        guard try u32() == 0 else { throw Broken("The screen refused the password.") }
        send([1])  // others may watch too
        width = try u16(); height = try u16()
        _ = try bytes(16)
        _ = try bytes(Int(try u32()))
        try resize(width, height)
        // 32 bits, little endian, as this Mac draws them
        send([0, 0, 0, 0, 32, 24, 0, 1, 0, 255, 0, 255, 0, 255, 16, 8, 0, 0, 0, 0])
        let kindsOfUpdate: [Int32] = [1, 0, -239, -223]  // moved, plain, pointer, size
        send([2, 0] + Remote.two(kindsOfUpdate.count) + kindsOfUpdate.flatMap { v in (0..<4).map { UInt8(truncatingIfNeeded: v >> (24 - 8 * $0)) } })
        want(all: true)
    }

    private static func answer(_ challenge: [UInt8], _ password: String) -> [UInt8] {
        var key = Array(password.utf8.prefix(8)) + [UInt8](repeating: 0, count: 8)
        key = key.prefix(8).map { b in (0..<8).reduce(UInt8(0)) { $0 | (b >> $1 & 1) << (7 - $1) } }
        var out = [UInt8](repeating: 0, count: 16), moved = 0
        CCCrypt(CCOperation(kCCEncrypt), CCAlgorithm(kCCAlgorithmDES), CCOptions(kCCOptionECBMode), key, 8, nil, challenge, 16, &out, 16, &moved)
        return out
    }

    private func resize(_ w: Int, _ h: Int) throws {
        guard w > 0, h > 0, w <= 8192, h <= 8192 else { throw Broken("The screen has an unexpected size.") }
        lock.lock()
        pixels.deallocate()
        pixels = .allocate(capacity: w * h)
        pixels.initialize(repeating: 0xff000000, count: w * h)
        width = w; height = h
        lock.unlock()
    }

    private func want(all: Bool) { send([3, all ? 0 : 1, 0, 0, 0, 0] + Remote.two(width) + Remote.two(height)) }

    // MARK: what the screen tells

    private func message() throws {
        switch try bytes(1)[0] {
        case 0:
            _ = try bytes(1)
            var fresh = false, all = false
            for _ in 0..<(try u16()) {
                let x = try u16(), y = try u16(), w = try u16(), h = try u16(), kind = Int32(bitPattern: try u32())
                switch kind {
                case 0:
                    try inside(x, y, w, h)
                    for row in y..<(y + h) where w > 0 { try read(pixels + row * width + x, w * 4) }
                    fresh = true
                case 1:
                    let fx = try u16(), fy = try u16()
                    try inside(x, y, w, h); try inside(fx, fy, w, h)
                    for n in 0..<h {
                        let row = fy < y ? h - 1 - n : n
                        memmove(pixels + (y + row) * width + x, pixels + (fy + row) * width + fx, w * 4)
                    }
                    fresh = true
                case -239: cursor(try bytes(w * h * 4), try bytes((w + 7) / 8 * h), w, h, CGPoint(x: x, y: y))
                case -223: try resize(w, h); all = true
                default: throw Broken("The screen sent something unexpected.")
                }
            }
            if fresh { draw() }
            want(all: all)
        case 1: _ = try bytes(3); _ = try bytes(try u16() * 6)
        case 2: break
        case 3: _ = try bytes(3); _ = try bytes(Int(try u32()))
        default: throw Broken("The screen sent something unexpected.")
        }
    }

    private func inside(_ x: Int, _ y: Int, _ w: Int, _ h: Int) throws {
        guard x + w <= width, y + h <= height else { throw Broken("The screen sent something unexpected.") }
    }

    private static func image(_ data: Data, _ w: Int, _ h: Int, _ alpha: CGImageAlphaInfo) -> CGImage? {
        CGDataProvider(data: data as CFData).flatMap {
            CGImage(width: w, height: h, bitsPerComponent: 8, bitsPerPixel: 32, bytesPerRow: w * 4, space: CGColorSpace(name: CGColorSpace.sRGB)!,
                    bitmapInfo: CGBitmapInfo(rawValue: alpha.rawValue | CGBitmapInfo.byteOrder32Little.rawValue),
                    provider: $0, decode: nil, shouldInterpolate: true, intent: .defaultIntent)
        }
    }

    /// The picture is brought to the very size it is shown at, with a filter that keeps writing crisp. Leaving that to the window makes it soft.
    private func draw() {
        lock.lock(); defer { lock.unlock() }  // also keeps the pictures in order
        guard width > 0, !closed else { return }
        var w = width, h = height, data = Data()
        if shownWidth > 0, shownHeight > 0, shownWidth != width || shownHeight != height {
            var small = Data(count: shownWidth * shownHeight * 4)
            let done = small.withUnsafeMutableBytes { to -> Bool in
                var a = vImage_Buffer(data: pixels, height: vImagePixelCount(height), width: vImagePixelCount(width), rowBytes: width * 4)
                var b = vImage_Buffer(data: to.baseAddress!, height: vImagePixelCount(shownHeight), width: vImagePixelCount(shownWidth), rowBytes: shownWidth * 4)
                return vImageScale_ARGB8888(&a, &b, nil, vImage_Flags(kvImageHighQualityResampling)) == kvImageNoError
            }
            if done { data = small; w = shownWidth; h = shownHeight }
        }
        if data.isEmpty { data = Data(bytes: pixels, count: width * height * 4) }
        guard let image = Remote.image(data, w, h, .noneSkipFirst) else { return }
        DispatchQueue.main.async { self.onFrame?(image) }
    }

    /// The window has another size, or is on another display.
    func show(_ w: Int, _ h: Int) {
        guard w > 0, h > 0, w <= 8192, h <= 8192 else { return }
        lock.lock(); let same = w == shownWidth && h == shownHeight; shownWidth = w; shownHeight = h; lock.unlock()
        if !same { redrawing.async { self.draw() } }
    }

    private func cursor(_ color: [UInt8], _ mask: [UInt8], _ w: Int, _ h: Int, _ spot: CGPoint) {
        var data = color
        for y in 0..<h { for x in 0..<w {
            let shown = mask[y * ((w + 7) / 8) + x / 8] >> (7 - x % 8) & 1 == 1, i = (y * w + x) * 4
            if shown { data[i + 3] = 255 } else { for k in 0..<4 { data[i + k] = 0 } }
        } }
        let image = w * h > 0 ? Remote.image(Data(data), w, h, .premultipliedFirst) : nil
        DispatchQueue.main.async { self.onCursor?(image, spot) }
    }

    // MARK: what the user does

    func pointer(_ x: Int, _ y: Int, _ buttons: UInt8) {
        send([5, buttons] + Remote.two(max(0, min(width - 1, x))) + Remote.two(max(0, min(height - 1, y))))
    }

    func key(_ sym: UInt32, down: Bool) { send([4, down ? 1 : 0, 0, 0] + (0..<4).map { UInt8(truncatingIfNeeded: sym >> (24 - 8 * $0)) }) }

    func press(_ sym: UInt32, with modifiers: [UInt32] = []) {
        modifiers.forEach { key($0, down: true) }
        key(sym, down: true); key(sym, down: false)
        modifiers.reversed().forEach { key($0, down: false) }
    }

    func type(_ text: String) {
        for c in text.unicodeScalars {
            press(c == "\n" ? 0xff0d : c == "\t" ? 0xff09 : c.value < 0x100 ? c.value : 0x01000000 + c.value)
        }
    }
}
