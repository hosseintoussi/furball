import SwiftUI

enum Stage: Equatable { case looking, welcome, building(Int), updating, starting, signIn, screen, stopping, failed(String) }

final class Model: ObservableObject {
    @Published var stage = Stage.looking
    @Published var link: URL?
    @Published var code = ""
    @Published var note = ""
    @Published var checking = false
    var begin = {}, signIn = {}, sendCode = {}, retry = {}
}

/// The lake of the computer's own screen, at this time of day. The weather is known only later, so here it is clear.
struct Sky: View {
    static var hour: Int { Calendar.current.component(.hour, from: Date()) }
    static var isDay: Bool { (7..<18).contains(hour) }
    private static let view = { () -> NSImage in
        let name = !isDay ? "night" : hour < 9 ? "dawn" : hour < 16 ? "day" : "dusk"
        return Bundle.main.url(forResource: name + "-clear", withExtension: "jpg", subdirectory: "guest/sky").flatMap { NSImage(contentsOf: $0) } ?? NSImage()
    }()

    var body: some View {
        GeometryReader { g in  // what is cut off is sky, or the sides
            Image(nsImage: Self.view).resizable().interpolation(.high).scaledToFill().frame(width: g.size.width, height: g.size.height, alignment: .bottom).clipped()
        }.ignoresSafeArea().accessibilityHidden(true)
    }
}

/// Knows where on the screen the furball stands.
struct Spot: NSViewRepresentable {
    let view: NSView
    func makeNSView(context: Context) -> NSView { view }
    func updateNSView(_: NSView, context: Context) {}
}

struct Sun: View {  // the furball: it blinks, its eyes follow the pointer, and are busy while it works
    static var pointer: () -> NSPoint = { NSEvent.mouseLocation }
    @State private var spot = NSView()
    private let glance = Timer.publish(every: 1 / 30, on: .main, in: .common).autoconnect()
    @Environment(\.accessibilityReduceMotion) private var still
    let busy: Bool
    static let fur = Bundle.main.url(forResource: "furball", withExtension: "png", subdirectory: "guest/sky").flatMap { NSImage(contentsOf: $0) } ?? NSImage()
    // where it looks while it works, one after the other: reads three lines, thinks, looks at you
    static let looks: [CGSize] = [(-2.7, 0.4), (2.7, 0.4), (-2.6, 1.5), (2.6, 1.5), (-2.3, 2.4), (2.3, 2.4), (2, -2.7), (-2, -2.7), (0, 0), (0, 0)].map { CGSize(width: $0.0, height: $0.1) }
    @State private var look = CGSize.zero
    @State private var turn = 0
    @State private var open: CGFloat = 1
    private let clock = Timer.publish(every: 0.85, on: .main, in: .common).autoconnect()
    /// The eye stays in its place in the fur; only the dark of it moves, a little under the edge, as a ball turns.
    private var eye: some View {
        let dark = Color(red: 0.10, green: 0.07, blue: 0.06)
        return ZStack {
            Ellipse().fill(Color(red: 1, green: 0.985, blue: 0.955))
            Ellipse().fill(dark).frame(width: 23, height: 28.2)
                .overlay(Circle().fill(.white.opacity(0.95)).frame(width: 6.9, height: 6.9).offset(x: 3.5, y: -5.4))
                .overlay(Circle().fill(.white.opacity(0.7)).frame(width: 3, height: 3).offset(x: -3.7, y: 5.9))
                .offset(x: look.width * 1.75, y: look.height * 1.65)
        }
        .frame(width: 28.8, height: 34.3).clipShape(Ellipse())
        .background(Ellipse().fill(Color(red: 0.42, green: 0.20, blue: 0.08).opacity(0.55)).padding(-1.2))
        .scaleEffect(x: 1, y: open)
    }
    var body: some View {
        Image(nsImage: Self.fur).resizable().interpolation(.high).frame(width: 126, height: 126)
            .overlay(HStack(spacing: 11.1) { eye; eye }.offset(y: 1.1))
            .background(Spot(view: spot))
            .padding(-7)
            .onReceive(glance) { _ in
                guard !busy, !still, let window = spot.window else { return }
                let me = window.convertPoint(toScreen: spot.convert(NSPoint(x: spot.bounds.midX, y: spot.bounds.midY), to: nil)), at = Self.pointer()
                let dx = at.x - me.x, dy = me.y - at.y, far = max(1, hypot(dx, dy)), much = min(1, far / 160)  // close by, they look less far aside
                let to = CGSize(width: 2.8 * much * dx / far, height: 3.2 * much * dy / far)
                guard abs(to.width - look.width) + abs(to.height - look.height) > 0.04 else { return }
                look = CGSize(width: look.width + (to.width - look.width) * 0.3, height: look.height + (to.height - look.height) * 0.3)
            }
            .onReceive(clock) { _ in
                guard !still else { return }
                turn += 1
                if busy {
                    let to = Self.looks[turn % Self.looks.count]
                    withAnimation(.easeInOut(duration: to.width > 0 && to.height > 0 ? 0.75 : 0.22)) { look = to }
                }
                guard turn % 5 == 4 else { return }
                withAnimation(.easeIn(duration: 0.09)) { open = 0.08 }
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.11) { withAnimation(.easeOut(duration: 0.12)) { open = 1 } }
            }
            .accessibilityHidden(true)
    }
}

