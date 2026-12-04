import Foundation

// HERO-1 gate H-L4 (docs/realism/16_hero1_scene_contract_v1.md).  Render
// metadata statement of the thin-disk source layer when the mri-eddy
// fluctuation (realism profile 8, thin route) is on: the frame is the
// admitted Novikov-Thorne backbone (layer 1) times a declared,
// non-admitted, mean-preserving flux factor F (layer 2).  The ledger names
// the model, its version, sigma, the disk time and the field epoch the
// shader uses, so a reader of the metadata cannot mistake layer 2 for the
// admitted science layer.  Metadata only: nothing here reaches the GPU.
struct ThinSourceLayerLedgerV1: Codable {
    var ledger: String
    var layer: Int
    var statement: String
    var backbone: String
    var backboneStatus: String
    var fluctuationModel: String
    var fluctuationPhysicsVersion: String
    var fluctuationAdmitted: Bool
    var sigma: Double
    var diskTime: Double
    var fieldEpoch: String
    var fluxFactor: String
    var lowAzimuthalModeAttenuation: Double
    var meanPreservation: String
    var limbLaw: String

    static func make(config: ResolvedRenderConfig) -> ThinSourceLayerLedgerV1? {
        // Thin route only; the KS volume route has its own ledger.
        guard config.realismProfileID == 8, config.ksVolumeAspect <= 0 else { return nil }
        let sigma = min(max(config.diskTurbulenceArg, 0), 1.5)
#if BH_MRI_EDDY_NO_M_ATTEN
        let mOuter = 0.0
#else
        let mOuter = 4.0
#endif
        return ThinSourceLayerLedgerV1(
            ledger: "thin-source-layer-ledger-v1",
            layer: sigma > 1.0e-4 ? 2 : 1,
            statement: sigma > 1.0e-4
                ? "layer 2: declared, non-admitted fluctuation over the admitted Novikov-Thorne backbone; "
                    + "the source luminance is preserved in the ensemble mean, not frame by frame"
                : "sigma = 0: the fluctuation is off and the frame reproduces layer 1 (H-L2)",
            backbone: "novikov-thorne-thin-annulus",
            backboneStatus: "admission candidate (documents 15 and 16, layer 1)",
            fluctuationModel: "mri-eddy-thin-disk-v1",
            fluctuationPhysicsVersion: config.mriEddyPhysicsVersion == 2 ? "v2" : "v1",
            fluctuationAdmitted: false,
            sigma: sigma,
            diskTime: config.diskFlowTimeArg,
            fieldEpoch: "t/M = 2 sqrt(2) diskTime + ct/M at the emission event",
            fluxFactor: "F = exp(sigma dn - sigma^2 vn / 2), T_eff -> T_eff F^(1/4)",
            lowAzimuthalModeAttenuation: mOuter,
            meanPreservation: "<F> = 1 over the field ensemble (Blackhole/scripts/validate_mri_eddy_field_v1.py); "
                + "per frame within the measured sampling error (scripts/validate_hero1_mean_preservation_v1.py)",
            limbLaw: config.thinLimbLawMode == 1 ? "grey-eddington-mono-v1" : "bolometric-linear-v1"
        )
    }
}
