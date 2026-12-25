import Foundation

// --scene expands into ordinary flags before anything reads the arguments.
let arguments: [String]
do {
    arguments = try SceneFile.expand(CommandLine.arguments)
    RenderTraceJournal.arguments = arguments
} catch {
    FileHandle.standardError.write(Data("error: \(error)\n".utf8))
    exit(2)
}

do {
    try AppMain.run(arguments: arguments)
} catch {
    FileHandle.standardError.write(Data("error: \(error)\n".utf8))
    exit(3)
}
