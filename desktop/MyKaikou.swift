import Cocoa
import WebKit

@main
class MyKaikou: NSObject, NSApplicationDelegate, WKNavigationDelegate, WKUIDelegate, WKDownloadDelegate {
    static var retainedDelegate: MyKaikou?
    static func main() { let app=NSApplication.shared;let delegate=MyKaikou();retainedDelegate=delegate;app.delegate=delegate;app.setActivationPolicy(.regular);app.run() }
    var window:NSWindow!; var web:WKWebView!; var service:Process?; var logHandle:FileHandle?; var root=""; var attempts=0
    let base="http://127.0.0.1:8770"
    var openingPath="/";var serviceReady=false
    func application(_ application:NSApplication,open urls:[URL]) {
        guard let url=urls.first,url.scheme=="rikakaikou" else{return}
        openingPath=url.host=="studio" ? "/studio.html" : "/"
        if serviceReady {web.load(URLRequest(url:URL(string:base+openingPath)!))}
        window?.makeKeyAndOrderFront(nil);NSApp.activate(ignoringOtherApps:true)
    }
    func applicationDidFinishLaunching(_ notification:Notification) {
        guard let url=Bundle.main.url(forResource:"project-path",withExtension:"txt"),let text=try? String(contentsOf:url,encoding:.utf8) else { fail("找不到本地项目配置。");return }
        root=text.trimmingCharacters(in:.whitespacesAndNewlines)
        let configuration=WKWebViewConfiguration();configuration.mediaTypesRequiringUserActionForPlayback = .all
        web=WKWebView(frame:.zero,configuration:configuration);web.navigationDelegate=self;web.uiDelegate=self;web.allowsBackForwardNavigationGestures=true
        window=NSWindow(contentRect:NSRect(x:0,y:0,width:1200,height:850),styleMask:[.titled,.closable,.miniaturizable,.resizable],backing:.buffered,defer:false)
        window.title="我的开口";window.appearance=NSAppearance(named:.darkAqua);window.setFrameAutosaveName("MyKaikou");window.minSize=NSSize(width:780,height:620);window.contentView=web;window.center();window.makeKeyAndOrderFront(nil)
        let menu=NSMenu();let appItem=NSMenuItem();menu.addItem(appItem);let appMenu=NSMenu();appMenu.addItem(withTitle:"退出我的开口",action:#selector(NSApplication.terminate(_:)),keyEquivalent:"q");appItem.submenu=appMenu
        let editItem=NSMenuItem();editItem.title="编辑";menu.addItem(editItem);let edit=NSMenu(title:"编辑");for (name,selector,key) in [("撤销","undo:","z"),("剪切","cut:","x"),("复制","copy:","c"),("粘贴","paste:","v"),("全选","selectAll:","a")] {edit.addItem(withTitle:name,action:NSSelectorFromString(selector),keyEquivalent:key)};editItem.submenu=edit
        let viewItem=NSMenuItem();viewItem.title="页面";menu.addItem(viewItem);let view=NSMenu(title:"页面");view.addItem(withTitle:"刷新",action:#selector(reload),keyEquivalent:"r");view.addItem(withTitle:"返回首页",action:#selector(home),keyEquivalent:"h");viewItem.submenu=view;NSApp.mainMenu=menu
        web.loadHTMLString("<html><body style='background:#100c24;color:#dcc9f5;font:18px -apple-system;padding:80px'><h1 style='font-weight:400'>我的开口</h1><p>正在准备你的声音工作台…</p></body></html>",baseURL:nil)
        checkService(startIfNeeded:true);NSApp.activate(ignoringOtherApps:true)
    }
    @objc func reload(){web.reload()}
    @objc func home(){web.load(URLRequest(url:URL(string:base)!))}
    func checkService(startIfNeeded:Bool) {
        var req=URLRequest(url:URL(string:base+"/api/health")!);req.timeoutInterval=1
        URLSession.shared.dataTask(with:req){[weak self] data,_,_ in DispatchQueue.main.async {
            guard let self=self else{return}
            if let data=data,let json=(try? JSONSerialization.jsonObject(with:data)) as? [String:Any],json["app"] as? String == "rika-kaikou",json["root"] as? String == self.root,(json["version"] as? Int ?? 0)>=4 {self.serviceReady=true;self.web.load(URLRequest(url:URL(string:self.base+self.openingPath)!));return}
            if startIfNeeded {self.startService()} else {self.attempts+=1;if self.attempts<50 {DispatchQueue.main.asyncAfter(deadline:.now()+0.3){self.checkService(startIfNeeded:false)}}else{self.fail("本地服务未能启动。请检查项目文件夹和音频环境，或查看 desktop-service.log。")} }
        }}.resume()
    }
    func startService(){
        let process=Process();process.executableURL=URL(fileURLWithPath:"/usr/bin/python3");process.arguments=[root+"/server.py"];process.currentDirectoryURL=URL(fileURLWithPath:root)
        var env=ProcessInfo.processInfo.environment;env["PATH"]="/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin";env["PYTHONUNBUFFERED"]="1"
        if let data=try? Data(contentsOf:URL(fileURLWithPath:root+"/runtime.json")),let settings=(try? JSONSerialization.jsonObject(with:data)) as? [String:String] {env["KAIKOU_PYTHON"]=settings["python"];env["KAIKOU_DATA"]=settings["data"]}
        process.environment=env
        let log=root+"/desktop-service.log";if !FileManager.default.fileExists(atPath:log){FileManager.default.createFile(atPath:log,contents:nil)}
        if let handle=FileHandle(forWritingAtPath:log){handle.seekToEndOfFile();logHandle=handle;process.standardOutput=handle;process.standardError=handle}
        do{try process.run();service=process;checkService(startIfNeeded:false)}catch{fail("本地服务启动失败："+error.localizedDescription)}
    }
    func fail(_ message:String){let alert=NSAlert();alert.messageText="我的开口";alert.informativeText=message;alert.runModal()}
    func applicationShouldTerminateAfterLastWindowClosed(_ sender:NSApplication)->Bool{true}
    func applicationShouldTerminate(_ sender:NSApplication)->NSApplication.TerminateReply {
        // Service remains alive so background audio jobs are not lost when closing the window.
        return .terminateNow
    }
    func webView(_ webView:WKWebView,runOpenPanelWith parameters:WKOpenPanelParameters,initiatedByFrame frame:WKFrameInfo,completionHandler:@escaping([URL]?)->Void){let panel=NSOpenPanel();panel.canChooseDirectories=false;panel.allowsMultipleSelection=parameters.allowsMultipleSelection;panel.allowedFileTypes=["wav","m4a","mp3","aiff","flac","caf"];panel.beginSheetModal(for:window){result in completionHandler(result == .OK ? panel.urls:nil)}}
    func webView(_ webView:WKWebView,requestMediaCapturePermissionFor origin:WKSecurityOrigin,initiatedByFrame frame:WKFrameInfo,type:WKMediaCaptureType,decisionHandler:@escaping (WKPermissionDecision)->Void) {
        decisionHandler((origin.host=="127.0.0.1"||origin.host=="localhost") && type == .microphone ? .prompt : .deny)
    }
    func webView(_ webView:WKWebView,decidePolicyFor navigationAction:WKNavigationAction,decisionHandler:@escaping (WKNavigationActionPolicy)->Void){
        if navigationAction.shouldPerformDownload{decisionHandler(.download);return}
        if let url=navigationAction.request.url,let host=url.host,host != "127.0.0.1" && host != "localhost" {NSWorkspace.shared.open(url);decisionHandler(.cancel);return}
        decisionHandler(.allow)
    }
    func webView(_ webView:WKWebView,navigationAction:WKNavigationAction,didBecome download:WKDownload){download.delegate=self}
    func webView(_ webView:WKWebView,navigationResponse:WKNavigationResponse,didBecome download:WKDownload){download.delegate=self}
    func download(_ download:WKDownload,decideDestinationUsing response:URLResponse,suggestedFilename:String,completionHandler:@escaping(URL?)->Void){let panel=NSSavePanel();panel.nameFieldStringValue=suggestedFilename;panel.beginSheetModal(for:window){result in completionHandler(result == .OK ? panel.url:nil)}}
}
