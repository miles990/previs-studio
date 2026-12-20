import AppKit

class Host: NSObject, NSApplicationDelegate {
    var worker: Process?
    var page: URL?
    var closing = false
    let pipe = Pipe()
    let folder = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Movies/Previs Studio")
    let log = FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Logs/Previs Studio.log")
    func applicationDidFinishLaunching(_ notification: Notification) {
        let menu = NSMenu()
        let item = menu.addItem(withTitle: "Previs Studio", action: nil, keyEquivalent: "")
        let options = NSMenu()
        options.addItem(withTitle:"開啟工作室",action:#selector(show),keyEquivalent:"o").target=self
        options.addItem(withTitle:"顯示作品資料夾",action:#selector(reveal),keyEquivalent:"f").target=self
        options.addItem(NSMenuItem.separator())
        options.addItem(withTitle:"結束 Previs Studio",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q")
        item.submenu=options
        NSApp.mainMenu = menu
        let base = Bundle.main.resourceURL!.appendingPathComponent("runtime/bin")
        let process = Process()
        worker = process
        process.executableURL = base.appendingPathComponent("python3")
        process.arguments = ["-IB", "-m", "previs_studio.launcher", "--desktop", "--no-browser"]
        var environment = ProcessInfo.processInfo.environment
        environment["PATH"] = base.path + ":/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:/usr/local/bin"
        process.environment = environment
        process.standardOutput = pipe
        do {
            try FileManager.default.createDirectory(at: log.deletingLastPathComponent(), withIntermediateDirectories:true)
            try Data().write(to:log,options:.atomic)
            process.standardError = try FileHandle(forWritingTo:log)
            process.terminationHandler = { _ in
                DispatchQueue.main.async { if !self.closing { self.fail() } }
            }
            try process.run()
            DispatchQueue.global().async {
                while true {
                    let data = self.pipe.fileHandleForReading.availableData
                    if data.isEmpty { return }
                    guard let line = String(data:data, encoding:.utf8) else { continue }
                    for part in line.split(separator:"\n") {
                        if let url = URL(string:String(part)), url.scheme=="http", url.host=="127.0.0.1", url.port != nil {
                            DispatchQueue.main.async { self.page=url; self.show() }
                            return
                        }
                    }
                }
            }
        } catch { fail() }
    }
    @objc func show() {
        if let url = page { NSWorkspace.shared.open(url) }
    }
    @objc func reveal() { NSWorkspace.shared.open(folder) }
    func fail() {
        let alert=NSAlert()
        alert.messageText = "工作室無法啟動"
        alert.informativeText = "請確認影片資料夾可以寫入。開啟紀錄可查看詳細原因。"
        alert.addButton(withTitle:"結束")
        alert.addButton(withTitle:"查看紀錄")
        if alert.runModal() == .alertSecondButtonReturn { NSWorkspace.shared.open(log) }
        NSApp.terminate(nil)
    }
    func applicationShouldHandleReopen(_ sender: NSApplication, hasVisibleWindows flag: Bool) -> Bool {
        show()
        return true
    }
    func applicationWillTerminate(_ notification: Notification) {
        closing=true
        if let child=worker, child.isRunning { child.terminate() }
    }
}

let app = NSApplication.shared
let host = Host()
app.delegate=host
app.setActivationPolicy(.regular)
app.run()
