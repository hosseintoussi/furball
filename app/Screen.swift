import AppKit

/// The computer's screen, filling the window. Typing, scrolling and copying work as in any other Mac app.
final class Screen: NSView, NSTextInputClient {
    var remote: Remote?
    var onFiles: (([URL]) -> Void)?
    private var pointer = NSCursor.arrow, wheel = CGPoint.zero, buttons: UInt8 = 0, hovering = false
    private let shift: UInt32 = 0xffe1, control: UInt32 = 0xffe3, option: UInt32 = 0xffe9
    private let clipboard = DispatchQueue(label: "furball.clipboard")
    private var copied = NSPasteboard.general.changeCount - 1

    override init(frame: NSRect) {
        super.init(frame: frame)
        wantsLayer = true
        layer?.contentsGravity = .resizeAspect
        layer?.minificationFilter = .linear
        layer?.magnificationFilter = .linear
        layer?.backgroundColor = NSColor(red: 0.08, green: 0.10, blue: 0.19, alpha: 1).cgColor
        registerForDraggedTypes([.fileURL])
        setAccessibilityElement(true)
        setAccessibilityRole(.group)
        setAccessibilityLabel("Furball’s screen")
    }
    required init?(coder: NSCoder) { fatalError() }

    override var acceptsFirstResponder: Bool { true }
    override func acceptsFirstMouse(for event: NSEvent?) -> Bool { true }

    func attach(_ r: Remote) {
        remote = r
        r.onFrame = { [weak self] image in
            CATransaction.begin(); CATransaction.setDisableActions(true)
            self?.layer?.contents = image
            CATransaction.commit()
            self?.fit()
        }
        r.onCursor = { [weak self] image, spot in
            guard let self else { return }
            let k = self.scale
            self.pointer = image.map { NSCursor(image: NSImage(cgImage: $0, size: NSSize(width: CGFloat($0.width) * k, height: CGFloat($0.height) * k)),
                                               hotSpot: CGPoint(x: spot.x * k, y: spot.y * k)) } ?? .arrow
            if self.hovering { self.pointer.set() }
        }
    }

    // MARK: pointer

    private var scale: CGFloat {
        guard let r = remote, r.width > 0 else { return 0.5 }
        return min(bounds.width / CGFloat(r.width), bounds.height / CGFloat(r.height))
    }

    /// Tell the picture how many real pixels it has here.
    private func fit() {
        guard let r = remote, r.width > 0, bounds.width > 0 else { return }
        let k = scale * (window?.backingScaleFactor ?? 1)
        r.show(Int((CGFloat(r.width) * k).rounded()), Int((CGFloat(r.height) * k).rounded()))
    }
    override func setFrameSize(_ size: NSSize) { super.setFrameSize(size); fit() }
    override func viewDidChangeBackingProperties() { super.viewDidChangeBackingProperties(); fit() }

    /// The size, in points, at which each pixel of the computer is one of this display.
    var trueSize: NSSize? {
        guard let r = remote, r.width > 0, let k = window?.backingScaleFactor else { return nil }
        return NSSize(width: CGFloat(r.width) / k, height: CGFloat(r.height) / k)
    }

    private func place(_ e: NSEvent) -> (Int, Int) {
        guard let r = remote, scale > 0 else { return (0, 0) }
        let p = convert(e.locationInWindow, from: nil)
        return (Int((p.x - (bounds.width - CGFloat(r.width) * scale) / 2) / scale),
                Int((bounds.height - p.y - (bounds.height - CGFloat(r.height) * scale) / 2) / scale))
    }

    private func move(_ e: NSEvent) { let p = place(e); remote?.pointer(p.0, p.1, buttons) }

    override func updateTrackingAreas() {
        super.updateTrackingAreas()
        trackingAreas.forEach(removeTrackingArea)
        addTrackingArea(NSTrackingArea(rect: .zero, options: [.mouseMoved, .mouseEnteredAndExited, .activeInKeyWindow, .inVisibleRect, .cursorUpdate], owner: self))
    }
    override func mouseEntered(with e: NSEvent) { hovering = true; pointer.set() }
    override func mouseExited(with e: NSEvent) { hovering = false; NSCursor.arrow.set() }
    override func cursorUpdate(with e: NSEvent) { pointer.set() }
    override func mouseMoved(with e: NSEvent) {
        buttons = 0  // the Mac only says "moved" when none is down: one whose release got lost doesn't stay down
        move(e)
    }
    override func mouseDragged(with e: NSEvent) { move(e) }
    override func rightMouseDragged(with e: NSEvent) { move(e) }

