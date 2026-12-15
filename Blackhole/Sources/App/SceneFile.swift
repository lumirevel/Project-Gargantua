import CryptoKit
import Foundation

/// `--scene FILE.json`: one file describes a render; it expands into the
/// ordinary renderer flags before anything else reads the arguments, so the
/// scene path and the flag path run the same code.
///
/// File shape:
///
///     {
///       "scene": "w13-hero",
///       "contract": "docs/realism/mri_wide_disk_scene_w13_v1.md",
///       "extends": ["presets/mri-v2-surface.json"],
///       "physics":     { "metric": "kerr", "spin": 0.9 },
///       "observer":    { "camX": 26, "fov": 50.2 },
///       "interpreter": { "look": "hdr-rich-bloom" },
///       "output":      { "width": 3840, "height": 2160 },
///       "data":        { "disk-atlas": "${BH_MRI_V2_LIBRARY}" }
///     }
///
/// Keys are flag names without the leading `--`. Values are strings, numbers
/// or booleans (`true` passes the bare flag, `false` omits it). Strings
/// expand `${VAR}` from the environment. `extends` paths are relative to the
/// file that names them.
///
/// Precedence follows the renderer's first-occurrence rule: explicit command
/// line flags, then the scene, then its presets in `extends` order. A key may
/// appear only once across a scene and its presets; a preset that needs a
/// different value must be split, not overridden, so no value is shadowed
/// silently. The command line may override any key.
///
/// The section a key sits in is recorded but not yet enforced; the
/// physics/interpreter split of the flag table comes in a later step.
enum SceneFile {
    static let sections = ["physics", "observer", "interpreter", "output", "data"]
    // "order" and "source" belong to the source-model presets that
    // run_pipeline.sh also reads (scenes/presets/source-models/).
    static let metaKeys: Set<String> = ["scene", "contract", "extends", "notes", "order", "source"]

    struct Entry {
        let key: String
        let values: [String]  // [] = bare flag
        let section: String
        let source: String
    }

    struct Loaded {
        var entries: [Entry] = []
        var files: [(path: String, sha256: String)] = []
        var sceneName = ""
        var contract = ""
    }

    struct SceneError: Error, CustomStringConvertible {
        let description: String
    }

    /// Returns `arguments` with `--scene FILE` replaced by the scene's flags.
    /// Arguments without `--scene` come back unchanged.
    static func expand(_ arguments: [String]) throws -> [String] {
        let sceneIndices = arguments.indices.filter { arguments[$0] == "--scene" }
        guard let idx = sceneIndices.first else { return arguments }
        guard sceneIndices.count == 1 else { throw SceneError(description: "--scene may be given once") }
        guard idx + 1 < arguments.count else { throw SceneError(description: "--scene needs a file path") }
        let scenePath = arguments[idx + 1]
        var explicit = arguments
        explicit.removeSubrange(idx...(idx + 1))
        let printOnly = explicit.contains("--print-scene-args")
        explicit.removeAll { $0 == "--print-scene-args" }

        var loaded = Loaded()
        var seen: [String: String] = [:]
        try load(path: absolute(scenePath, relativeTo: FileManager.default.currentDirectoryPath),
                 into: &loaded, seen: &seen, chain: [], isRoot: true)

        let explicitFlags = Set(explicit.dropFirst().filter { $0.hasPrefix("--") })
        var expanded = explicit
        var overridden: [String] = []
        for entry in loaded.entries {
            let flag = "--" + entry.key
            if explicitFlags.contains(flag) {
                overridden.append(flag)
                continue
            }
            expanded.append(flag)
            expanded.append(contentsOf: entry.values)
        }

        if printOnly {
            print(expanded.dropFirst().map(shellQuote).joined(separator: " "))
            exit(0)
        }
        try writeProvenance(scenePath: scenePath, loaded: loaded, expanded: expanded,
                            overridden: overridden)
        let suffix = overridden.isEmpty ? "" : ", command line overrides \(overridden.joined(separator: " "))"
        print("scene=\(loaded.sceneName.isEmpty ? scenePath : loaded.sceneName) files=\(loaded.files.count) flags=\(loaded.entries.count)\(suffix)")
        return expanded
    }

