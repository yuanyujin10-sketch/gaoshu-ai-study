import AppKit
import Darwin
import Foundation
import WebKit

func gaoshuLogURL() -> URL {
    let base = FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask).first!
        .appendingPathComponent("Logs", isDirectory: true)
        .appendingPathComponent("GaoshuAI", isDirectory: true)
    try? FileManager.default.createDirectory(at: base, withIntermediateDirectories: true)
    return base.appendingPathComponent("app.log")
}

func gaoshuLogText(_ message: String) -> String {
    let formatter = ISO8601DateFormatter()
    return "[\(formatter.string(from: Date()))] \(message)\n"
}

func appendLog(_ message: String) {
    let line = gaoshuLogText(message)
    let url = gaoshuLogURL()
    if let data = line.data(using: .utf8) {
        if FileManager.default.fileExists(atPath: url.path) {
            if let handle = try? FileHandle(forWritingTo: url) {
                handle.seekToEndOfFile()
                handle.write(data)
                try? handle.close()
            }
        } else {
            try? data.write(to: url, options: .atomic)
        }
    }
    if let data = line.data(using: .utf8) {
        FileHandle.standardError.write(data)
    }
}

final class ServerController {
    let backendDir: URL
    let pythonURL: URL
    let dataDir: URL
    let logDir: URL
    let version: String
    private(set) var process: Process?
    private(set) var port: Int = 0
    private var logHandle: FileHandle?