struct Big: ButtonStyle {
    let ink: Color, paper: Color
    func makeBody(configuration c: Configuration) -> some View {
        c.label.font(.custom("Hanken Grotesk", size: 16).weight(.semibold)).foregroundColor(paper)
            .padding(.horizontal, 26).padding(.vertical, 12).background(Capsule().fill(ink.opacity(c.isPressed ? 0.8 : 1)))
    }
}

struct Welcome: View {
    @ObservedObject var model: Model
    private let day = Sky.isDay
    private var ink: Color { day ? Color(red: 0.10, green: 0.13, blue: 0.20) : Color(red: 0.96, green: 0.96, blue: 0.98) }
    private var paper: Color { day ? .white : Color(red: 0.075, green: 0.095, blue: 0.185) }
    static let steps = ["Fetching a small, clean computer", "Adding a browser and an office", "Installing Claude Code, from Anthropic", "Arranging the desk", "Last touches"]

    private func title(_ s: String) -> some View { Text(s).font(.custom("Bricolage Grotesque", size: 40).weight(.medium)).fixedSize(horizontal: false, vertical: true) }
    private func text(_ s: String, _ size: CGFloat = 17) -> some View {
        Text(s).font(.custom("Hanken Grotesk", size: size)).lineSpacing(5).fixedSize(horizontal: false, vertical: true)
    }

    var body: some View {
        ZStack {
            Sky()
            VStack(alignment: .leading, spacing: 20) {
                Sun(busy: busy).id(busy)
                content
            }
            .padding(.horizontal, 44).padding(.vertical, 34).frame(width: 680, alignment: .leading)
            .background(RoundedRectangle(cornerRadius: 28).fill(paper.opacity(day ? 0.88 : 0.74)).shadow(color: .black.opacity(0.12), radius: 24, y: 8))
        }
        .foregroundColor(ink)
        .environment(\.colorScheme, day ? .light : .dark)  // as the sky is, whatever the Mac is set to
    }

    private var busy: Bool { if case .failed = model.stage { return false } else { return ![.welcome, .signIn].contains(model.stage) } }

