# Metal Pipeline Startup Retry Contract V1

## Scope

This contract addresses one observed host-service failure:

```text
Unable to reach MTLCompilerService
lookup with error 141 - Reentrancy avoided
```

It is an execution-robustness contract, not a physics correction and not
scientific evidence by itself.

## Required behavior

1. The normal pipeline build remains concurrent.
2. Every function specialization owns a fresh `MTLFunctionConstantValues`.
3. The first attempt's partial pipeline set is discarded before retry.
4. A retry is allowed only when every captured error chain identifies
   `MTLCompilerService` and either `Unable to reach` or
   `Reentrancy avoided`.
5. Numeric error code `141` alone never authorizes a retry. The Blackhole
   application owns a different code 141.
6. The retry is one serial pass with no sleep, recursion, process restart, or
   service mutation.
7. A source, function-name, ABI, admission, allocation, or other Metal error
   is returned immediately.
8. Failure of the serial retry is returned to the caller with the Metal
   compiler-service cause intact.

## Evidence boundary

`scripts/validate_metal_pipeline_startup_retry.py` checks the source-level
fail-closed structure and mutation controls. A source-current Release build
checks Swift/Metal SDK integration. Repeated source-current launches are still
required before claiming host-stable execution.

Neither the static gate nor one successful retry may promote a physics,
MRI-morphology, radiative-transfer, or scientific admission bundle.