    private static func load(path: String, into loaded: inout Loaded, seen: inout [String: String],
                             chain: [String], isRoot: Bool) throws {
        if chain.contains(path) {
            throw SceneError(description: "scene extends cycle: \((chain + [path]).joined(separator: " -> "))")
        }
        guard let data = FileManager.default.contents(atPath: path) else {
            throw SceneError(description: "scene file not found: \(path)")
        }
        let digest = SHA256.hash(data: data).map { String(format: "%02x", $0) }.joined()
        loaded.files.append((path, digest))
        guard let root = try JSONSerialization.jsonObject(with: data) as? [String: Any] else {
            throw SceneError(description: "\(path): top level must be a JSON object")
        }
        for key in root.keys where !metaKeys.contains(key) && !sections.contains(key) {
            throw SceneError(description: "\(path): unknown top-level key '\(key)' (sections: \(sections.joined(separator: ", ")))")
        }
        if isRoot {
            loaded.sceneName = root["scene"] as? String ?? ""
            loaded.contract = root["contract"] as? String ?? ""
        }
        for section in sections {
            guard let raw = root[section] else { continue }
            guard let table = raw as? [String: Any] else {
                throw SceneError(description: "\(path): '\(section)' must be an object")
            }
            for key in table.keys.sorted() {
                if key.hasPrefix("-") {
                    throw SceneError(description: "\(path): write '\(key.drop { $0 == "-" })' without leading dashes")
                }
                if let first = seen[key] {
                    throw SceneError(description: "\(path): '\(key)' is already set in \(first); a scene key may be set once across a scene and its presets")
                }
                seen[key] = path
                guard let values = try flagValues(table[key]!, key: key, path: path) else { continue }
                loaded.entries.append(Entry(key: key, values: values, section: section, source: path))
            }
        }
        let parents: [String]
        switch root["extends"] {
        case nil: parents = []
        case let one as String: parents = [one]
        case let many as [String]: parents = many
        default: throw SceneError(description: "\(path): 'extends' must be a path or a list of paths")
        }
        let dir = (path as NSString).deletingLastPathComponent
        for parent in parents {
            try load(path: absolute(try expandEnv(parent, key: "extends", path: path), relativeTo: dir),
                     into: &loaded, seen: &seen, chain: chain + [path], isRoot: false)
        }
    }

    /// nil = omit the flag (`false`).
    private static func flagValues(_ value: Any, key: String, path: String) throws -> [String]? {
        if let number = value as? NSNumber {
            if CFGetTypeID(number) == CFBooleanGetTypeID() {
                return number.boolValue ? [] : nil
            }
            if CFNumberIsFloatType(number) {
                return [String(number.doubleValue)]
            }
            return [String(number.int64Value)]
        }
        if let string = value as? String {
            return [try expandEnv(string, key: key, path: path)]
        }
        throw SceneError(description: "\(path): '\(key)' must be a string, number or boolean")
    }

    private static func expandEnv(_ string: String, key: String, path: String) throws -> String {
        var out = ""
        var rest = Substring(string)
        while let open = rest.range(of: "${") {
            out += rest[..<open.lowerBound]
            guard let close = rest[open.upperBound...].firstIndex(of: "}") else {
                throw SceneError(description: "\(path): '\(key)' has an unclosed ${")
            }
            let name = String(rest[open.upperBound..<close])
            guard let value = ProcessInfo.processInfo.environment[name], !value.isEmpty else {
                throw SceneError(description: "\(path): '\(key)' needs environment variable \(name)")
            }
            out += value
            rest = rest[rest.index(after: close)...]
        }
        return out + rest
    }

    private static func absolute(_ path: String, relativeTo dir: String) -> String {
        let expanded = (path as NSString).expandingTildeInPath
        let joined = expanded.hasPrefix("/") ? expanded : (dir as NSString).appendingPathComponent(expanded)
        return (joined as NSString).standardizingPath
    }

    private static func value(of flag: String, in args: [String]) -> String? {
        guard let i = args.firstIndex(of: flag), i + 1 < args.count else { return nil }
        return args[i + 1]
    }

    /// `<image>.scene.json` next to the image (or the --output file): the
    /// scene files with their hashes, the contract the scene claims, and the
    /// exact argument list the renderer ran with.
    private static func writeProvenance(scenePath: String, loaded: Loaded, expanded: [String],
                                        overridden: [String]) throws {
        guard let target = value(of: "--image-out", in: expanded) ?? value(of: "--output", in: expanded) else {
            return
        }
        let record: [String: Any] = [
            "version": 1,
            "scene": loaded.sceneName,
            "contract": loaded.contract,
            "files": loaded.files.map { ["path": $0.path, "sha256": $0.sha256] },
            "commandLineOverrides": overridden,
            "sections": Dictionary(grouping: loaded.entries, by: { $0.section })
                .mapValues { $0.map { $0.key }.sorted() },
            "arguments": Array(expanded.dropFirst()),
        ]
        let data = try JSONSerialization.data(withJSONObject: record, options: [.prettyPrinted, .sortedKeys])
        let url = URL(fileURLWithPath: target + ".scene.json")
        try? FileManager.default.createDirectory(at: url.deletingLastPathComponent(),
                                                 withIntermediateDirectories: true)
        try data.write(to: url)
    }

    private static func shellQuote(_ s: String) -> String {
        if s.range(of: "^[A-Za-z0-9_./:=+,@%-]+$", options: .regularExpression) != nil { return s }
        return "'" + s.replacingOccurrences(of: "'", with: "'\\''") + "'"
    }
}
