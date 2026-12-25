import AppKit
import WebKit

final class Reader: NSObject, NSApplicationDelegate, WKUIDelegate, WKNavigationDelegate, WKDownloadDelegate {
    private var window: NSWindow!
    private var web: WKWebView!
    private let server = Process()
    private let input = Pipe()
    private let output = Pipe()
    private let token = UUID().uuidString + UUID().uuidString
    private let smokeTest = CommandLine.arguments.contains("--smoke-test")
    private var origin: URL?
    private var stopping = false
    private let status = NSTextField(labelWithString: "Opening your library…")

    func applicationDidFinishLaunching(_ notification: Notification) {
        let main = NSMenu()
        let appMenu = NSMenu()
        let applicationItem = NSMenuItem()
        main.addItem(applicationItem)
        applicationItem.submenu = appMenu
        appMenu.addItem(withTitle: "Quit Mnfz", action: #selector(NSApplication.terminate(_:)), keyEquivalent: "q")
        let edit = NSMenu(title: "Edit")
        let editItem = NSMenuItem()
        main.addItem(editItem)
        editItem.submenu = edit
        for (title, key, action) in [("Undo","z","undo:"), ("Cut","x","cut:"), ("Copy","c","copy:"),
                                     ("Paste","v","paste:"), ("Select All","a","selectAll:")] {
            edit.addItem(withTitle: title, action: Selector(action), keyEquivalent: key)
        }
        NSApp.mainMenu = main
        window = NSWindow(contentRect: NSRect(x: 0, y: 0, width: 1220, height: 800),
                          styleMask: [.titled, .closable, .miniaturizable, .resizable],
                          backing: .buffered, defer: false)
        window.title = "Mnfz"
        window.minSize = NSSize(width: 820, height: 560)
        window.center()
        let spinner = NSProgressIndicator()
        spinner.style = .spinning
        spinner.startAnimation(nil)
        let stack = NSStackView(views: [spinner, status])
        stack.orientation = .vertical
        stack.spacing = 16
        stack.translatesAutoresizingMaskIntoConstraints = false
        let content = window.contentView!
        content.addSubview(stack)
        stack.centerXAnchor.constraint(equalTo: content.centerXAnchor).isActive = true
        stack.centerYAnchor.constraint(equalTo: content.centerYAnchor).isActive = true
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps: true)
        installOrRun()
    }

    // Copy to the current user's Applications folder without administrator access.
    // If an older installed copy exists, offer to replace it cleanly on upgrade.
    private func installOrRun() {
        let fm = FileManager.default
        let source = Bundle.main.bundleURL
        let folder = fm.homeDirectoryForCurrentUser.appendingPathComponent("Applications")
        let target = folder.appendingPathComponent("Mnfz.app")
        if smokeTest || source.deletingLastPathComponent().lastPathComponent == "Applications" {
            start()
            return
        }
        var shouldReplace = false
        if fm.fileExists(atPath: target.path) {
            let srcVer = (Bundle.main.infoDictionary?["CFBundleShortVersionString"] as? String) ?? "0"
            let dstVer = (Bundle(url: target)?.infoDictionary?["CFBundleShortVersionString"] as? String) ?? "0"
            if srcVer.compare(dstVer, options: .numeric) == .orderedDescending {
                let prompt = NSAlert()
                prompt.messageText = "Update Mnfz in Applications?"
                prompt.informativeText = "Replace Mnfz \(dstVer) with \(srcVer) in your Applications folder. Your library and voices will be kept."
                prompt.addButton(withTitle: "Update")
                prompt.addButton(withTitle: "Keep Existing")
                shouldReplace = (prompt.runModal() == .alertFirstButtonReturn)
            }
            if !shouldReplace {
                start()
                return
            }
        }
        status.stringValue = shouldReplace ? "Updating Mnfz in your Applications folder…" : "Installing Mnfz in your Applications folder…"
        DispatchQueue.global().async {
            let temp = folder.appendingPathComponent(".mnfz-\(UUID().uuidString).app")
            do {
                try fm.createDirectory(at: folder, withIntermediateDirectories: true)
                try fm.copyItem(at: source, to: temp)
                if shouldReplace {
                    _ = try fm.replaceItemAt(target, withItemAt: temp)
                } else {
                    try fm.moveItem(at: temp, to: target)
                }
                let config = NSWorkspace.OpenConfiguration()
                config.createsNewApplicationInstance = true
                NSWorkspace.shared.openApplication(at: target, configuration: config) { _, error in
                    DispatchQueue.main.async {
                        if error == nil { NSApp.terminate(nil) } else { self.start() }
                    }
                }
            } catch {
                try? fm.removeItem(at: temp)
                DispatchQueue.main.async {
                    self.alert("Mnfz couldn’t install in Applications. You can still use this copy. Check your free space before trying again.")
                    self.start()
                }
            }
        }
    }

