import Cocoa
import WebKit

@MainActor final class Studio: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate, WKScriptMessageHandler {
    let server = "http://127.0.0.1:39227"
    let root: URL = {
        if let configured=ProcessInfo.processInfo.environment["ASTRA_HOME"] ?? Bundle.main.object(forInfoDictionaryKey:"AstraDataRoot") as? String {
            return URL(fileURLWithPath:configured)
        }
        return FileManager.default.homeDirectoryForCurrentUser.appendingPathComponent("Library/Application Support/Astra")
    }()
    var window: NSWindow!
    var web: AttachmentView!
    var attempts = 0
    var downloads = Set<WKDownload>()
    var standalone: Process?

    func applicationDidFinishLaunching(_ notification: Notification) {
        if let url = Bundle.main.url(forResource: "AppIcon", withExtension: "icns"),
           let icon = NSImage(contentsOf: url) {
            NSApp.applicationIconImage = icon
        }
        let menu = NSMenu()
        NSApp.mainMenu = menu
        func add(_ name: String, entries: [(String,String,String)]) {
            let item = NSMenuItem()
            let sub = NSMenu(title:name)
            for (title, action, key) in entries {
                sub.addItem(withTitle:title,action:NSSelectorFromString(action),keyEquivalent:key)
            }
            item.submenu = sub
            menu.addItem(item)
        }
        add("Astra",entries:[("About Astra","orderFrontStandardAboutPanel:",""), ("Settings…","openSettings:",","), ("Hide Astra","hide:","h"), ("Quit Astra","terminate:","q")])
        add("File",entries:[("New Chat","newChat:","n"),("Show Workspace","showWorkspace:",""),("Close","performClose:","w")])
        add("Edit",entries:[("Undo","undo:","z"),("Redo","redo:","Z"),("Cut","cut:","x"),("Copy","copy:","c"),("Paste","pasteInAstra:","v"),("Select All","selectAll:","a")])
        add("Window",entries:[("Minimize","performMiniaturize:","m"),("Zoom","performZoom:","")])
        let config = WKWebViewConfiguration()
        config.websiteDataStore = .nonPersistent()
        config.userContentController.add(self,name:"shareAsset")
        config.userContentController.add(self,name:"appearance")
        config.userContentController.add(self,name:"recovery")
        config.preferences.isElementFullscreenEnabled = true
        web = AttachmentView(frame:.zero,configuration:config)
        web.root = root
        web.registerForDraggedTypes(Incoming.types)
        web.navigationDelegate = self
        web.uiDelegate = self
        let visible = NSScreen.main?.visibleFrame.size ?? NSSize(width:1340,height:880)
        let size=NSSize(width:min(1190,visible.width*0.87),height:min(820,visible.height*0.89))
        window = NSWindow(contentRect:NSRect(origin:.zero,size:size), styleMask:[.titled,.resizable,.closable,.miniaturizable],backing:.buffered,defer:false)
        window.contentMinSize = NSSize(width:440,height:480)
        window.title = "Astra"
        window.titlebarSeparatorStyle = .none
        window.contentView = web
        window.center()
        window.setFrameAutosaveName("Astra.Main")
        window.makeKeyAndOrderFront(nil)
        NSApp.activate(ignoringOtherApps:true)
        connect()
    }
    @objc func pasteInAstra(_ sender:Any?) {
        if !web.attach(.general) {
            NSApp.sendAction(#selector(NSText.paste(_:)),to:nil,from:sender)
        }
    }
    @objc func showWorkspace(_ sender: Any?) { NSWorkspace.shared.open(root) }
    @objc func openSettings(_ sender: Any?) { web.evaluateJavaScript("document.querySelector('[data-act=settings]').click()") }
    @objc func newChat(_ sender: Any?) { web.evaluateJavaScript("document.querySelector('[data-act=new]').click()") }
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication) -> Bool { true }