    private func click(_ e: NSEvent, _ bit: UInt8, down: Bool) {
        if down {
            window?.makeFirstResponder(self)
            if e.modifierFlags.contains(.shift) { remote?.key(shift, down: true) }
            if e.modifierFlags.contains(.command) { remote?.key(control, down: true) }
            buttons |= bit
        } else { buttons &= ~bit }
        move(e)
        if !down { remote?.key(shift, down: false); remote?.key(control, down: false) }
    }
    override func mouseDown(with e: NSEvent) { click(e, e.modifierFlags.contains(.control) ? 4 : 1, down: true) }
    override func mouseUp(with e: NSEvent) { click(e, buttons & 4 != 0 ? 4 : 1, down: false) }
    override func rightMouseDown(with e: NSEvent) { click(e, 4, down: true) }
    override func rightMouseUp(with e: NSEvent) { click(e, 4, down: false) }

    override func scrollWheel(with e: NSEvent) {
        let step: CGFloat = e.hasPreciseScrollingDeltas ? 24 : 1, at = place(e)
        wheel.x += e.scrollingDeltaX; wheel.y += e.scrollingDeltaY
        func turn(_ amount: inout CGFloat, _ up: UInt8, _ down: UInt8) {
            while abs(amount) >= step {
                remote?.pointer(at.0, at.1, buttons | (amount > 0 ? up : down)); remote?.pointer(at.0, at.1, buttons)
                amount -= amount > 0 ? step : -step
            }
        }
        turn(&wheel.y, 8, 16); turn(&wheel.x, 32, 64)
        if e.phase == .began { wheel = .zero }
    }

    // MARK: keyboard

    private static let named: [UInt16: UInt32] = [
        36: 0xff0d, 76: 0xff8d, 48: 0xff09, 51: 0xff08, 117: 0xffff, 53: 0xff1b, 123: 0xff51, 126: 0xff52, 124: 0xff53, 125: 0xff54,
        115: 0xff50, 119: 0xff57, 116: 0xff55, 121: 0xff56, 122: 0xffbe, 120: 0xffbf, 99: 0xffc0, 118: 0xffc1, 96: 0xffc2, 97: 0xffc3,
        98: 0xffc4, 100: 0xffc5, 101: 0xffc6, 109: 0xffc7, 103: 0xffc8, 111: 0xffc9]

    /// The deck opens its line on these keys; here only the menu and the shortcut of the app use them.
    func askLine() { remote?.press(0x20, with: [option]) }

    override func keyDown(with e: NSEvent) {
        let flags = e.modifierFlags
        if flags.contains(.control) && flags.contains(.option) {  // windows: move, resize, split
            guard let sym = Screen.named[e.keyCode] ?? e.characters(byApplyingModifiers: [])?.unicodeScalars.first?.value else { return }
            remote?.press(sym, with: flags.contains(.shift) ? [control, option, shift] : [control, option])
            return
        }
        if !hasMarkedText(), var sym = Screen.named[e.keyCode] {
            var held = [UInt32]()
            if flags.contains(.shift) { held.append(shift) }
            if flags.contains(.control) || flags.contains(.option) { held.append(control) }  // a word at a time
            if flags.contains(.command) {  // to the end of the line, or of everything
                switch e.keyCode {
                case 123: sym = 0xff50
                case 124: sym = 0xff57
                case 126: sym = 0xff50; held.append(control)
                case 125: sym = 0xff57; held.append(control)
                case 51: remote?.press(0xff50, with: [shift])
                default: held.append(control)
                }
            }
            remote?.press(sym, with: held)
        } else if flags.contains(.control), let c = e.charactersIgnoringModifiers?.lowercased().unicodeScalars.first {
            remote?.press(c.value, with: flags.contains(.shift) ? [control, shift] : [control])
        } else {
            interpretKeyEvents([e])  // accents and other ways of writing
        }
    }