    private func start() {
        status.stringValue = "Opening your library…"
        let root = Bundle.main.resourceURL!
        server.executableURL = root.appendingPathComponent("runtime/bin/python3.12")
        server.currentDirectoryURL = root
        server.arguments = ["-I", "-B", "-u", "server.py"]
        server.environment = ProcessInfo.processInfo.environment.filter {
            ["HOME", "USER", "TMPDIR", "LANG", "LC_CTYPE", "__CF_USER_TEXT_ENCODING"].contains($0.key)
        }
        server.standardInput = input
        server.standardOutput = output
        server.terminationHandler = { _ in DispatchQueue.main.async {
            self.fail("Close any other copy of Mnfz and reopen the app. If it still won’t open, download a fresh copy.")
        }}
        do { try server.run() } catch {
            fail("Mnfz couldn’t start the reader. Download a fresh copy and try again.")
            return
        }
        input.fileHandleForWriting.write(Data((token + "\n").utf8))
        DispatchQueue.global().async {
            let data = self.output.fileHandleForReading.availableData
            let message = String(decoding: data, as: UTF8.self).trimmingCharacters(in: .whitespacesAndNewlines)
            if message.hasPrefix("READY "), let port = UInt16(message.dropFirst(6)) {
                DispatchQueue.main.async { self.openLibrary(port) }
            }
        }
        DispatchQueue.main.asyncAfter(deadline: .now() + 60) {
            if self.origin == nil { self.fail("Startup timed out. Please reopen Mnfz.") }
        }
    }

    private func openLibrary(_ port: UInt16) {
        guard !stopping else { return }
        let url = URL(string: "http://127.0.0.1:\(port)/")!
        origin = url
        let config = WKWebViewConfiguration()
        config.mediaTypesRequiringUserActionForPlayback = []
        web = WKWebView(frame: window.contentView!.bounds, configuration: config)
        web.uiDelegate = self
        web.navigationDelegate = self
        let cookie = HTTPCookie(properties: [
            .name: "mnfz_window", .value: token, .domain: "127.0.0.1", .path: "/",
            .discard: "TRUE", HTTPCookiePropertyKey("HttpOnly"): "TRUE"
        ])!
        config.websiteDataStore.httpCookieStore.setCookie(cookie) {
            self.web.load(URLRequest(url: url))
        }
    }

    func webView(_ webView: WKWebView, didFinish navigation: WKNavigation!) {
        window.contentView = webView
        if smokeTest {
            webView.callAsyncJavaScript("""
                if (!document.getElementById('libraryHome') || currentLibraryOwner() !== 'desktop')
                    throw Error('Library did not initialize')
                const pdf = await import('/pdfjs/pdf.min.mjs')
                const id = crypto.randomUUID()
                const bytes = [
                  '%PDF-1.4', '1 0 obj <</Type/Catalog/Pages 2 0 R>> endobj',
                  '2 0 obj <</Type/Pages/Count 1/Kids[3 0 R]>> endobj',
                  '3 0 obj <</Type/Page/Parent 2 0 R/MediaBox[0 0 210 297]>> endobj',
                  'trailer <</Root 1 0 R/Size 4>>', '%%EOF'
                ].join('\\n')
                try {
                    const file = new File([bytes], 'Test.pdf', {type:'application/pdf'})
                    await loadPDF(file, {docId:id})
                    if (pdfDoc?.numPages !== 1 || !serverPdfDocId || !(await getLibraryBlob(id))
                        || !(await listLibraryMeta()).some(item => item.id === id))
                        throw Error('Could not open and save a PDF')
                } finally { await deleteLibraryEntry(id) }
                const voices = await fetch('/voices').then(r => r.json())
                const studio = await fetch('/voice-clone/state').then(r => r.json())
                if (!studio.available || !voices.voices.length) throw Error('Missing voices')
                return 'Library, PDF.js ' + pdf.version + ', ' + voices.voices.length + ' voice entries'
                """, arguments: [:], in: nil, in: .page) { result in
                    switch result {
                    case .success(let data): print(data); NSApp.terminate(nil)
                    case .failure(let error): self.fail(error.localizedDescription + " \(error)")
                    }
                }
        }
    }

