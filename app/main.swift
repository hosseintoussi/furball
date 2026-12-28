import AppKit
import PDFKit
import Carbon.HIToolbox
import SwiftUI
import UserNotifications

/// Its top edge belongs to both: dragging there moves the window, a click goes to what the screen shows there.
final class Window: NSWindow {
    weak var screenBelow: Screen?

    override func sendEvent(_ e: NSEvent) {
        guard e.type == .leftMouseDown, !styleMask.contains(.fullScreen), let screen = screenBelow, let all = contentView, attachedSheet == nil,
              all.bounds.height - e.locationInWindow.y < 28, e.locationInWindow.y < all.bounds.height - 4, onScreen(e, all, screen) else { return super.sendEvent(e) }
        let from = e.locationInWindow
        while let next = nextEvent(matching: [.leftMouseDragged, .leftMouseUp]) {
            if next.type == .leftMouseUp { screen.mouseDown(with: e); screen.mouseUp(with: next); return }
            if hypot(next.locationInWindow.x - from.x, next.locationInWindow.y - from.y) > 3 { return performDrag(with: e) }
        }
    }

    /// Not on the window's buttons, and with the screen in view rather than the welcome.
    private func onScreen(_ e: NSEvent, _ all: NSView, _ screen: Screen) -> Bool {
        let buttons = [NSWindow.ButtonType.closeButton, .miniaturizeButton, .zoomButton].compactMap { standardWindowButton($0) }
        let near = buttons.contains { $0.convert($0.bounds, to: nil).insetBy(dx: -4, dy: -4).contains(e.locationInWindow) }
        return !near && all.hitTest(all.superview?.convert(e.locationInWindow, from: nil) ?? e.locationInWindow)?.isDescendant(of: screen) == true
    }
}

final class App: NSObject, NSApplicationDelegate, NSWindowDelegate, UNUserNotificationCenterDelegate, NSSharingServicePickerDelegate {
    private let engine = Engine.shared, model = Model()
    private let work = DispatchQueue(label: "furball.work")
    private var window: Window!, screen = Screen(frame: .zero), cover: NSView!, item: NSStatusItem!
    // Reminders must come on time also while the window is hidden: macOS may not put the app to sleep. The Mac itself still may.
    private let awake = ProcessInfo.processInfo.beginActivity(options: .userInitiatedAllowingIdleSystemSleep, reason: "Reminders and routines")
    private var remote: Remote?, tries = 0, login: (Process, FileHandle)?, leaving = false, listening = false
    private var unheard: NSView?

    // MARK: start

