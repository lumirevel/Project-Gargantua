import CryptoKit
import Foundation

// EXPERIMENTAL (exp/super-eddington-scattering).  Axisymmetric (r, theta)
// radiation table of a radiative GRMHD simulation, rendered by the KS volume
// route with electron scattering (--disk-radiation-table, route A of
// docs/realism/super_eddington_scattering_design_v1.md).
//
// The table file (scripts/build_koral_radiation_table_v1.py) holds
// 2 nTheta rows of nR float4 texels; the host appends one header row and
// uploads it as the disk atlas texture (the atlas source itself is off):
//   texel 0 (ln r_min, ln r_max, r_g [cm], scattering mode)
//   texel 1 (nTheta, kappa_es [cm^2/g], 1 = header version, 0)
// volume_rt.metal (kerr_ks_volume_table_header_v1) reads it back and fails
// closed on any mismatch.
struct RadiationTableMetaV1: Codable {
    struct Source: Codable {
        var path: String
        var md5: String
        var model: String
        var doi: String
        var paper: String
    }

    var format: String
    var nR: Int
    var nTheta: Int
    var lnRMin: Double
    var lnRMax: Double
    var massMsun: Double
    var rgCm: Double
    var spin: Double
    var rReliable: Double
    var kappaEs: Double
    var bytes: Int
    var sha256: String
    var source: Source
}

enum RadiationScatteringModeV1: String, Codable {
    case full          // S = (1 - eps) J + eps B, J from the simulation's Ehat
    case none          // scattering dropped (diagnostic)
    case lte           // scattering treated as absorption, S = B(T_gas) (diagnostic)

    var shaderValue: Float {
        switch self {
        case .full: return 0
        case .none: return 1
        case .lte: return 2
        }
    }
}

struct RadiationTableV1 {
    static let format = "koral-rtheta-radiation-table-v1"

    let meta: RadiationTableMetaV1
    let atlasData: Data     // table rows + header row
    let width: Int
    let height: Int

    static func load(path: String, scattering: RadiationScatteringModeV1) throws -> RadiationTableV1 {
        func failure(_ message: String) -> NSError {
            NSError(domain: "Blackhole", code: 40,
                    userInfo: [NSLocalizedDescriptionKey: "--disk-radiation-table: \(message)"])
        }
        let url = URL(fileURLWithPath: path)
        let metaURL = URL(fileURLWithPath: path + ".json")
        let meta = try JSONDecoder().decode(RadiationTableMetaV1.self, from: Data(contentsOf: metaURL))
        guard meta.format == format else { throw failure("format \(meta.format), expected \(format)") }
        guard meta.nR >= 2, meta.nTheta >= 2, meta.lnRMax > meta.lnRMin,
              meta.rgCm > 0, meta.kappaEs > 0 else {
            throw failure("invalid grid or units in \(metaURL.lastPathComponent)")
        }
        let body = try Data(contentsOf: url, options: [.mappedIfSafe])
        let rowBytes = meta.nR * MemoryLayout<SIMD4<Float>>.stride
        guard body.count == 2 * meta.nTheta * rowBytes, body.count == meta.bytes else {
            throw failure("size \(body.count) does not match \(meta.nR) x \(2 * meta.nTheta) float4")
        }
        let digest = SHA256.hash(data: body).map { String(format: "%02x", $0) }.joined()
        guard digest == meta.sha256 else { throw failure("sha256 mismatch") }

        var header = [SIMD4<Float>](repeating: SIMD4<Float>(0, 0, 0, 0), count: meta.nR)
        header[0] = SIMD4<Float>(Float(meta.lnRMin), Float(meta.lnRMax), Float(meta.rgCm),
                                 scattering.shaderValue)
        header[1] = SIMD4<Float>(Float(meta.nTheta), Float(meta.kappaEs), 1, 0)
        var data = Data(body)
        header.withUnsafeBytes { data.append(contentsOf: $0) }
        return RadiationTableV1(meta: meta, atlasData: data,
                                width: meta.nR, height: 2 * meta.nTheta + 1)
    }
}
