import Cocoa

@main struct ClipboardSmoke {
    @MainActor static func main() throws {
        let fm=FileManager.default
        let dir=fm.temporaryDirectory.appendingPathComponent(UUID().uuidString)
        try fm.createDirectory(at:dir,withIntermediateDirectories:true)
        defer {try? fm.removeItem(at:dir)}
        let board=NSPasteboard.withUniqueName()
        defer {board.releaseGlobally()}
        board.setString("plain text", forType:.string)
        precondition(!Incoming.accepts(board))
        let img=NSBitmapImageRep(bitmapDataPlanes:nil,pixelsWide:32,pixelsHigh:16,bitsPerSample:8,samplesPerPixel:4,hasAlpha:true,isPlanar:false,colorSpaceName:.deviceRGB,bytesPerRow:0,bitsPerPixel:0)!
        for (kind,t) in [(NSBitmapImageRep.FileType.png,NSPasteboard.PasteboardType.png),(.tiff,.tiff)]{
            board.clearContents()
            board.setData(img.representation(using:kind,properties:[:])!,forType:t)
            precondition(Incoming.accepts(board))
            let input=Incoming.receive(board,root:dir)
            precondition(input.count==1 && input[0]["ext"] as? String==".png")
            let id=input[0]["staged"] as! String
            let png=try Data(contentsOf:dir.appendingPathComponent("runtime/intake/"+id+"/file.png"))
            precondition(NSBitmapImageRep(data:png)?.pixelsWide==32)
        }
        let paths=["test one.txt","数据.csv"].map{dir.appendingPathComponent($0)}
        for url in paths {try "Sample".write(to:url,atomically:true,encoding:.utf8)}
        board.clearContents()
        board.writeObjects(paths as [NSURL])
        let result=Incoming.receive(board,root:dir)
        precondition(result.compactMap{$0["name"] as? String}==paths.map{$0.lastPathComponent})
        let hidden=dir.appendingPathComponent(".credentials.txt")
        try "example".write(to:hidden,atomically:true,encoding:.utf8)
        board.clearContents()
        board.writeObjects([hidden as NSURL])
        precondition(Incoming.receive(board,root:dir).first?["error"] != nil)
        print("Native PNG, TIFF, plain text, two Finder file URLs and private file exclusion passed.")
    }
}