    @ViewBuilder private var content: some View {
        switch model.stage {
        case .looking, .screen: title("One moment…")
        case .starting: title("Good to see you."); text("Starting up. This takes about half a minute.")
        case .updating:
            title("A moment, I’m updating.")
            text("Everything of yours stays as it is. This usually takes less than a minute, and I’ll tell you when I’m ready.")
        case .stopping: title("See you soon."); text("Closing everything properly.")
        case .welcome:
            title("Hello. I’m Furball.")
            text("I’m an assistant powered by Claude, with a computer of my own in this window. I keep your calendar, write, look things up and work in your apps. You see what I do on screen, and can step in at any time.")
            VStack(alignment: .leading, spacing: 10) {
                Label { text("I work there without asking about each step. I can’t see your Mac’s files, only what you give me.", 15) } icon: { Image(systemName: "lock") }
                Label { text("I run on your normal Claude Code: you sign in to it with your own Claude account. What you ask me, and what I read to help you, goes to Anthropic, which neither makes nor endorses Furball.", 15) } icon: { Image(systemName: "person") }
                Label { text("The first set-up needs the internet, about 5 GB of space and some minutes. It can use up to 20 GB.", 15) } icon: { Image(systemName: "internaldrive") }
            }
            Button("Set it up", action: model.begin).buttonStyle(Big(ink: ink, paper: paper)).keyboardShortcut(.defaultAction)
        case .building(let now):
            title("Setting up my desk")
            VStack(alignment: .leading, spacing: 12) {
                ForEach(0..<Welcome.steps.count, id: \.self) { n in
                    HStack(spacing: 12) {
                        Group {
                            if n < now { Image(systemName: "checkmark.circle.fill") }
                            else if n == now { ProgressView().controlSize(.small) }
                            else { Image(systemName: "circle").opacity(0.4) }
                        }.frame(width: 20)
                        text(Welcome.steps[n]).opacity(n > now ? 0.6 : 1)
                    }
                }
            }
            text("You can do something else meanwhile. I’ll tell you when it’s ready.", 15)
        case .signIn:
            title("Sign in to Claude Code")
            if model.link == nil {
                text("This is the normal Claude Code from Anthropic, running on Furball’s computer. You sign in to it as you would in a terminal, and it uses your own Claude account and plan.")
                text("Anthropic’s page opens in your browser and gives you a code to bring back here. Furball never sees your password.", 15)
                Button("Open Anthropic’s sign-in page", action: model.signIn).buttonStyle(Big(ink: ink, paper: paper)).keyboardShortcut(.defaultAction).disabled(model.checking)
            } else {
                text("Sign in on Anthropic’s page, which opened in your browser. Then paste the code it shows you. It goes straight to Claude Code; Furball doesn’t keep it.")
                TextField("Code", text: $model.code).textFieldStyle(.plain).font(.custom("Hanken Grotesk", size: 18))
                    .padding(14).background(RoundedRectangle(cornerRadius: 14).fill(ink.opacity(0.07))).onSubmit(model.sendCode)
                HStack(spacing: 18) {
                    Button(model.checking ? "Checking…" : "Continue", action: model.sendCode).buttonStyle(Big(ink: ink, paper: paper))
                        .disabled(model.checking || model.code.trimmingCharacters(in: .whitespaces).isEmpty)
                    if let link = model.link { Link("Open the page again", destination: link).foregroundColor(ink).underline() }
                }
            }
            if !model.note.isEmpty { text(model.note, 15) }
        case .failed(let why):
            title("That didn’t work.")
            text(why)
            Button("Try again", action: model.retry).buttonStyle(Big(ink: ink, paper: paper)).keyboardShortcut(.defaultAction)
        }
    }
}

/// Over the top of the screen when macOS shows nothing from Furball. Only as large as itself, so that all around it can still be clicked.
struct Unheard: View {
    let open: () -> Void, close: () -> Void
    var body: some View {
        HStack(spacing: 14) {
            Image(systemName: "bell.slash").foregroundColor(.black.opacity(0.6))
            Text("Notifications are off. You won’t hear when Furball needs you or is done.").foregroundColor(.black.opacity(0.85))
            Button(action: open) {  // all of it can be clicked, not only its letters
                Text("Turn on…").foregroundColor(.white).padding(.horizontal, 14).padding(.vertical, 6).background(Capsule().fill(Color(red: 0.09, green: 0.13, blue: 0.2))).contentShape(Capsule())
            }
            Button(action: close) { Image(systemName: "xmark").foregroundColor(.black.opacity(0.55)).padding(6).contentShape(Rectangle()) }.accessibilityLabel("Not now").help("Not now")
        }
        .buttonStyle(.plain).font(.system(size: 13, weight: .medium)).padding(.leading, 18).padding(.trailing, 10).padding(.vertical, 8)
        .background(Capsule().fill(Color(white: 0.98))).fixedSize()
    }
}
