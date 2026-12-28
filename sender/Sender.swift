import AppKit
import UserNotifications

/// Shows what Furball has to say as Mac notifications of its own, with its own icon. For ./furball; the Mac app does this itself.
/// Furball --notify TITLE TEXT [FILE]: a click shows the file, or else the computer.
/// Furball --choose: the user picks files, and their paths are printed.
final class Sender: NSObject, NSApplicationDelegate, UNUserNotificationCenterDelegate {
    private let center = UNUserNotificationCenter.current(), args = CommandLine.arguments
    private var clicked = false

    func applicationWillFinishLaunching(_ n: Notification) { center.delegate = self }

    func applicationDidFinishLaunching(_ n: Notification) {
        if args.contains("--choose") { return choose() }
        guard let at = args.firstIndex(of: "--notify"), args.count > at + 2 else {  // opened by a click on a notification, or by hand
            DispatchQueue.main.asyncAfter(deadline: .now() + 1) { if !self.clicked { self.computer() } }
            return
        }
        let c = UNMutableNotificationContent()
        c.title = args[at + 1]; c.body = args[at + 2]; c.sound = .default
        if args.count > at + 3, !args[at + 3].isEmpty { c.userInfo = ["file": args[at + 3]] }
        center.requestAuthorization(options: [.alert, .sound]) { allowed, _ in
            guard allowed else { return self.quit(0) }
            self.center.add(UNNotificationRequest(identifier: UUID().uuidString, content: c, trigger: nil)) { _ in self.quit(1.5) }
        }
    }

    private func choose() {
        let p = NSOpenPanel()
        p.allowsMultipleSelection = true; p.canChooseDirectories = false; p.prompt = "Give to Furball"; p.message = "What should Furball have?"
        p.level = .floating
        NSApp.activate(ignoringOtherApps: true)
        if p.runModal() == .OK { for u in p.urls { print(u.path) } }
        fflush(stdout); exit(0)
    }

    private func quit(_ after: Double) { DispatchQueue.main.asyncAfter(deadline: .now() + after) { NSApp.terminate(nil) } }

    private func computer() {
        NSWorkspace.shared.open(URL(string: "vnc://127.0.0.1:5901")!)
        quit(1)
    }

    func userNotificationCenter(_ c: UNUserNotificationCenter, willPresent n: UNNotification, withCompletionHandler done: @escaping (UNNotificationPresentationOptions) -> Void) { done([.banner, .sound]) }

    func userNotificationCenter(_ c: UNUserNotificationCenter, didReceive r: UNNotificationResponse, withCompletionHandler done: @escaping () -> Void) {
        let file = r.notification.request.content.userInfo["file"] as? String
        DispatchQueue.main.async {
            self.clicked = true
            if let file { NSWorkspace.shared.activateFileViewerSelecting([URL(fileURLWithPath: file)]); self.quit(1) } else { self.computer() }
            done()
        }
    }
}

let app = NSApplication.shared, sender = Sender()
app.delegate = sender
app.setActivationPolicy(.accessory)
app.run()
