import Foundation
import Darwin

private struct RendererBuildContract: Encodable {
    let schema = "blackhole-renderer-build-contract-v3"
    let packedABIValidated = true
    let productPairManifestSchema = RendererProductPairContract.manifestSchema
    let productPairManifestFileName = RendererProductPairContract.manifestFileName
    let productPairManifestSHA256: String
    let executableFileName: String
    let executableSHA256: String
    let metalLibraryFileName: String
    let metalLibrarySHA256: String
    let metalLibraryLoadPolicy: String
    let productPairPolicy: String
    let metalMathMode: String
    let atlasStackProtocol: String
    let serveTimeProtocol: String
    let sourceSelection: String
    let sourceFileCount: Int
    let sourceAggregateSHA256: String
}

enum AppMain {
    static func run(arguments: [String]) throws {
        var scientificOutputPreviousUmask: mode_t?
        defer {
            if let previous = scientificOutputPreviousUmask {
                _ = Darwin.umask(previous)
            }
        }
        // Parse the scientific admission request before every early-exit route.
        // A paper-grade invocation therefore cannot bypass admission by also
        // selecting help, ABI diagnostics, regression, or build introspection.
        let scientificAdmissionRequest = try ScientificAdmissionRequest.parse(
            arguments: arguments
        )
        if arguments.contains("--print-science-admission-schema") {
            let userArguments = arguments.first?.hasPrefix("--") == true
                ? arguments
                : Array(arguments.dropFirst())
            guard userArguments == ["--print-science-admission-schema"] else {
                throw NSError(
                    domain: "Blackhole.ScientificAdmission.Schema",
                    code: 1,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "--print-science-admission-schema must be used alone",
                    ]
                )
            }
            let data = try ScientificAdmissionVerifier.schemaReferenceData()
            guard let json = String(data: data, encoding: .utf8) else {
                throw NSError(
                    domain: "Blackhole.ScientificAdmission.Schema",
                    code: 2,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "failed to encode science admission schema reference",
                    ]
                )
            }
            print(json)
            return
        }
        // Host-only product introspection for the GUI cache gate. Keep this ahead
        // of ParamsBuilder so it neither creates a Metal device nor resolves a
        // render configuration. The final Xcode build phase binds this executable
        // and its adjacent metallib in a manifest. Re-hash both files here and
        // fail closed before advertising any compiled protocol. No MTLDevice,
        // MTLLibrary, ParamsBuilder, or Renderer is created on this route.
        if arguments.contains("--print-build-contract") {
            try validatePackedParamsABIOrThrow()
            guard let executableURL = Bundle.main.executableURL?.resolvingSymlinksInPath() else {
                throw NSError(
                    domain: "Blackhole.RendererBuildContract",
                    code: 1,
                    userInfo: [NSLocalizedDescriptionKey: "failed to resolve renderer executable"]
                )
            }
            let verified = try RendererProductPairVerifier.verifyAdjacent(
                executableURL: executableURL
            )
            let manifest = verified.manifest
            let encoder = JSONEncoder()
            encoder.outputFormatting = [.sortedKeys]
            let data = try encoder.encode(RendererBuildContract(
                productPairManifestSHA256: verified.manifestSHA256,
                executableFileName: manifest.executableFileName,
                executableSHA256: verified.executableSHA256,
                metalLibraryFileName: manifest.metalLibraryFileName,
                metalLibrarySHA256: verified.metalLibrarySHA256,
                metalLibraryLoadPolicy: manifest.metalLibraryLoadPolicy,
                productPairPolicy: manifest.productPairPolicy,
                metalMathMode: manifest.metalMathMode,
                atlasStackProtocol: manifest.atlasStackProtocol,
                serveTimeProtocol: manifest.serveTimeProtocol,
                sourceSelection: manifest.sourceSelection,
                sourceFileCount: manifest.sourceFileCount,
                sourceAggregateSHA256: manifest.sourceAggregateSHA256
            ))
            guard let json = String(data: data, encoding: .utf8) else {
                throw NSError(
                    domain: "Blackhole.RendererBuildContract",
                    code: 1,
                    userInfo: [NSLocalizedDescriptionKey: "failed to encode renderer build contract"]
                )
            }
            print(json)
            return
        }
        if arguments.contains("--help") || arguments.contains("-h") {
            CLI.printUsage()
            return
        }
        let logical = CLI.parse(arguments: arguments)
        var built = ParamsBuilder.build(from: logical)

        if built.runRegression {
            try RegressionRunner.run(arguments: built.rawArguments)
            return
        }
        if built.printPackedLayout {
            printPackedParamsLayout()
            return
        }
        if built.validatePackedABI {
            try validatePackedParamsABIOrThrow()
            print("PackedParams ABI validation passed")
            return
        }

        guard var resolvedConfig = built.resolvedConfig, var packedParams = built.packedParams else {
            fail("missing resolved render configuration")
        }
        if scientificAdmissionRequest.candidateOnly {
            let data = try ScientificAdmissionVerifier.candidateReferenceData(
                config: resolvedConfig,
                packedParams: packedParams
            )
            guard let json = String(data: data, encoding: .utf8) else {
                throw NSError(
                    domain: "Blackhole.ScientificAdmission.Candidate",
                    code: 1,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "failed to encode unadmitted config candidate",
                    ]
                )
            }
            print(json)
            return
        }
        if scientificAdmissionRequest.isPaperGrade {
            guard let executableURL = Bundle.main.executableURL else {
                throw NSError(
                    domain: "Blackhole.ScientificAdmission",
                    code: 1,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "failed to resolve executable for scientific admission",
                    ]
                )
            }
            let verified = try RendererProductPairVerifier.verifyAdjacent(
                executableURL: executableURL
            )
            try ScientificAdmissionVerifier.admit(
                request: scientificAdmissionRequest,
                config: &resolvedConfig,
                packedParams: packedParams,
                pair: verified
            )
            // Reject every ordinary output name that already exists. The
            // transaction attached below writes into private staging from the
            // first byte, so these signed logical names remain absent unless a
            // future separately authorized publisher creates aliases.
            try ScientificOutputQuarantine.validateFreshPaperGradeOutputs(
                collisionPath: resolvedConfig.outPath,
                hdr32Path: resolvedConfig.linear32OutPath,
                imagePath: resolvedConfig.imageOutPath
            )
            let admittedResolvedConfigSHA256 =
                resolvedConfig.scientificAdmission.resolvedConfigSHA256
            let preTransactionResolvedConfigSHA256 =
                try ScientificAdmissionVerifier.resolvedConfigSHA256(
                    resolvedConfig,
                    packedParams: packedParams
                )
            guard preTransactionResolvedConfigSHA256 ==
                    admittedResolvedConfigSHA256 else {
                throw NSError(
                    domain: "Blackhole.ScientificOutputTransaction",
                    code: 1,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "paper-grade resolved configuration changed " +
                            "before output staging",
                    ]
                )
            }
            let admission = resolvedConfig.scientificAdmission
            let requestedOutputs = ScientificRequestedOutputPaths(
                collision64: resolvedConfig.outPath,
                hdr32: resolvedConfig.linear32OutPath,
                image: resolvedConfig.imageOutPath
            )
            let runBinding = ScientificRunBindingV1(
                schema: ScientificOutputTransaction.runBindingSchema,
                claimProfile: admission.claimProfile,
                scopedAllowedClaim: admission.scopedAllowedClaim,
                sourceRadialWindow: admission.sourceRadialWindow,
                emissionAngularLaw: admission.emissionAngularLaw,
                admissionLedgerSHA256: admission.ledgerSHA256,
                admissionSignatureSHA256: admission.signatureSHA256,
                productPairManifestSHA256:
                    admission.productPairManifestSHA256,
                executableSHA256: admission.executableSHA256,
                metalLibrarySHA256: admission.metalLibrarySHA256,
                rendererSourceFileCount:
                    admission.rendererSourceFileCount,
                rendererSourceAggregateSHA256:
                    admission.rendererSourceAggregateSHA256,
                resolvedConfigSchema: admission.resolvedConfigSchema,
                resolvedConfigSHA256: admission.resolvedConfigSHA256,
                packedParamsSchema: admission.packedParamsSchema,
                packedParamsFieldCount:
                    admission.packedParamsFieldCount,
                packedParamsCanonicalSHA256:
                    admission.packedParamsCanonicalSHA256,
                requestedOutputs: requestedOutputs
            )
            resolvedConfig.scientificOutputTransaction =
                try ScientificOutputTransaction.begin(
                    requestedPaths: requestedOutputs,
                    runBinding: runBinding
                )
            let postTransactionResolvedConfigSHA256 =
                try ScientificAdmissionVerifier.resolvedConfigSHA256(
                    resolvedConfig,
                    packedParams: packedParams
                )
            guard postTransactionResolvedConfigSHA256 ==
                    admittedResolvedConfigSHA256,
                  postTransactionResolvedConfigSHA256 ==
                    preTransactionResolvedConfigSHA256 else {
                let stagingError = NSError(
                    domain: "Blackhole.ScientificOutputTransaction",
                    code: 2,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "attaching scientific output staging changed the " +
                            "signed resolved-config or PackedParams digest",
                    ]
                )
                if let transaction =
                    resolvedConfig.scientificOutputTransaction {
                    do {
                        _ = try transaction.closeIncompleteAfterFailure(
                            stagingError
                        )
                    } catch {
                        throw NSError(
                            domain: "Blackhole.ScientificOutputCustody",
                            code: 3,
                            userInfo: [
                                NSLocalizedDescriptionKey:
                                    "scientific output staging changed the " +
                                    "admitted digest and its abort journal " +
                                    "also failed: \(error.localizedDescription)",
                                NSUnderlyingErrorKey: stagingError,
                            ]
                        )
                    }
                }
                throw stagingError
            }
            // The private directory already blocks traversal, and this
            // process-local mask also makes every renderer/converter-created
            // staging leaf 0600 from its first creation.
            scientificOutputPreviousUmask = Darwin.umask(0o077)
        }
        if !built.dumpPackedParamsPath.isEmpty {
            do {
                try dumpPackedParams(
                    &packedParams,
                    to: built.dumpPackedParamsPath
                )
            } catch {
                if scientificAdmissionRequest.isPaperGrade,
                   let transaction =
                    resolvedConfig.scientificOutputTransaction {
                    do {
                        _ = try transaction.closeIncompleteAfterFailure(error)
                    } catch let custodyError {
                        throw NSError(
                            domain: "Blackhole.ScientificOutputCustody",
                            code: 4,
                            userInfo: [
                                NSLocalizedDescriptionKey:
                                    "packed-parameter dump failed after " +
                                    "scientific staging began and its abort " +
                                    "journal also failed: " +
                                    custodyError.localizedDescription,
                                NSUnderlyingErrorKey: error,
                            ]
                        )
                    }
                }
                throw error
            }
            print("dumped packed params to: \(built.dumpPackedParamsPath)")
        }
        built.resolvedConfig = nil
        built.packedParams = nil
        do {
            if arguments.contains("--serve") {
                try Renderer.serve(
                    config: &resolvedConfig,
                    params: packedParams
                )
            } else if !resolvedConfig.composeHDRInputPath.isEmpty {
                try Renderer.composeHDRInput(
                    config: &resolvedConfig,
                    params: packedParams
                )
            } else {
                try Renderer.render(
                    config: &resolvedConfig,
                    params: packedParams
                )
            }
        } catch {
            let renderError = error
            guard scientificAdmissionRequest.isPaperGrade else {
                throw renderError
            }
            let renderNSError = renderError as NSError
            if renderNSError.domain ==
                    "Blackhole.ScientificRenderResult" &&
                renderNSError.code == 1 {
                // The normal post-render gate already retained every artifact
                // inside the private transaction and wrote its
                // INCOMPLETE-SCOPED-CLOSED journal.
                throw renderError
            }
            do {
                if let transaction =
                    resolvedConfig.scientificOutputTransaction {
                    let custodyManifest =
                        try transaction.closeIncompleteAfterFailure(
                            renderError
                        )
                    guard transaction
                            .terminalJournalDurabilityIsConfirmed else {
                        throw NSError(
                            domain:
                                "Blackhole.ScientificOutputCustody",
                            code: 5,
                            userInfo: [
                                NSLocalizedDescriptionKey:
                                    "a terminal scientific journal was " +
                                    "published but its directory durability " +
                                    "was not confirmed",
                            ]
                        )
                    }
                    fputs(
                        "paper-grade failed-render staged custody manifest: " +
                        custodyManifest + "\n",
                        stderr
                    )
                } else {
                    // Emergency compatibility fallback for a failure before a
                    // transaction could be attached. A normal admitted render
                    // never writes to these ordinary paths.
                    let custody =
                        try ScientificOutputQuarantine
                            .quarantinePaperGradeOutputsAfterFailure(
                                collisionPath: resolvedConfig.outPath,
                                hdr32Path:
                                    resolvedConfig.linear32OutPath,
                                imagePath: resolvedConfig.imageOutPath
                            )
                    let custodyManifest =
                        try ScientificOutputQuarantine
                            .writeRenderFailureCustodyManifestExclusive(
                                outcome: custody,
                                requestedImagePath:
                                    resolvedConfig.imageOutPath
                            )
                    fputs(
                        "paper-grade failed-render custody manifest: " +
                        custodyManifest + "\n",
                        stderr
                    )
                    guard custody.status !=
                            "QUARANTINE-INCOMPLETE-FAIL-CLOSED" else {
                        throw NSError(
                            domain:
                                "Blackhole.ScientificOutputCustody",
                            code: 1,
                            userInfo: [
                                NSLocalizedDescriptionKey:
                                    "paper-grade render failed and ordinary " +
                                    "output custody is incomplete: " +
                                    custody.blockers.joined(
                                        separator: ", "
                                    ),
                            ]
                        )
                    }
                }
            } catch let custodyError {
                throw NSError(
                    domain: "Blackhole.ScientificOutputCustody",
                    code: 2,
                    userInfo: [
                        NSLocalizedDescriptionKey:
                            "paper-grade render failed and output custody " +
                            "also failed: \(custodyError.localizedDescription)",
                        NSUnderlyingErrorKey: renderError,
                    ]
                )
            }
            throw renderError
        }
    }
}