    func webView(_ webView: WKWebView, didFailProvisionalNavigation navigation: WKNavigation!,
                 withError error: Error) {
        if (error as NSError).code != NSURLErrorCancelled { fail(error.localizedDescription) }
    }

    func webView(_ webView: WKWebView, decidePolicyFor action: WKNavigationAction,
                 decisionHandler: @escaping (WKNavigationActionPolicy) -> Void) {
        guard let url = action.request.url else { decisionHandler(.cancel); return }
        if action.shouldPerformDownload && url.scheme == "blob" { decisionHandler(.download); return }
        guard url.scheme == origin?.scheme, url.host == origin?.host, url.port == origin?.port else {
            if url.scheme == "https" || url.scheme == "http" {
                NSWorkspace.shared.open(url)
            }
            decisionHandler(.cancel)
            return
        }
        if action.shouldPerformDownload { decisionHandler(.download) }
        else if action.targetFrame == nil { decisionHandler(.cancel); webView.load(action.request) }
        else { decisionHandler(.allow) }
    }

    func webView(_ webView: WKWebView, navigationAction: WKNavigationAction, didBecome download: WKDownload) {
        download.delegate = self
    }

    func download(_ download: WKDownload, decideDestinationUsing response: URLResponse,
                  suggestedFilename: String, completionHandler: @escaping (URL?) -> Void) {
        let panel = NSSavePanel()
        panel.nameFieldStringValue = suggestedFilename
        panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.url : nil) }
    }

    @available(macOS 12.0, *)
    func webView(_ webView: WKWebView,
                 requestMediaCapturePermissionFor origin: WKSecurityOrigin,
                 initiatedByFrame frame: WKFrameInfo,
                 type: WKMediaCaptureType,
                 decisionHandler: @escaping (WKPermissionDecision) -> Void) {
        let allowed = (origin.host == self.origin?.host && origin.port == (self.origin?.port ?? 0))
        decisionHandler(allowed ? .grant : .deny)
    }

    func webView(_ webView: WKWebView, runOpenPanelWith parameters: WKOpenPanelParameters,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping ([URL]?) -> Void) {
        let panel = NSOpenPanel()
        panel.allowsMultipleSelection = parameters.allowsMultipleSelection
        panel.beginSheetModal(for: window) { completionHandler($0 == .OK ? panel.urls : nil) }
    }

    func webView(_ webView: WKWebView, runJavaScriptAlertPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping () -> Void) {
        alert(message)
        completionHandler()
    }

    func webView(_ webView: WKWebView, runJavaScriptConfirmPanelWithMessage message: String,
                 initiatedByFrame frame: WKFrameInfo, completionHandler: @escaping (Bool) -> Void) {
        let dialog = NSAlert()
        dialog.messageText = message
        dialog.addButton(withTitle: "OK")
        dialog.addButton(withTitle: "Cancel")
        completionHandler(dialog.runModal() == .alertFirstButtonReturn)
    }

    func webView(_ webView: WKWebView, runJavaScriptTextInputPanelWithPrompt prompt: String,
                 defaultText: String?, initiatedByFrame frame: WKFrameInfo,
                 completionHandler: @escaping (String?) -> Void) {
        let dialog = NSAlert()
        let field = NSTextField(frame: NSRect(x: 0, y: 0, width: 260, height: 24))
        field.stringValue = defaultText ?? ""
        dialog.accessoryView = field
        dialog.messageText = prompt
        dialog.addButton(withTitle: "OK")
        dialog.addButton(withTitle: "Cancel")
        dialog.window.initialFirstResponder = field
        completionHandler(dialog.runModal() == .alertFirstButtonReturn ? field.stringValue : nil)
    }

    private func alert(_ message: String) {
        let dialog = NSAlert()
        dialog.messageText = message
        dialog.runModal()
    }

    private func fail(_ message: String) {
        guard !stopping else { return }
        stopping = true
        if smokeTest { print("FAILED: \(message)"); exit(1) }
        alert(message)
        NSApp.terminate(nil)
    }

    func applicationShouldTerminateAfterLastWindowClosed(_ sender: NSApplication) -> Bool { true }
    func applicationWillTerminate(_ notification: Notification) {
        stopping = true
        input.fileHandleForWriting.closeFile()
        if server.isRunning { server.terminate() }
    }
}

let app = NSApplication.shared
let reader = Reader()
app.delegate = reader
app.setActivationPolicy(.regular)
app.run()