    func connect() {
        let url = URL(string:server+"/health")!
        var req = URLRequest(url:url)
        req.timeoutInterval = 2
        req.cachePolicy = .reloadIgnoringLocalCacheData
        URLSession.shared.dataTask(with:req) { [weak self] data,response,_ in
            let obj = data.flatMap { try? JSONSerialization.jsonObject(with:$0) as? [String:Any] }
            let ready = obj?["application"] as? String == "astra-local" && obj?["ready"] as? Bool == true
            Task { @MainActor in self?.connected(ready) }
        }.resume()
    }
    func connected(_ ready:Bool) {
        guard ready,let key=try? String(contentsOf:root.appendingPathComponent("runtime/session.key"),encoding:.utf8),
              let url=URL(string:server+"/#"+key.trimmingCharacters(in:.whitespacesAndNewlines)) else {
            attempts += 1
            if attempts==3 {
                let p=Process()
                p.executableURL=root.appendingPathComponent("runtime/env/core/bin/python")
                let backend=Bundle.main.resourceURL!.appendingPathComponent("backend")
                p.arguments=["-u",backend.appendingPathComponent("server.py").path]
                p.currentDirectoryURL=backend
                p.environment=["ASTRA_HOME":root.path, "PATH":"/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin","HOME":FileManager.default.homeDirectoryForCurrentUser.path,"LANG":"en_US.UTF-8"]
                try? p.run()
                standalone=p
            }
            if attempts>=45 {
                let alert=NSAlert()
                alert.messageText="Couldn’t start Astra"
                alert.informativeText="Run setup.sh in the Astra source directory. Check that port 39227 is available."
                alert.addButton(withTitle:"Retry")
                alert.addButton(withTitle:"Quit")
                if alert.runModal() == .alertFirstButtonReturn {attempts=0;connect()} else {NSApp.terminate(nil)}
                return
            }
            DispatchQueue.main.asyncAfter(deadline:.now()+0.6) { self.connect() }
            return
        }
        web.load(URLRequest(url:url))
    }
    func webView(_ webView:WKWebView,decidePolicyFor action:WKNavigationAction,decisionHandler:@escaping (WKNavigationActionPolicy)->Void) {
        guard let u=action.request.url,u.scheme=="http",u.host=="127.0.0.1",u.port==39227 else {decisionHandler(.cancel);return}
        decisionHandler(action.shouldPerformDownload ? .download : .allow)
    }
    func webView(_ webView:WKWebView,decidePolicyFor response:WKNavigationResponse,decisionHandler:@escaping (WKNavigationResponsePolicy)->Void) {
        decisionHandler(response.canShowMIMEType ? .allow : .download)
    }
    func webView(_ webView:WKWebView,navigationAction:WKNavigationAction,didBecome download:WKDownload) {
        downloads.insert(download);download.delegate=self
    }
    func webView(_ webView:WKWebView,navigationResponse:WKNavigationResponse,didBecome download:WKDownload) {
        downloads.insert(download);download.delegate=self
    }
    func download(_ download:WKDownload,decideDestinationUsing response:URLResponse,suggestedFilename:String,completionHandler:@escaping (URL?)->Void) {
        let panel=NSSavePanel()
        panel.nameFieldStringValue=suggestedFilename
        panel.beginSheetModal(for:window){ result in completionHandler(result == .OK ? panel.url : nil) }
    }
    func userContentController(_ controller:WKUserContentController, didReceive message: WKScriptMessage) {
        let origin = message.frameInfo.securityOrigin
        guard message.frameInfo.isMainFrame,origin.host=="127.0.0.1",origin.port==39227 else {return}
        if message.name == "appearance" {
            switch message.body as? String {
            case "dark": window.appearance = NSAppearance(named: .darkAqua)
            case "light": window.appearance = NSAppearance(named: .aqua)
            default: window.appearance = nil
            }
            return
        }
        if message.name == "recovery", let action = message.body as? String {
            let folder = root.appendingPathComponent("runtime/removed",isDirectory:true)
            let fs = FileManager.default
            guard fs.fileExists(atPath:folder.path), folder.resolvingSymlinksInPath().path == folder.path else { return }
            if action == "open" { NSWorkspace.shared.open(folder); return }
            guard action == "trash" else { return }
            let alert = NSAlert()
            alert.messageText = "Move all recovered files to Trash?"
            alert.informativeText = "This moves files from previously deleted chats to the Mac Trash. Active chats, archived chats, models and memory are preserved."
            alert.addButton(withTitle:"Cancel")
            alert.addButton(withTitle:"Move to Trash")
            alert.beginSheetModal(for:window) { [weak self] answer in
                guard answer == .alertSecondButtonReturn, let self else { return }
                do {
                    guard folder.resolvingSymlinksInPath().path == folder.path else { return }
                    try fs.trashItem(at:folder, resultingItemURL:nil)
                    self.web.evaluateJavaScript("window.recoveryUpdated?.()")
                } catch { NSAlert(error:error).runModal() }
            }
            return
        }
        guard message.name == "shareAsset", let body=message.body as? [String:String],let key=body["key"],let file=body["name"],
              key.range(of:"^[a-f0-9]{32}$",options:.regularExpression) != nil,
              file.range(of:"^(Astra|Frame-[0-9]+|Narration|Draft|Sound)[.][a-zA-Z0-9]{1,8}$",options:.regularExpression) != nil
        else { return }
        let path=root.appendingPathComponent("runtime/jobs").appendingPathComponent(key).appendingPathComponent(file)
        guard FileManager.default.fileExists(atPath:path.path),path.resolvingSymlinksInPath().path==path.path else {return}
        let rect=NSRect(x:web.bounds.midX,y:web.bounds.midY,width:1,height:1)
        NSSharingServicePicker(items:[path]).show(relativeTo:rect,of:web,preferredEdge:.minY)
    }
    func downloadDidFinish(_ download:WKDownload) { downloads.remove(download) }
    func download(_ download:WKDownload,didFailWithError error:Error,resumeData:Data?) {downloads.remove(download)}
    func webView(_ webView:WKWebView,runOpenPanelWith parameters:WKOpenPanelParameters,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping ([URL]?)->Void) {
        let panel=NSOpenPanel()
        panel.allowsMultipleSelection=parameters.allowsMultipleSelection
        panel.canChooseDirectories=false
        panel.beginSheetModal(for:window){ response in completionHandler(response == .OK ? panel.urls : nil) }
    }
}

@main
struct Main {
    @MainActor static func main() {
        let app=NSApplication.shared
        let delegate=Studio()
        app.delegate=delegate
        app.setActivationPolicy(.regular)
        withExtendedLifetime(delegate) { app.run() }
    }
}
