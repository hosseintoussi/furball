import Foundation

/// Runs the virtual computer. It has its own folder and port, apart from anything else that uses Lima on this Mac.
final class Engine {
    static let shared = Engine()
    static let port: UInt16 = 47591
    private static let name = "furball"

    let home: URL   // short on purpose: the paths of sockets in it may not be longer than 104 characters
    private let limactl: String
    private let guest: URL
    private(set) var running: [Process] = []
    private let lock = NSLock()

    private init() {
        let env = ProcessInfo.processInfo.environment
        home = URL(fileURLWithPath: env["FURBALL_HOME"] ?? NSHomeDirectory() + "/.furball")
        let resources = Bundle.main.resourceURL!
        limactl = resources.appendingPathComponent("lima/bin/limactl").path
        guest = resources.appendingPathComponent("guest")
    }

    struct Failure: LocalizedError {
        let what: String
        var errorDescription: String? { what }
    }

    // MARK: running commands

    private func process(_ args: [String]) -> Process {
        let p = Process()
        p.executableURL = URL(fileURLWithPath: limactl)
        p.arguments = args
        p.environment = ["HOME": NSHomeDirectory(), "USER": NSUserName(), "LIMA_HOME": home.path,
                         "PATH": "/usr/bin:/bin:/usr/sbin:/sbin", "LANG": "en_US.UTF-8", "TMPDIR": NSTemporaryDirectory()]
        p.currentDirectoryURL = URL(fileURLWithPath: "/")
        return p
    }

    static func shell(_ command: [String]) -> [String] { ["shell", "--workdir", "/home/claude", name] + command }

    /// Runs limactl to its end and returns what it printed. `line` hears every line as it comes.
    @discardableResult
    func run(_ args: [String], input: Data? = nil, line: ((String) -> Void)? = nil) throws -> Data {
        let p = process(args), out = Pipe(), err = Pipe(), into = Pipe()
        p.standardOutput = out
        p.standardError = err
        p.standardInput = input == nil ? FileHandle.nullDevice : into
        try p.run()
        keep(p)
        defer { drop(p) }
        if let input {
            DispatchQueue.global().async { try? into.fileHandleForWriting.write(contentsOf: input); try? into.fileHandleForWriting.close() }
        }
        var tail = [String]()
        let group = DispatchGroup(), guardTail = NSLock()
        func hear(_ handle: FileHandle) {
            Engine.lines(handle) { text in
                guardTail.lock(); tail = Array((tail + [text]).suffix(12)); guardTail.unlock()
                line?(text)
            }
        }
        DispatchQueue.global().async(group: group) { hear(err.fileHandleForReading) }
        var data = Data()
        if line == nil { data = out.fileHandleForReading.readDataToEndOfFile() } else { hear(out.fileHandleForReading) }
        group.wait()
        p.waitUntilExit()
        if p.terminationStatus != 0 { throw Failure(what: tail.joined(separator: "\n")) }
        return data
    }

    /// Starts something that goes on, such as the notices or signing in.
    func open(_ args: [String], line: @escaping (String) -> Void) throws -> (Process, FileHandle) {
        let p = process(args), out = Pipe(), into = Pipe()
        p.standardOutput = out
        p.standardError = out
        p.standardInput = into
        try p.run()
        keep(p)
        DispatchQueue.global().async { Engine.lines(out.fileHandleForReading, line); p.waitUntilExit(); self.drop(p) }
        return (p, into.fileHandleForWriting)
    }

    private static func lines(_ handle: FileHandle, _ hear: (String) -> Void) {
        var rest = Data()
        while case let more = handle.availableData, !more.isEmpty {
            rest.append(more)
            while let end = rest.firstIndex(where: { $0 == 10 || $0 == 13 }) {
                if end > rest.startIndex { hear(String(decoding: rest[rest.startIndex..<end], as: UTF8.self)) }
                rest = Data(rest[(end + 1)...])
            }
            // A question waits on its line without ending it
            if !rest.isEmpty, String(decoding: rest, as: UTF8.self).hasSuffix("> ") { hear(String(decoding: rest, as: UTF8.self)); rest = Data() }
        }
        if !rest.isEmpty { hear(String(decoding: rest, as: UTF8.self)) }
    }

    private func keep(_ p: Process) { lock.lock(); running.append(p); lock.unlock() }
    private func drop(_ p: Process) { lock.lock(); running.removeAll { $0 === p }; lock.unlock() }

    // MARK: the machine

    var status: String {
        let text = (try? run(["list", "--format", "{{.Status}}", Engine.name])).map { String(decoding: $0, as: UTF8.self) } ?? ""
        return text.trimmingCharacters(in: .whitespacesAndNewlines)
    }

    private var stamp: URL { home.appendingPathComponent("installed") }
    var version: String { (try? String(contentsOf: guest.appendingPathComponent("VERSION"), encoding: .utf8)) ?? "?" }
    var installed: Bool { FileManager.default.fileExists(atPath: stamp.path) }
    var current: Bool { (try? String(contentsOf: stamp, encoding: .utf8)) == version }