    /// ⌘C, ⌘V and the like do what they do everywhere else on a Mac.
    override func performKeyEquivalent(with e: NSEvent) -> Bool {
        let flags = e.modifierFlags.intersection(.deviceIndependentFlagsMask)
        guard window?.firstResponder === self, remote != nil, flags.contains(.command), !flags.contains(.control),
              let c = e.charactersIgnoringModifiers?.lowercased(), c.count == 1, "abcdefgiklnoprstuvwxyz0123456789+-=[]".contains(c) else { return false }
        if flags.contains(.option) { return false }
        switch c {
        case "v": paste()
        case "c", "x": remote?.press(c.unicodeScalars.first!.value, with: [control]); takeCopy()
        default: remote?.press(c.unicodeScalars.first!.value, with: flags.contains(.shift) ? [control, shift] : [control])
        }
        return true
    }

    private func paste() {
        let board = NSPasteboard.general, r = remote, control = control
        if let files = board.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL], !files.isEmpty { onFiles?(files); return }
        let text = board.changeCount == copied ? nil : board.string(forType: .string)
        copied = board.changeCount
        clipboard.async {
            if let text { try? Engine.shared.setClipboard(text) }
            r?.press(0x76, with: [control])
        }
    }

    private func takeCopy() {
        clipboard.asyncAfter(deadline: .now() + 0.25) { [weak self] in
            guard let text = try? Engine.shared.clipboard(), !text.isEmpty else { return }
            DispatchQueue.main.async {
                NSPasteboard.general.clearContents()
                NSPasteboard.general.setString(text, forType: .string)
                self?.copied = NSPasteboard.general.changeCount
            }
        }
    }

    // MARK: writing with accents

    private var marked = ""
    func insertText(_ string: Any, replacementRange: NSRange) {
        marked = ""
        remote?.type((string as? NSAttributedString)?.string ?? string as? String ?? "")
    }
    override func doCommand(by selector: Selector) {}
    func setMarkedText(_ string: Any, selectedRange: NSRange, replacementRange: NSRange) { marked = (string as? NSAttributedString)?.string ?? string as? String ?? "" }
    func unmarkText() { marked = "" }
    func selectedRange() -> NSRange { NSRange(location: 0, length: 0) }
    func markedRange() -> NSRange { marked.isEmpty ? NSRange(location: NSNotFound, length: 0) : NSRange(location: 0, length: marked.utf16.count) }
    func hasMarkedText() -> Bool { !marked.isEmpty }
    func attributedSubstring(forProposedRange range: NSRange, actualRange: NSRangePointer?) -> NSAttributedString? { nil }
    func validAttributesForMarkedText() -> [NSAttributedString.Key] { [] }
    func firstRect(forCharacterRange range: NSRange, actualRange: NSRangePointer?) -> NSRect {
        window.map { $0.convertToScreen(convert(NSRect(x: bounds.midX, y: 80, width: 1, height: 20), to: nil)) } ?? .zero
    }
    func characterIndex(for point: NSPoint) -> Int { 0 }

    // MARK: files dropped on the window

    private func files(_ s: NSDraggingInfo) -> [URL] {
        ((s.draggingPasteboard.readObjects(forClasses: [NSURL.self], options: [.urlReadingFileURLsOnly: true]) as? [URL]) ?? []).filter { !$0.hasDirectoryPath }
    }
    /// The line to type in shows that a file can be put there while one is held over the window.
    enum Carried: UInt32 { case over = 0xffc7, coming, gone }
    func carried(_ how: Carried) { remote?.press(how.rawValue, with: [option, shift]) }
    override func draggingEntered(_ s: NSDraggingInfo) -> NSDragOperation {
        guard remote != nil, !files(s).isEmpty else { return [] }
        carried(.over)
        return .copy
    }
    override func draggingExited(_ s: NSDraggingInfo?) { carried(.gone) }
    override func performDragOperation(_ s: NSDraggingInfo) -> Bool { let f = files(s); if !f.isEmpty { onFiles?(f) }; return !f.isEmpty }
}