    func applicationDidFinishLaunching(_ note: Notification) {
        model.begin = { [weak self] in self?.build() }
        model.retry = { [weak self] in self?.begin() }
        model.signIn = { [weak self] in self?.signIn() }
        model.sendCode = { [weak self] in self?.sendCode() }

        let room = NSScreen.main?.visibleFrame.size ?? NSSize(width: 1440, height: 875)
        let k = min(1, (room.width - 40) / 1440, (room.height - 60) / 900)
        window = Window(contentRect: NSRect(x: 0, y: 0, width: 1440 * k, height: 900 * k), styleMask: [.titled, .closable, .miniaturizable, .resizable, .fullSizeContentView], backing: .buffered, defer: false)
        window.title = "Furball"
        window.contentAspectRatio = NSSize(width: 16, height: 10)
        window.contentMinSize = NSSize(width: 1040, height: 650)
        window.isReleasedWhenClosed = false
        window.collectionBehavior = .fullScreenPrimary
        window.delegate = self
        let all = NSView(frame: NSRect(origin: .zero, size: window.frame.size))
        cover = NSHostingView(rootView: Welcome(model: model))
        for v in [screen, cover!] {
            v.frame = all.bounds
            v.autoresizingMask = [.width, .height]
            all.addSubview(v)
        }
        screen.onFiles = { [weak self] in self?.give($0) }
        window.contentView = all
        window.center()
        window.setFrameAutosaveName("Furball")
        var full = window.frame  // the picture fills the window to its very top
        full.origin.y += full.height - full.width * 10 / 16; full.size.height = full.width * 10 / 16
        window.setFrame(full, display: false)
        window.titlebarAppearsTransparent = true  // its buttons stand on the picture itself
        window.titleVisibility = .hidden
        window.screenBelow = screen
        show()
        menus()
        UNUserNotificationCenter.current().delegate = self
        NSWorkspace.shared.notificationCenter.addObserver(self, selector: #selector(woke), name: NSWorkspace.didWakeNotification, object: nil)
        begin()
    }

    private func at(_ stage: Stage) {
        DispatchQueue.main.async { [self] in
            if leaving && stage != .stopping { return }
            model.stage = stage
            uncover(stage == .screen)
            hearing()
        }
    }

    /// The welcome is taken out of the window, not only hidden: SwiftUI's view catches clicks even while it is hidden.
    private func uncover(_ yes: Bool) {
        guard yes == (cover.superview != nil), let all = window.contentView else { return }
        if yes { cover.removeFromSuperview(); window.makeFirstResponder(screen) } else { cover.frame = all.bounds; all.addSubview(cover) }
    }

    private func begin() {
        guard engine.installed else { return CommandLine.arguments.contains("--set-up") ? build() : at(.welcome) }  // or without a click
        at(.starting)
        work.async { [self] in
            do {
                try engine.start()
                let update = !engine.current  // the app is newer than the computer
                if update { at(.updating); try engine.setUp { _ in } }
                ready()
                if update { tellReady("The update is done.") }
            } catch { fail(error) }
        }
    }

    private func build() {
        UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in }
        at(.building(0))
        work.async { [self] in
            let awake = ProcessInfo.processInfo.beginActivity(options: [.userInitiated, .idleSystemSleepDisabled], reason: "Setting up")
            defer { ProcessInfo.processInfo.endActivity(awake) }
            do {
                let free = try URL(fileURLWithPath: NSHomeDirectory()).resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]).volumeAvailableCapacityForImportantUsage ?? .max
                guard free > 8_000_000_000 else { throw Engine.Failure(what: "This Mac has too little free space. Furball needs about 8 GB to set itself up.") }
                try engine.create()
                try engine.start()
                try engine.setUp(step: progress)
                ready()
                tellReady("Your assistant’s desk is set up.")
            } catch { fail(error) }
        }
    }

    /// They were told they can do something else meanwhile: a notification, and the icon in the Dock jumps, also when notifications are off.
    private func tellReady(_ text: String) {
        tell("Furball is ready", engine.signedIn ? text : text + " Next, sign in to Claude Code.")
        DispatchQueue.main.async { if !NSApp.isActive { NSApp.requestUserAttention(.informationalRequest) } }
    }

    private func progress(_ step: String) {
        let names = ["Packages": 1, "Claude Code, browser tools and desktop tools": 2, "Desktop service": 3, "Claude configuration": 4]
        if let n = names[step] { at(.building(n)) }
    }

    private func fail(_ error: Error) {
        let detail = error.localizedDescription
        NSLog("Furball: %@", detail)
        if leaving { return }
        let offline = ["resolve", "network", "timed out", "no such host", "Failed to fetch", "Could not connect"].contains { detail.localizedCaseInsensitiveContains($0) }
        at(.failed(offline ? "The internet couldn’t be reached. Nothing is lost: trying again goes on from here." :
                    "Nothing is lost: trying again goes on from here. If it keeps happening, this is what went wrong:\n\n" + String(detail.suffix(400))))
    }

    private func ready() {
        if engine.signedIn { connect() } else { at(.signIn) }
    }

    // MARK: signing in. The user does it themselves, in their own browser.

    private func signIn() {
        model.checking = true; model.note = ""
        do {
            login = try engine.open(Engine.shell(["env", "-u", "DISPLAY", "BROWSER=/bin/true", "claude", "auth", "login"])) { [weak self] line in
                guard let found = line.range(of: #"https://[^\s\u{1b}\u{07}]+"#, options: .regularExpression), let url = URL(string: String(line[found])),
                      let host = url.host, ["claude.ai", "claude.com", "anthropic.com"].contains(where: { host == $0 || host.hasSuffix("." + $0) }) else { return }
                DispatchQueue.main.async {
                    guard let self, self.model.link == nil else { return }
                    self.model.link = url
                    self.model.checking = false
                    NSWorkspace.shared.open(url)
                }
            }
            let process = login!.0
            DispatchQueue.global().async { process.waitUntilExit(); DispatchQueue.main.async { self.signedIn() } }
        } catch { model.checking = false; model.note = error.localizedDescription }
    }

    private func sendCode() {
        let code = model.code.trimmingCharacters(in: .whitespacesAndNewlines)
        guard !code.isEmpty, !model.checking else { return }
        model.checking = true; model.note = ""
        try? login?.1.write(contentsOf: Data((code + "\n").utf8))
        let process = login?.0
        DispatchQueue.main.asyncAfter(deadline: .now() + 45) { if process?.isRunning == true { process?.terminate() } }
    }

    private func signedIn() {
        guard !leaving, model.stage == .signIn else { return }
        model.code = ""
        work.async { [self] in
            let ok = engine.signedIn
            if ok { _ = try? engine.run(Engine.shell(["systemctl", "--user", "restart", "furball-agent"])) }  // it was waiting for an account
            DispatchQueue.main.async { self.model.checking = false; self.model.link = nil; self.model.note = ok ? "" : "That code didn’t work. Codes are valid for a short time only: please open the page again." }
            if ok { connect() }
        }
    }

    /// One pixel of the computer on one of the display. Where that is larger than the display or too small to use, a half or a double of it.
    @objc private func sharpest() {
        guard let own = screen.trueSize, let room = window.screen?.visibleFrame, !window.styleMask.contains(.fullScreen) else { return }
        guard let k = [1, 2, 0.5].first(where: { own.width * $0 <= room.width && own.height * $0 <= room.height && own.width * $0 >= window.contentMinSize.width }) else { return }
        let size = NSSize(width: own.width * k, height: own.height * k)
        let x = min(max(window.frame.midX - size.width / 2, room.minX), room.maxX - size.width), y = min(max(window.frame.midY - size.height / 2, room.minY), room.maxY - size.height)
        window.setFrame(NSRect(x: x.rounded(), y: y.rounded(), width: size.width, height: size.height), display: true, animate: true)
        show()
    }

    // MARK: the screen

    private func connect() {
        listen()
        do {
            let password = try engine.password()
            DispatchQueue.main.async { [self] in
                remote?.close()
                let r = Remote()
                remote = r
                screen.attach(r)
                let frame = r.onFrame
                r.onFrame = { [weak self] image in
                    frame?(image)
                    guard let self else { return }
                    self.tries = 0
                    if self.model.stage != .screen { self.at(.screen) }
                }
                r.onEnd = { [weak self] _ in self?.lost() }
                r.connect(port: Engine.port, password: password)
            }
        } catch { fail(error) }
    }

    private func lost() {
        guard !leaving else { return }
        tries += 1
        if tries > 20 { return fail(Engine.Failure(what: "The screen of Furball’s computer doesn’t answer.")) }
        if tries > 2 { at(.starting) }
        work.asyncAfter(deadline: .now() + 1) { [self] in
            do { if tries % 5 == 0 { try engine.start() }; connect() } catch { fail(error) }
        }
    }

    @objc private func woke() { if model.stage == .screen { work.async { self.connect() } } }

    // MARK: reminders and files that come to this Mac

    private func listen() {
        DispatchQueue.main.async { [self] in
            guard !listening, !leaving else { return }
            listening = true
            let again = { DispatchQueue.main.asyncAfter(deadline: .now() + 5) { self.listening = false; if !self.leaving { self.listen() } } }
            do {
                let p = try engine.open(Engine.shell(["ask", "--notices"])) { [weak self] line in
                    let part = line.components(separatedBy: "\t")
                    if part.count == 4 { self?.heard(part[0], part[1], part[2], part[3]) }
                }.0
                DispatchQueue.global().async { p.waitUntilExit(); again() }
            } catch { again() }
        }
    }

    private func heard(_ title: String, _ text: String, _ file: String, _ id: String) {
        // Only what really happened is confirmed on the other side
        func confirm(_ ok: Bool) { DispatchQueue.global().async { _ = try? self.engine.run(Engine.shell(["ask", "--arrived", id] + (ok ? [] : ["no"]))) } }
        if file == "choose:" { DispatchQueue.main.async { self.chooseFiles() } } else if file.lowercased().hasPrefix("mailto:") {
            DispatchQueue.main.async { if let url = URL(string: file), url.scheme == "mailto" { confirm(NSWorkspace.shared.open(url)) } else { confirm(false) } }  // a draft: the user sends it
        } else if !file.isEmpty {
            DispatchQueue.global().async { [self] in
                do {
                    let to = try engine.fetch(file, passing: ["Print", "Share"].contains(title))
                    if title == "Print", to.pathExtension.lowercased() == "pdf", let paper = PDFDocument(url: to) {
                        confirm(true); DispatchQueue.main.async { self.printOut(paper) }; return
                    }
                    if title == "Share" { confirm(true); DispatchQueue.main.async { self.share(to) }; return }
                    tell(title, to.lastPathComponent, to); confirm(true) } catch { tell("That file couldn’t be copied", text); confirm(false) }
            }
        } else { tell(title, text) }
    }

    /// The Mac's own print window. Nothing prints until the user presses Print there.
    private func printOut(_ paper: PDFDocument) {
        show()
        paper.printOperation(for: NSPrintInfo.shared, scalingMode: .pageScaleDownToFit, autoRotate: true)?
            .runModal(for: window, delegate: nil, didRun: nil, contextInfo: nil)
    }

    /// First in the share menu: simply keep it on this Mac.
    func sharingServicePicker(_ p: NSSharingServicePicker, sharingServicesForItems items: [Any], proposedSharingServices proposed: [NSSharingService]) -> [NSSharingService] {
        guard let file = items.first as? URL else { return proposed }
        let icon = NSImage(systemSymbolName: "arrow.down.circle", accessibilityDescription: nil) ?? NSImage()
        return [NSSharingService(title: "Save to Downloads", image: icon, alternateImage: nil) { [self] in
            do { let to = try Engine.keep(file); tell("Saved in Downloads", to.lastPathComponent, to) } catch { tell("That file couldn’t be saved", file.lastPathComponent) }
        }] + proposed
    }

    /// The Mac's own share menu: AirDrop to a phone, Mail, Messages. The user picks who gets it.
    private func share(_ file: URL) {
        show()
        guard let view = window.contentView else { return }
        let top = NSRect(x: view.bounds.midX, y: view.isFlipped ? 40 : view.bounds.maxY - 40, width: 1, height: 1)
        let picker = NSSharingServicePicker(items: [file])
        picker.delegate = self
        picker.show(relativeTo: top, of: view, preferredEdge: view.isFlipped ? .maxY : .minY)
    }

    func applicationDidBecomeActive(_ note: Notification) { hearing() }  // also when they come back from System Settings

    /// Says so when macOS shows none of our notifications, instead of staying silent. Once put away, it stays away until they were on again.
    private func hearing() {
        UNUserNotificationCenter.current().getNotificationSettings { [weak self] now in
            DispatchQueue.main.async {
                guard let self else { return }
                if now.authorizationStatus == .notDetermined {
                    if self.model.stage == .screen { UNUserNotificationCenter.current().requestAuthorization(options: [.alert, .sound]) { _, _ in } }
                    return
                }
                let off = now.authorizationStatus == .denied, kept = UserDefaults.standard
                if !off { kept.removeObject(forKey: "silent") }
                self.unheard(off && self.model.stage == .screen && !kept.bool(forKey: "silent"))
            }
        }
    }

    private func unheard(_ yes: Bool) {
        guard yes == (unheard == nil), let all = window.contentView else { return }
        guard yes else { unheard?.removeFromSuperview(); unheard = nil; return }
        let v = NSHostingView(rootView: Unheard(open: {
            if let url = URL(string: "x-apple.systempreferences:com.apple.Notifications-Settings.extension?id=" + (Bundle.main.bundleIdentifier ?? "")) { NSWorkspace.shared.open(url) }
        }, close: { [weak self] in UserDefaults.standard.set(true, forKey: "silent"); self?.unheard(false) }))
        let size = v.fittingSize
        v.frame = NSRect(x: ((all.bounds.width - size.width) / 2).rounded(), y: all.isFlipped ? 10 : all.bounds.height - size.height - 10, width: size.width, height: size.height)
        v.autoresizingMask = [.minXMargin, .maxXMargin, all.isFlipped ? .maxYMargin : .minYMargin]
        all.addSubview(v)
        unheard = v
    }

    private func tell(_ title: String, _ text: String, _ file: URL? = nil) {
        let c = UNMutableNotificationContent()
        c.title = title; c.body = text; c.sound = .default
        if let file { c.userInfo = ["file": file.path] }
        UNUserNotificationCenter.current().add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil))
    }

    func userNotificationCenter(_ c: UNUserNotificationCenter, willPresent n: UNNotification, withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) {
        // With the window in front the reminder is on its screen already; a file that was copied is not
        done(NSApp.isActive && window.isVisible && n.request.content.userInfo["file"] == nil ? [] : [.banner, .sound])
    }
    func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse, withCompletionHandler done: @escaping () -> Void) {
        if let path = r.notification.request.content.userInfo["file"] as? String { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: path)]) } else { show() }
        done()
    }

    private func give(_ files: [URL]) {
        screen.carried(.coming)
        work.async { [self] in
            do {
                let paths = try engine.give(files)
                _ = try? engine.run(Engine.shell(["env", "DISPLAY=:1", "ask", "--file"] + paths))
            } catch {
                DispatchQueue.main.async { self.screen.carried(.gone) }
                tell("That file couldn’t be copied", files.first?.lastPathComponent ?? "")
            }
        }
    }

    // MARK: always at hand

    @objc private func show() { NSApp.activate(ignoringOtherApps: true); window.makeKeyAndOrderFront(nil) }
    @objc private func askClaude() { show(); if model.stage == .screen { DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) { self.screen.askLine() } } }
    @objc private func chooseFiles() {
        show()
        let p = NSOpenPanel()
        p.allowsMultipleSelection = true; p.prompt = "Give to Furball"
        p.beginSheetModal(for: window) { if $0 == .OK { self.give(p.urls) } }
    }
    @objc private func licenses() { NSWorkspace.shared.open(Bundle.main.resourceURL!.appendingPathComponent("Licenses")) }

    /// The furball for the menu bar: one colour, which the Mac picks, with its eyes left open.
    static let face: NSImage = {
        let i = Bundle.main.image(forResource: "menubar") ?? NSImage()
        i.size = NSSize(width: 18, height: 18); i.isTemplate = true; i.accessibilityDescription = "Furball"
        return i
    }()

    private func menus() {
        func entry(_ title: String, _ action: Selector?, _ key: String = "", _ target: AnyObject? = nil, _ mask: NSEvent.ModifierFlags = .command) -> NSMenuItem {
            let i = NSMenuItem(title: title, action: action, keyEquivalent: key)
            i.target = target; i.keyEquivalentModifierMask = mask
            return i
        }
        func menu(_ title: String, _ items: [NSMenuItem]) -> NSMenuItem {
            let m = NSMenu(title: title), i = NSMenuItem()
            items.forEach(m.addItem); i.submenu = m
            return i
        }
        let bar = NSMenu()
        bar.addItem(menu("Furball", [entry("About Furball", #selector(NSApplication.orderFrontStandardAboutPanel(_:))), entry("Licenses", #selector(licenses), "", self), .separator(),
                                     entry("Hide Furball", #selector(NSApplication.hide(_:)), "h"), .separator(), entry("Quit Furball", #selector(NSApplication.terminate(_:)), "q")]))
        bar.addItem(menu("Edit", [entry("Cut", #selector(NSText.cut(_:)), "x"), entry("Copy", #selector(NSText.copy(_:)), "c"), entry("Paste", #selector(NSText.paste(_:)), "v"), entry("Select All", #selector(NSText.selectAll(_:)), "a")]))
        bar.addItem(menu("Window", [entry("Minimize", #selector(NSWindow.performMiniaturize(_:)), "m"), entry("Sharpest Size", #selector(sharpest), "", self), entry("Full Screen", #selector(NSWindow.toggleFullScreen(_:)), "f", nil, [.command, .control])]))
        NSApp.mainMenu = bar

        item = NSStatusBar.system.statusItem(withLength: NSStatusItem.squareLength)
        item.button?.image = App.face
        let m = NSMenu()
        [entry("Ask Furball…", #selector(askClaude), "", self), entry("Show Furball", #selector(show), "", self), .separator(),
         entry("Quit Furball", #selector(NSApplication.terminate(_:)))].forEach(m.addItem)
        item.menu = m

        // Control + Option + Space, from any app
        var kind = EventTypeSpec(eventClass: OSType(kEventClassKeyboard), eventKind: UInt32(kEventHotKeyPressed)), key: EventHotKeyRef?
        InstallEventHandler(GetApplicationEventTarget(), { _, _, me in
            Unmanaged<App>.fromOpaque(me!).takeUnretainedValue().askClaude(); return noErr
        }, 1, &kind, Unmanaged.passUnretained(self).toOpaque(), nil)
        RegisterEventHotKey(UInt32(kVK_Space), UInt32(controlKey | optionKey), EventHotKeyID(signature: 0x4642414c, id: 1), GetApplicationEventTarget(), 0, &key)
    }

    // MARK: the end

    // Closing the window leaves Claude at work, and reminders coming, with the sun in the menu bar
    func applicationShouldTerminateAfterLastWindowClosed(_ a: NSApplication) -> Bool { false }
    func applicationShouldHandleReopen(_ a: NSApplication, hasVisibleWindows: Bool) -> Bool { show(); return true }

    func applicationShouldTerminate(_ a: NSApplication) -> NSApplication.TerminateReply {
        if leaving { return .terminateLater }
        if case .welcome = model.stage { return .terminateNow }
        leaving = true
        model.stage = .stopping
        uncover(false)
        remote?.close()
        DispatchQueue.global(qos: .userInitiated).async { self.engine.stop(); DispatchQueue.main.async { a.reply(toApplicationShouldTerminate: true) } }
        return .terminateLater
    }
}

let app = NSApplication.shared, delegate = App()
app.delegate = delegate
app.setActivationPolicy(.regular)
app.run()