    func create() throws {
        try FileManager.default.createDirectory(at: home, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
        if !status.isEmpty { return }
        // Up to half of this Mac's memory, and never all of its processors
        let gigabytes = Int(ProcessInfo.processInfo.physicalMemory >> 30), cores = ProcessInfo.processInfo.processorCount
        var text = try String(contentsOf: Bundle.main.resourceURL!.appendingPathComponent("furball.yaml"), encoding: .utf8)
        text = text.replacingOccurrences(of: "MEMORY", with: "\(max(3, min(6, gigabytes / 2)))GiB")
            .replacingOccurrences(of: "CPUS", with: "\(max(2, min(4, cores - 2)))")
            .replacingOccurrences(of: "PORT", with: "\(Engine.port)")
        let file = home.appendingPathComponent("furball.yaml")
        try text.write(to: file, atomically: true, encoding: .utf8)
        try run(["create", "--tty=false", "--name=\(Engine.name)", file.path], line: { _ in })
    }

    func start() throws {
        if status != "Running" { try run(["start", "--tty=false", Engine.name], line: { _ in }) }
        // Appointments are in the user's time, also after a journey
        _ = try? run(Engine.shell(["sudo", "timedatectl", "set-timezone", TimeZone.current.identifier]))
    }

    func setUp(step: @escaping (String) -> Void) throws {
        try run(Engine.shell(["rm", "-rf", "/home/claude/.furball-setup"]))
        try run(["copy", "--backend=scp", "-r", guest.path, "\(Engine.name):/home/claude/.furball-setup"])
        // Its first words are in the language of this Mac: "de", "de-DE"
        let first = Locale(identifier: Locale.preferredLanguages.first ?? "en").language.languageCode?.identifier ?? "en"
        let speaks = first + " " + first + "-" + (Locale.current.region?.identifier ?? "")
        let inches = ["US", "CA"].contains(Locale.current.region?.identifier ?? "")
        try run(Engine.shell(["env", "FURBALL_APP=1", "FURBALL_LOCALE=" + (inches ? "en-US" : "en-GB"), "FURBALL_SPEAKS=" + speaks, "bash", "/home/claude/.furball-setup/setup.sh"])) {
            if $0.hasPrefix("==> ") { step(String($0.dropFirst(4))) }
        }
        try version.write(to: stamp, atomically: true, encoding: .utf8)
    }

    func stop() {
        lock.lock(); let open = running; lock.unlock()
        open.forEach { $0.terminate() }
        _ = try? run(["stop", Engine.name], line: { _ in })
    }

    func password() throws -> String {
        String(decoding: try run(Engine.shell(["cat", "/home/claude/.config/tigervnc/plain"])), as: UTF8.self)
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Whether Claude has an account to work with. Only yes or no comes back.
    var signedIn: Bool {
        guard let data = try? run(Engine.shell(["sh", "-c", "claude auth status 2>/dev/null || true"])),
              let answer = try? JSONSerialization.jsonObject(with: data) as? [String: Any] else { return false }
        return answer["loggedIn"] as? Bool ?? false
    }

    // MARK: between the two computers

    func ask(_ text: String) throws { try run(Engine.shell(["ask", text])) }

    func setClipboard(_ text: String) throws {
        try run(Engine.shell(["sh", "-c", "DISPLAY=:1 timeout 5 xclip -selection clipboard >/dev/null 2>&1"]), input: Data(text.utf8))
    }

    func clipboard() throws -> String {
        String(decoding: try run(Engine.shell(["sh", "-c", "DISPLAY=:1 timeout 3 xclip -selection clipboard -o 2>/dev/null || true"])), as: UTF8.self)
    }

    static func freeName(_ name: String, in folder: URL) -> URL {
        var clean = String(name.unicodeScalars.filter { $0.value > 31 && $0 != "/" }).trimmingCharacters(in: CharacterSet(charactersIn: "."))
        if clean.isEmpty { clean = "file" }
        var to = folder.appendingPathComponent(clean), n = 2
        while (try? FileManager.default.attributesOfItem(atPath: to.path)) != nil { to = folder.appendingPathComponent("\(n) \(clean)"); n += 1 }
        return to
    }

    /// Copies a file into Downloads/Furball, never over another one. It is never opened by itself.
    /// To print or share, it only passes through: into a folder of its own that macOS clears.
    func fetch(_ path: String, passing: Bool = false) throws -> URL {
        let folder = passing ? FileManager.default.temporaryDirectory.appendingPathComponent("Furball-" + UUID().uuidString)
            : FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0].appendingPathComponent("Furball")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let data = try run(Engine.shell(["head", "-c", "200000000", "--", path]))
        guard !data.isEmpty else { throw Failure(what: "The file is empty.") }
        var to = Engine.freeName((path as NSString).lastPathComponent, in: folder)
        try data.write(to: to, options: .withoutOverwriting)
        var values = URLResourceValues()
        values.quarantineProperties = ["LSQuarantineAgentName": "Furball", "LSQuarantineType": "LSQuarantineTypeOtherDownload"]
        try to.setResourceValues(values)
        return to
    }

    /// Copies a file that was only passing through into Downloads/Furball.
    static func keep(_ file: URL) throws -> URL {
        let folder = FileManager.default.urls(for: .downloadsDirectory, in: .userDomainMask)[0].appendingPathComponent("Furball")
        try FileManager.default.createDirectory(at: folder, withIntermediateDirectories: true)
        let to = freeName(file.lastPathComponent, in: folder)
        try FileManager.default.copyItem(at: file, to: to)
        return to
    }

    /// Gives Claude files from this Mac. They go in the folder it works in, never over another one.
    func give(_ files: [URL]) throws -> [String] {
        try files.map { file in
            let script = #"n="$1"; t="$HOME/work/$n"; i=2; while [ -e "$t" ]; do t="$HOME/work/$i $n"; i=$((i+1)); done; cat > "$t" && printf %s "$t""#
            let data = try Data(contentsOf: file, options: .mappedIfSafe)
            return String(decoding: try run(Engine.shell(["sh", "-c", script, "sh", file.lastPathComponent]), input: data), as: UTF8.self)
        }
    }
}