    init() {
        let resources = Bundle.main.resourceURL!
        backendDir = resources.appendingPathComponent("backend", isDirectory: true)
        pythonURL = resources.appendingPathComponent("runtime/python/bin/python3", isDirectory: false)
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask).first!
            .appendingPathComponent("GaoshuAI", isDirectory: true)
            .appendingPathComponent("data", isDirectory: true)
        dataDir = support
        logDir = FileManager.default.urls(for: .libraryDirectory, in: .userDomainMask).first!
            .appendingPathComponent("Logs", isDirectory: true)
            .appendingPathComponent("GaoshuAI", isDirectory: true)
        version = Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "1.1.4"
    }

    private func prepareData() throws {
        try FileManager.default.createDirectory(at: dataDir, withIntermediateDirectories: true)
        let seedDir = backendDir.appendingPathComponent("data", isDirectory: true)
        // 只补用户还没有的随包资料；用户数据库、API Key、上传资料绝不覆盖。
        for name in ["question_bank.json", "kb.json", "kb_chunks.json", "pricing.json"] {
            let source = seedDir.appendingPathComponent(name)
            let target = dataDir.appendingPathComponent(name)
            if FileManager.default.fileExists(atPath: source.path), !FileManager.default.fileExists(atPath: target.path) {
                try FileManager.default.copyItem(at: source, to: target)
            }
        }
    }

    private func findFreePort() -> Int {
        let fd = socket(AF_INET, SOCK_STREAM, 0)
        guard fd >= 0 else { return 0 }
        defer { close(fd) }
        var address = sockaddr_in()
        address.sin_len = UInt8(MemoryLayout<sockaddr_in>.size)
        address.sin_family = sa_family_t(AF_INET)
        address.sin_port = 0
        address.sin_addr.s_addr = inet_addr("127.0.0.1")
        let bound = withUnsafePointer(to: &address) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                bind(fd, $0, socklen_t(MemoryLayout<sockaddr_in>.size))
            }
        }
        guard bound == 0 else { return 0 }
        var result = sockaddr_in()
        var length = socklen_t(MemoryLayout<sockaddr_in>.size)
        let named = withUnsafeMutablePointer(to: &result) {
            $0.withMemoryRebound(to: sockaddr.self, capacity: 1) {
                getsockname(fd, $0, &length)
            }
        }
        guard named == 0 else { return 0 }
        return Int(UInt16(bigEndian: result.sin_port))
    }

    private func checkHTTP(_ path: String) -> Int {
        guard let url = URL(string: "http://127.0.0.1:\(port)\(path)") else { return 0 }
        var request = URLRequest(url: url)
        request.timeoutInterval = 3
        request.cachePolicy = .reloadIgnoringLocalAndRemoteCacheData
        let semaphore = DispatchSemaphore(value: 0)
        let lock = NSLock()
        var status = 0
        URLSession.shared.dataTask(with: request) { _, response, _ in
            lock.lock()
            status = (response as? HTTPURLResponse)?.statusCode ?? 0
            lock.unlock()
            semaphore.signal()
        }.resume()
        _ = semaphore.wait(timeout: .now() + 4.0)
        lock.lock()
        let final = status
        lock.unlock()
        return final
    }

    private func waitForHealth(seconds: Int) -> Bool {
        let deadline = Date().addingTimeInterval(TimeInterval(seconds))
        while Date() < deadline {
            if let running = process, !running.isRunning { return false }
            if checkHTTP("/api/health") == 200 { return true }
            Thread.sleep(forTimeInterval: 0.25)
        }
        return false
    }

    func start() -> Bool {
        do {
            try prepareData()
        } catch {
            appendLog("prepare data failed: \(error)")
            return false
        }
        guard FileManager.default.isExecutableFile(atPath: pythonURL.path) else {
            appendLog("bundled python missing: \(pythonURL.path)")
            return false
        }
        guard FileManager.default.fileExists(atPath: backendDir.appendingPathComponent("app/main.py").path) else {
            appendLog("bundled backend missing: \(backendDir.path)")
            return false
        }
        let chosen = findFreePort()
        guard chosen > 0 else {
            appendLog("could not reserve a local port")
            return false
        }
        port = chosen
        try? FileManager.default.createDirectory(at: logDir, withIntermediateDirectories: true)
        let serverLog = logDir.appendingPathComponent("server.log")
        if !FileManager.default.fileExists(atPath: serverLog.path) {
            FileManager.default.createFile(atPath: serverLog.path, contents: nil)
        }
        guard let handle = try? FileHandle(forWritingTo: serverLog) else {
            appendLog("could not open server log: \(serverLog.path)")
            return false
        }
        handle.seekToEndOfFile()
        logHandle = handle

        let proc = Process()
        proc.executableURL = pythonURL
        proc.arguments = [
            "-m", "uvicorn", "app.main:app",
            "--host", "127.0.0.1",
            "--port", String(port),
            "--log-level", "info",
        ]
        proc.currentDirectoryURL = backendDir
        var environment = ProcessInfo.processInfo.environment
        for key in [
            "PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV",
            "DYLD_LIBRARY_PATH", "DYLD_FALLBACK_LIBRARY_PATH",
            "SSL_CERT_FILE", "REQUESTS_CA_BUNDLE",
        ] {
            environment.removeValue(forKey: key)
        }
        let pythonBinDir = pythonURL.deletingLastPathComponent().path
        environment["PATH"] = pythonBinDir + ":/usr/bin:/bin:/usr/sbin:/sbin:" + (environment["PATH"] ?? "")
        environment["GAOSHU_LOCAL_MODE"] = "1"
        environment["GAOSHU_DATA_DIR"] = dataDir.path
        environment["GAOSHU_CLIENT_PLATFORM"] = "macos-local"
        environment["GAOSHU_KEYCHAIN"] = "1"
        environment["GAOSHU_PARENT_PID"] = String(ProcessInfo.processInfo.processIdentifier)
        environment["PYTHONNOUSERSITE"] = "1"
        environment["PYTHONUTF8"] = "1"
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        proc.environment = environment
        proc.standardOutput = handle
        proc.standardError = handle
        do {
            try proc.run()
        } catch {
            appendLog("failed to launch bundled python: \(error)")
            try? handle.close()
            logHandle = nil
            return false
        }
        process = proc
        appendLog("server started pid=\(proc.processIdentifier) port=\(port) version=\(version)")
        if waitForHealth(seconds: 60) {
            appendLog("server health ok")
            return true
        }
        appendLog("server health check failed; see \(serverLog.path)")
        stop()
        return false
    }

    func stop() {
        if let running = process {
            if running.isRunning {
                running.terminate()
                let deadline = Date().addingTimeInterval(5)
                while running.isRunning && Date() < deadline {
                    Thread.sleep(forTimeInterval: 0.1)
                }
                if running.isRunning {
                    kill(running.processIdentifier, SIGKILL)
                }
                running.waitUntilExit()
            }
            appendLog("server stopped pid=\(running.processIdentifier)")
        }
        process = nil
        try? logHandle?.close()
        logHandle = nil
    }

    func smokeTest() -> Bool {
        guard start() else { return false }
        let health = checkHTTP("/api/health")
        let build = checkHTTP("/api/platform/build")
        let root = checkHTTP("/")
        appendLog("smoke health=\(health) build=\(build) root=\(root)")
        stop()
        return health == 200 && build == 200 && root == 200
    }
}

final class AppDelegate: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate {
    private let server = ServerController()
    private var window: NSWindow?
    private var webView: WKWebView?

    func applicationWillFinishLaunching(_ notification: Notification) {
        buildMenu()
    }

