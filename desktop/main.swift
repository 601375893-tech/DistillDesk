import AppKit
import WebKit

/// Only the desktop lifecycle lives here. All workspace operations stay in the web app.
@MainActor
final class Desktop: NSObject, NSApplicationDelegate, NSWindowDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    private let smoke = CommandLine.arguments.contains("--smoke-test")
    private var demo = CommandLine.arguments.contains("--demo")
    private var root: URL!
    private var workspace: URL { root.appendingPathComponent(demo ? "demo" : "data") }
    private var server: Process?
    private var home: URL?
    private var window: NSWindow!
    private var browser: WKWebView!
    private let personalItem = NSMenuItem(title: "个人资料库", action: #selector(switchWorkspace(_:)), keyEquivalent: "1")
    private let demoItem = NSMenuItem(title: "示例工作区", action: #selector(switchWorkspace(_:)), keyEquivalent: "2")
    private var lockFD: Int32 = -1
    private var ending = false

    func applicationDidFinishLaunching(_ notification: Notification) {
        do {
            let fm = FileManager.default
            if smoke {
                root = fm.temporaryDirectory.appendingPathComponent("DistillDesk-test-" + UUID().uuidString)
            } else {
                root = try fm.url(for: .applicationSupportDirectory, in: .userDomainMask, appropriateFor: nil,
                                  create: true).appendingPathComponent("DistillDesk")
            }
            try fm.createDirectory(at: root, withIntermediateDirectories: true, attributes: [.posixPermissions: 0o700])
            lockFD = open(root.path, O_RDONLY | O_DIRECTORY | O_CLOEXEC)
            guard lockFD >= 0 else { return fail("无法访问工作区，请检查目录权限。") }
            if flock(lockFD, LOCK_EX | LOCK_NB) != 0 {
                if let id = Bundle.main.bundleIdentifier,
                   let app = NSRunningApplication.runningApplications(withBundleIdentifier: id)
                    .first(where: { $0.processIdentifier != getpid() }) {
                    app.activate(options: [.activateAllWindows])
                    NSApp.terminate(nil)
                    return
                }
                return fail("工作区已被占用，请先关闭其他 DistillDesk 窗口。")
            }
        } catch { return fail(error.localizedDescription) }

        installMenus()
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1200, height: 780),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.isReleasedWhenClosed = false
        window.delegate = self
        window.minSize = NSSize(width: 720, height: 510)
        window.center()
        window.setFrameAutosaveName(smoke ? "Smoke" : "DistillDesk")
        if !smoke {
            window.makeKeyAndOrderFront(nil)
            NSApp.activate(ignoringOtherApps: true)
        }
        launch()
    }

    func windowShouldClose(_ sender: NSWindow) -> Bool {
        NSApp.terminate(nil)
        return false
    }

    private func confirmLeaving(_ title: String, then proceed: @escaping (Bool) -> Void) {
        guard let view = browser else { proceed(true); return }
        view.evaluateJavaScript("typeof desktopExitReason === 'function' ? desktopExitReason() : ''") { result, _ in
            let reason = result as? String ?? "无法核对当前工作区是否已保存。"
            guard !reason.isEmpty else { proceed(true); return }
            let alert = NSAlert()
            alert.messageText = "确定要" + title + "吗？"
            alert.informativeText = reason
            alert.addButton(withTitle: "继续使用")
            alert.addButton(withTitle: title)
            proceed(alert.runModal() == .alertSecondButtonReturn)
        }
    }

    func applicationShouldTerminate(_ sender: NSApplication) -> NSApplication.TerminateReply {
        guard !smoke, !ending, browser != nil else { return .terminateNow }
        confirmLeaving("退出") { sender.reply(toApplicationShouldTerminate: $0) }
        return .terminateLater
    }

    func applicationWillTerminate(_ notification: Notification) { cleanUp() }

    private func cleanUp() {
        ending = true
        stop()
        if lockFD >= 0 { close(lockFD) }
        if smoke, let testRoot = root { try? FileManager.default.removeItem(at: testRoot) }
    }

    private func installMenus() {
        let bar = NSMenu()
        func menu(_ name: String) -> NSMenu {
            let item = bar.addItem(withTitle: name, action: nil, keyEquivalent: "")
            let sub = NSMenu(title: name)
            item.submenu = sub
            return sub
        }
        let app = menu("DistillDesk")
        app.addItem(withTitle: "关于 DistillDesk", action: #selector(NSApplication.orderFrontStandardAboutPanel(_:)), keyEquivalent: "")
        app.addItem(.separator())
        app.addItem(withTitle: "隐藏 DistillDesk", action: #selector(NSApplication.hide(_:)), keyEquivalent: "h")
        app.addItem(withTitle: "退出 DistillDesk", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let space = menu("工作区")
        for item in [personalItem, demoItem] { item.target = self; space.addItem(item) }
        space.addItem(.separator())
        space.addItem(withTitle: "在访达中显示资料目录", action: #selector(reveal), keyEquivalent: "d").target = self
        space.addItem(withTitle: "在默认浏览器打开", action: #selector(openBrowser), keyEquivalent: "b").target = self
        space.addItem(withTitle: "刷新", action: #selector(refresh), keyEquivalent: "r").target = self
        space.addItem(.separator())
        space.addItem(withTitle: "关闭窗口", action: #selector(NSWindow.performClose(_:)), keyEquivalent: "w")
        let edit = menu("编辑")
        edit.addItem(withTitle: "撤销", action: Selector(("undo:")), keyEquivalent: "z")
        edit.addItem(withTitle: "重做", action: Selector(("redo:")), keyEquivalent: "Z")
        edit.addItem(.separator())
        edit.addItem(withTitle: "剪切", action: #selector(NSText.cut(_:)), keyEquivalent: "x")
        edit.addItem(withTitle: "复制", action: #selector(NSText.copy(_:)), keyEquivalent: "c")
        edit.addItem(withTitle: "粘贴", action: #selector(NSText.paste(_:)), keyEquivalent: "v")
        edit.addItem(withTitle: "全选", action: #selector(NSText.selectAll(_:)), keyEquivalent: "a")
        let view = menu("窗口")
        view.addItem(withTitle: "最小化", action: #selector(NSWindow.performMiniaturize(_:)), keyEquivalent: "m")
        view.addItem(withTitle: "缩放", action: #selector(NSWindow.performZoom(_:)), keyEquivalent: "")
        NSApp.windowsMenu = view
        NSApp.mainMenu = bar
    }

    @objc private func reveal() { NSWorkspace.shared.open(workspace) }
    @objc private func refresh() {
        confirmLeaving("刷新") { [weak self] yes in if yes { self?.browser?.reload() } }
    }
    @objc private func openBrowser() {
        if let url = browser?.url ?? home, local(url) { NSWorkspace.shared.open(url) }
    }
    @objc private func switchWorkspace(_ sender: NSMenuItem) {
        let next = sender === demoItem
        guard next != demo else { return }
        let alert = NSAlert()
        alert.messageText = "切换到" + sender.title + "？"
        alert.informativeText = "当前服务将停止，未保存的修改和进行中的导入会中断。已收录的资料会留在原工作区。"
        alert.addButton(withTitle: "切换")
        alert.addButton(withTitle: "取消")
        guard alert.runModal() == .alertFirstButtonReturn else { return }
        stop()
        demo = next
        launch()
    }

    private func launch() {
        personalItem.state = demo ? .off : .on
        demoItem.state = demo ? .on : .off
        window.title = "DistillDesk · " + (demo ? demoItem.title : personalItem.title)
        let status = NSTextField(labelWithString: "正在打开本机工作区…")
        let loading = NSView()
        status.translatesAutoresizingMaskIntoConstraints = false
        loading.addSubview(status)
        NSLayoutConstraint.activate([status.centerXAnchor.constraint(equalTo: loading.centerXAnchor),
                                     status.centerYAnchor.constraint(equalTo: loading.centerYAnchor)])
        window.contentView = loading
        guard let resources = Bundle.main.resourceURL else { return fail("应用资源缺失。") }
        let task = Process()
        let output = Pipe()
        task.executableURL = resources.appendingPathComponent("python/bin/python3")
        task.arguments = ["-I", "-B", "-S", resources.appendingPathComponent("app/desktop_entry.py").path,
                          "--port", "0", demo ? "--demo-dir" : "--data", workspace.path]
        task.currentDirectoryURL = resources.appendingPathComponent("app")
        task.standardInput = Pipe()
        task.standardOutput = output
        task.terminationHandler = { [weak self] child in
            DispatchQueue.main.async {
                guard let self, self.server === child else { return }
                self.fail("本机服务已停止（代码 \(child.terminationStatus)）。请确认资料库未被其他应用占用。")
            }
        }
        server = task
        do { try task.run() } catch { return fail(error.localizedDescription) }
        // Ignore progress lines printed by the demo builder before the startup URL.
        DispatchQueue.global(qos: .userInitiated).async { [weak self] in
            var data = Data()
            var line = ""
            while data.count < 16384 && line.isEmpty {
                let part = output.fileHandleForReading.availableData
                if part.isEmpty { break }
                data.append(part)
                let complete = String(decoding: data, as: UTF8.self).components(separatedBy: "\n").dropLast()
                line = complete.first(where: { $0.hasPrefix("DistillDesk ") }) ?? ""
            }
            let fields = line.split(separator: " ")
            DispatchQueue.main.async {
                guard let self, self.server === task, task.isRunning else { return }
                guard fields.count == 3, fields[0] == "DistillDesk", let url = URL(string: String(fields[2])),
                      url.scheme == "http", url.host == "127.0.0.1", url.port != nil, url.path == "/",
                      url.user == nil, url.password == nil else { return self.fail("本机服务地址无效。") }
                self.show(url)
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 30) { [weak self] in
            guard let self, self.server === task, self.home == nil || self.smoke else { return }
            self.fail("本机工作区启动超时。请检查可用磁盘空间与应用资源。")
        }
    }

    private func show(_ url: URL) {
        home = url
        let options = WKWebViewConfiguration()
        options.websiteDataStore = .nonPersistent()
        browser = WKWebView(frame: .zero, configuration: options)
        browser.navigationDelegate = self
        browser.uiDelegate = self
        window.contentView = browser
        window.makeFirstResponder(browser)
        browser.load(URLRequest(url: url))
    }

    private func stop() {
        home = nil
        browser?.navigationDelegate = nil
        browser?.uiDelegate = nil
        browser?.stopLoading()
        browser = nil
        if let child = server {
            server = nil
            child.terminationHandler = nil
            if child.isRunning {
                child.terminate()
                child.waitUntilExit()
            }
        }
    }

    private func fail(_ message: String) {
        guard !ending else { return }
        ending = true
        if smoke {
            FileHandle.standardError.write(Data("FAIL: \(message)\n".utf8))
            cleanUp()
            exit(1)
        }
        let alert = NSAlert()
        alert.messageText = "无法打开 DistillDesk"
        alert.informativeText = message
        alert.runModal()
        NSApp.terminate(nil)
    }

    private func local(_ url: URL) -> Bool {
        guard let home else { return false }
        return url.scheme == home.scheme && url.host == home.host && url.port == home.port
            && url.user == nil && url.password == nil
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url, local(url) else {
            if action.navigationType == .linkActivated, let url = action.request.url, url.scheme == "https" {
                NSWorkspace.shared.open(url)
            }
            return decisionHandler(.cancel)
        }
        decisionHandler(action.shouldPerformDownload ? .download : .allow)
    }

    func webView(_ webView: WKWebView, decidePolicyFor response: WKNavigationResponse,
                 decisionHandler: @escaping (WKNavigationResponsePolicy) -> Void) {
        guard let url = response.response.url, local(url) else { return decisionHandler(.cancel) }
        let attachment = (response.response as? HTTPURLResponse)?
            .value(forHTTPHeaderField: "Content-Disposition")?.lowercased().hasPrefix("attachment") == true
        decisionHandler(attachment || !response.canShowMIMEType ? .download : .allow)
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func webView(_ webView: WKWebView, navigationResponse: WKNavigationResponse, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        guard let url = response.url, local(url) else { return completionHandler(nil) }
        let panel = NSSavePanel()
        panel.nameFieldStringValue = (suggestedFilename as NSString).lastPathComponent
        panel.beginSheetModal(for: window) { result in
            guard result == .OK, let file = panel.url else { return completionHandler(nil) }
            // WKDownload needs a destination that does not yet exist.
            if FileManager.default.fileExists(atPath: file.path) {
                let alert = NSAlert()
                alert.messageText = "请选择新的文件名以保留原文件。"
                alert.runModal()
                return completionHandler(nil)
            }
            completionHandler(file)
        }
    }

    func download(_ download: WKDownload, didFailWithError error: Error, resumeData: Data?) {
        if (error as NSError).code != NSURLErrorCancelled { NSAlert(error: error).runModal() }
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.canChooseDirectories = parameters.allowsDirectories
        panel.canChooseFiles = !parameters.allowsDirectories
        panel.allowsMultipleSelection = !parameters.allowsDirectories && parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { result in completionHandler(result == .OK ? panel.urls : nil) }
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.beginSheetModal(for: window) { _ in completionHandler() }
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let alert = NSAlert()
        alert.messageText = message
        alert.addButton(withTitle: "确定")
        alert.addButton(withTitle: "取消")
        alert.beginSheetModal(for: window) { result in completionHandler(result == .alertFirstButtonReturn) }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!, withError error: Error) {
        if (error as NSError).code != NSURLErrorCancelled { fail(error.localizedDescription) }
    }

    func webViewWebContentProcessDidTerminate(_ webView: WKWebView) { webView.reload() }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        guard smoke else { return }
        // On macOS Foundation shortens /private/var to /var, but Python resolves it.
        guard let canonical = realpath(workspace.path, nil) else { return fail("临时目录不存在。") }
        defer { free(canonical) }
        let script = """
        const cfg = await (await fetch('/api/config')).json();
        async function waitFor(selector) {
            for (let i = 0; i < 100; ++i) {
                const element = document.querySelector(selector);
                if (element) return element;
                await new Promise(resolve => setTimeout(resolve, 50));
            }
            throw new Error('Missing ' + selector);
        }
        if (cfg.product !== 'distilldesk') return 'product';
        if (cfg.demo !== demo) return 'demo flag';
        if (cfg.data_dir !== path) return 'directory';
        if (!document.querySelector('#import-button')) return 'import button';
        await waitFor('#content .library');
        if (document.querySelector('#demo-strip').hidden === demo) return 'demo strip';
        if (!document.querySelector('[data-nav="' + (demo ? 'tasks' : 'sources') + '"].selected')) return 'route';
        (await waitFor('[data-nav="community"]')).click();
        const fieldCase = await waitFor('#field-case');
        if (document.querySelectorAll('.kit-card').length !== 10 ||
            document.querySelectorAll('.kit-tabs button').length !== 4 ||
            document.querySelectorAll('.kit-group').length !== 1) return 'template catalog';
        fieldCase.click();
        (await waitFor('#kit-example')).click();
        await waitFor('#review');
        (await waitFor('.claim .cite-link')).click();
        if (!(await waitFor('.proof mark')).textContent.trim()) return 'empty quote';
        return 'ok';
        """
        webView.callAsyncJavaScript(script, arguments: ["demo": demo, "path": String(cString: canonical)],
                                    in: nil, in: .page) { [weak self] result in
            guard let self else { return }
            do {
                let check = try result.get() as? String ?? "empty response"
                guard check == "ok" else { return self.fail("工作区或页面内容未通过检查（" + check + "）。") }
                print("PASS: DistillDesk WKWebView · \(self.demo ? "demo" : "personal") · local API + library + field case + source highlight")
                NSApp.terminate(nil)
            } catch { self.fail(error.localizedDescription) }
        }
    }
}

MainActor.assumeIsolated {
    let app = NSApplication.shared
    let desktop = Desktop()
    app.setActivationPolicy(CommandLine.arguments.contains("--smoke-test") ? .accessory : .regular)
    app.delegate = desktop
    withExtendedLifetime(desktop) { app.run() }
}
