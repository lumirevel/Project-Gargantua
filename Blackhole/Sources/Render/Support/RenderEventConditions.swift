import Foundation

extension RenderEvents {
    /// Tells the monitor what this render really uses, defaults included
    /// (EVENTS.md, `run.conditions`).  Reads the resolved configuration only.
    func reportConditions(_ config: ResolvedRenderConfig) {
        let step = max(config.downsampleArg, 1)
        conditions([
            "width": config.width / step, "height": config.height / step, "samples": step * step,
            "adaptive": config.adaptiveSSAATau > 0,
            "metric": config.metricName, "spin": Self.number(config.metricArg == 0 ? 0 : config.spinArg),
            "solarMasses": Self.number(Double(config.observerStateV1.scales.x)),
            "source": config.realismProfileID == 0 ? config.diskModelResolved : config.realismProfileName,
            "diskTime": Self.number(config.diskFlowTimeArg),
        ])
        conditions([
            "cameraX": Self.number(config.camXFactor), "cameraY": Self.number(config.camYFactor),
            "cameraZ": Self.number(config.camZFactor), "fieldOfView": Self.number(config.fovDeg),
            "roll": Self.number(config.rollDeg),
        ])
        // Outside these two modes the camera settings do not reach the picture.
        let manual = config.exposureModeID == 2
        let cameraUsed = manual || config.physicalCameraFilm
        var camera: [String: Any?] = [
            "look": config.composeLook, "presentation": config.presentationModeName,
            "exposureMode": manual ? "photographic" : config.autoExposureEnabled ? "auto" : "fixed",
            "exposureEV": Self.number(config.exposureEVArg), "cameraUsed": cameraUsed,
        ]
        if cameraUsed {
            camera["fNumber"] = Self.number(Double(config.cameraFNumberArg))
            camera["shutterSeconds"] = Self.number(Double(config.cameraShutterSecondsArg))
            camera["iso"] = Self.number(Double(config.cameraISOArg))
        }
        if manual && config.physicalCameraFilm { camera["ndStops"] = Self.number(config.physicalCameraND) }
        conditions(camera)
    }

    /// The neutral density filter that matches the camera's own metering.
    func reportMeteredND(_ stops: Double) {
        conditions(["ndStops": Self.number(stops, digits: 4)])
    }
}