    func applicationDidFinishLaunching(_ notification: Notification) {
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            guard let self = self else { return }
            let ok = self.server.start()
            DispatchQueue.main.async {
                if ok {
                    self.showWindow()
                } else {
                    self.showFailure()
                }
            }
        }
    }

    private func buildMenu() {
        let mainMenu = NSMenu()
        let appItem = NSMenuItem()
        mainMenu.addItem(appItem)
        let appMenu = NSMenu()
        appMenu.addItem(withTitle: "关于高数 AI 学习包", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "隐藏高数 AI 学习包", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        appMenu.addItem(NSMenuItem.separator())
        appMenu.addItem(withTitle: "退出高数 AI 学习包", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        appItem.submenu = appMenu

        let editItem = NSMenuItem()
        mainMenu.addItem(editItem)
        let editMenu = NSMenu(title: "编辑")
        editMenu.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        editMenu.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        editMenu.addItem(NSMenuItem.separator())
        editMenu.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        editMenu.addItem(withTitle: "复制", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        editMenu.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        editMenu.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        editItem.submenu = editMenu

        let windowItem = NSMenuItem()
        mainMenu.addItem(windowItem)
        let windowMenu = NSMenu(title: "窗口")
        windowMenu.addItem(withTitle: "最小化", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        windowMenu.addItem(withTitle: "缩放", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        windowItem.submenu = windowMenu
        NSApp.windowsMenu = windowMenu
        NSApp.mainMenu = mainMenu
    }

    private func showWindow() {
        let configuration = WKWebViewConfiguration()
        configuration.preferences.setValue(true, forKey: "developerExtrasEnabled")
        configuration.preferences.javaScriptCanOpenWindowsAutomatically = true
        let web = WKWebView(frame: .zero, configuration: configuration)
        web.navigationDelegate = self
        web.uiDelegate = self
        web.autoresizingMask = [.width, .height]

        let win = NSWindow(
            contentRect: NSRect(x: 0, y: 0, width: 1240, height: 860),
            styleMask: [.titled, .closable, .miniaturizable, .resizable],
            backing: .buffered,
            defer: false
        )
        win.title = "高数 AI 学习包"
        win.minSize = NSSize(width: 900, height: 640)
        win.contentView = web
        win.center()
        win.delegate = self
        win.isReleasedWhenClosed = false
        win.makeKeyAndOrderFront(nil)
        window = win
        webView = web
        NSApp.activate(ignoringOtherApps: true)
        if let url = URL(string: "http://127.0.0.1:\(server.port)/") {
            web.load(URLRequest(url: url))
            appendLog("navigate \(url.absoluteString)")
        }
    }

    private func showFailure() {
        let alert = NSAlert()
        alert.alertStyle = .critical
        alert.messageText = "高数 AI 学习包无法启动本地服务"
        alert.informativeText = "请把以下日志文件发给开发者：\n\(gaoshuLogURL().path)\n\n也可以打开“终端”运行应用查看输出。"
        alert.addButton(withTitle: "退出")
        alert.runModal()
        NSApp.terminate(nil)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool {
        return true
    }

    func applicationWillTerminate(_ notification: Notification) {
        server.stop()
    }

    func windowWillClose(_ notification: Notification) {
        server.stop()
        NSApp.terminate(nil)
    }

    func webView(_ webView: WKWebView, decidePolicyFor navigationAction: WKNavigationAction, decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        if let url = navigationAction.request.url {
            let host = url.host ?? ""
            let local = host == "127.0.0.1" || host == "localhost" || host == "::1"
            if navigationAction.navigationType == .linkActivated, !local {
                _ = NSWorkspace.shared.open(url)
                decisionHandler(.cancel)
                return
            }
        }
        decisionHandler(.allow)
    }

    func webView(_ webView: WKWebView, createWebViewWith configuration: WKWebViewConfiguration, for navigationAction: WKNavigationAction, windowFeatures: WKWindowFeatures) -> WKWebView? {
        if let url = navigationAction.request.url {
            _ = NSWorkspace.shared.open(url)
        }
        return nil
    }

    @available(macOS 12.0, *)
    func webView(_ webView: WKWebView, requestMediaCapturePermissionFor origin: WKSecurityOrigin, initiatedByFrame frame: WKFrameInfo, type: WKMediaCaptureType, decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        if origin.host == "127.0.0.1" || origin.host == "localhost" {
            decisionHandler(type == .microphone ? .grant : .deny)
        } else {
            decisionHandler(.deny)
        }
    }
}

let smokeTest = CommandLine.arguments.contains("--smoke-test")
if smokeTest {
    let controller = ServerController()
    let ok = controller.smokeTest()
    if ok {
        print("SMOKE_OK port=\(controller.port) version=\(controller.version)")
        exit(0)
    }
    print("SMOKE_FAIL version=\(controller.version)")
    exit(1)
}

let app = NSApplication.shared
let delegate = AppDelegate()
app.delegate = delegate
_ = app.setActivationPolicy(.regular)
app.run()
