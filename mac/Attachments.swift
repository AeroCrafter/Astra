import Cocoa
import WebKit
import ImageIO

// A native drop or explicit Paste action is the only entry point to the pasteboard.
enum Incoming {
    static let types: [NSPasteboard.PasteboardType] = [.fileURL, .png, .tiff, .init("public.jpeg")]
    static func accepts(_ board:NSPasteboard) -> Bool {
        board.availableType(from:types) != nil
    }

    static func png(_ data:Data) -> Data? {
        guard let src = CGImageSourceCreateWithData(data as CFData, nil),
              let props = CGImageSourceCopyPropertiesAtIndex(src,0,nil) as? [String:Any],
              let w = props[kCGImagePropertyPixelWidth as String] as? Int,
              let h = props[kCGImagePropertyPixelHeight as String] as? Int,
              w > 0, h > 0, w <= 38000000 / h else { return nil }
        let opts:[CFString:Any] = [kCGImageSourceCreateThumbnailFromImageAlways:true,
            kCGImageSourceCreateThumbnailWithTransform:true,kCGImageSourceThumbnailMaxPixelSize:max(w,h)]
        guard let cg=CGImageSourceCreateThumbnailAtIndex(src,0,opts as CFDictionary) else {return nil}
        return NSBitmapImageRep(cgImage:cg).representation(using:.png,properties:[:])
    }

    static func receive(_ board:NSPasteboard, root:URL) -> [[String:Any]] {
        let list = board.readObjects(forClasses:[NSURL.self],options:[.urlReadingFileURLsOnly:true]) as? [URL] ?? []
        let fm = FileManager.default
        let base = root.appendingPathComponent("runtime/intake")
        var results = [[String:Any]]()
        func stage(_ file:URL?, _ data:Data?, _ name:String) {
            let token = UUID().uuidString.replacingOccurrences(of:"-",with:"").lowercased()
            let dir = base.appendingPathComponent(token)
            do {
                var ext = (name as NSString).pathExtension.lowercased()
                let conversion = ["tiff","tif","heic","heif","avif"].contains(ext)
                if conversion {ext="png"}
                guard ext.range(of:"^[a-z0-9]{1,12}$", options:.regularExpression) != nil,
                    name.range(of:"(?i)^\\.|credentials|password|api[_-]?key|token|secret|auth\\.json",options:.regularExpression)==nil
                    else {throw CocoaError(.fileReadUnsupportedScheme)}
                if let url=file {
                    let rv=try url.resourceValues(forKeys:[.isRegularFileKey,.isSymbolicLinkKey,.fileSizeKey])
                    guard url.isFileURL,rv.isRegularFile==true,rv.isSymbolicLink != true,
                        let size=rv.fileSize, size<=1073741824 else {throw CocoaError(.fileReadTooLarge)}
                }
                try fm.createDirectory(at:dir,withIntermediateDirectories:true,attributes:[.posixPermissions:0o700])
                let dest=dir.appendingPathComponent("file."+ext)
                if let file, !conversion {
                    try fm.copyItem(at:file,to:dest)
                } else {
                    let raw: Data
                    if let data {raw=data} else if let file {raw=try Data(contentsOf:file,options:.mappedIfSafe)}
                    else {throw CocoaError(.fileReadCorruptFile)}
                    guard let bytes=png(raw) else {throw CocoaError(.fileReadCorruptFile)}
                    try bytes.write(to:dest,options:.atomic)
                }
                try fm.setAttributes([.posixPermissions:0o600],ofItemAtPath:dest.path)
                let size=(try dest.resourceValues(forKeys:[.fileSizeKey])).fileSize ?? 0
                results.append(["staged":token,"name":name,"size":size,"ext":"."+ext])
            } catch {
                try? fm.removeItem(at:dir)
                results.append(["error":"Could not attach "+name])
            }
        }
        if list.count>10 {return [["error":"Attach up to 10 files."]]}
        if !list.isEmpty {
            for url in list {stage(url,nil,url.lastPathComponent)}
        } else if let type=board.availableType(from:[.png,.tiff,.init("public.jpeg")]),let data=board.data(forType:type){
            stage(nil,data,"Clipboard.png")
        }
        return results
    }
}

@MainActor final class AttachmentView: WKWebView {
    var root: URL!
    func showDrop(_ on:Bool){
        evaluateJavaScript("window.astraDrop?.("+String(on)+")")
    }
    func attach(_ board:NSPasteboard)->Bool{
        guard Incoming.accepts(board) else {return false}
        let items=Incoming.receive(board,root:root)
        guard !items.isEmpty else { return false }
        callAsyncJavaScript("window.astraReceive(items)",arguments:["items":items],in:nil,in:.page,completionHandler:nil)
        return true
    }
    override func draggingEntered(_ sender:NSDraggingInfo)->NSDragOperation {
        if Incoming.accepts(sender.draggingPasteboard){ showDrop(true);return .copy }
        return super.draggingEntered(sender)
    }
    override func draggingUpdated(_ sender:NSDraggingInfo)->NSDragOperation {
        if Incoming.accepts(sender.draggingPasteboard){return .copy}
        return super.draggingUpdated(sender)
    }
    override func draggingExited(_ sender:NSDraggingInfo?) {
        showDrop(false); super.draggingExited(sender)
    }
    override func prepareForDragOperation(_ sender:NSDraggingInfo)->Bool {
        Incoming.accepts(sender.draggingPasteboard) || super.prepareForDragOperation(sender)
    }
    override func performDragOperation(_ sender:NSDraggingInfo)->Bool {
        showDrop(false)
        return attach(sender.draggingPasteboard) || super.performDragOperation(sender)
    }
}
