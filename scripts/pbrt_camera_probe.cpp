// SPDX-License-Identifier: Apache-2.0
//
// CAM-0 probe for pinned pbrt-v4.  This file is intentionally kept outside
// the pbrt checkout: the benchmark links it to an unmodified pbrt_lib and
// calls PerspectiveCamera::GenerateRay{,Differential} directly.

#include <pbrt/cameras.h>
#include <pbrt/film.h>
#include <pbrt/filters.h>
#include <pbrt/options.h>
#include <pbrt/pbrt.h>
#include <pbrt/util/math.h>
#include <pbrt/util/transform.h>

#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <stdexcept>
#include <string>

namespace {

double argument(int argc, char **argv, int index, const char *name) {
    if (index >= argc)
        throw std::runtime_error(std::string("missing argument: ") + name);
    char *end = nullptr;
    double value = std::strtod(argv[index], &end);
    if (!end || *end != '\0')
        throw std::runtime_error(std::string("invalid numeric argument: ") + name);
    return value;
}

void vector_json(const pbrt::Vector3f &v) {
    std::cout << '[' << v.x << ',' << v.y << ',' << v.z << ']';
}

void point_json(const pbrt::Point3f &p) {
    std::cout << '[' << p.x << ',' << p.y << ',' << p.z << ']';
}

}  // namespace

int main(int argc, char **argv) {
    // width height horizontal_fov lens_radius focal_distance,
    // origin(3), Blackhole right/up/back axes (9).
    if (argc != 18) {
        std::cerr << "usage: " << argv[0]
                  << " width height horizontal_fov lens_radius focal_distance"
                     " ox oy oz rx ry rz ux uy uz bx by bz\n";
        return 2;
    }

    try {
        const int width = int(argument(argc, argv, 1, "width"));
        const int height = int(argument(argc, argv, 2, "height"));
        const pbrt::Float fov = pbrt::Float(argument(argc, argv, 3, "fov"));
        const pbrt::Float lensRadius =
            pbrt::Float(argument(argc, argv, 4, "lens_radius"));
        const pbrt::Float focalDistance =
            pbrt::Float(argument(argc, argv, 5, "focal_distance"));
        if (width <= 0 || height <= 0)
            throw std::runtime_error("resolution must be positive");

        const pbrt::Point3f origin(argument(argc, argv, 6, "ox"),
                                   argument(argc, argv, 7, "oy"),
                                   argument(argc, argv, 8, "oz"));
        const pbrt::Vector3f right(argument(argc, argv, 9, "rx"),
                                   argument(argc, argv, 10, "ry"),
                                   argument(argc, argv, 11, "rz"));
        const pbrt::Vector3f up(argument(argc, argv, 12, "ux"),
                                argument(argc, argv, 13, "uy"),
                                argument(argc, argv, 14, "uz"));
        const pbrt::Vector3f back(argument(argc, argv, 15, "bx"),
                                  argument(argc, argv, 16, "by"),
                                  argument(argc, argv, 17, "bz"));

        pbrt::PBRTOptions options;
        options.quiet = true;
        options.renderingSpace = pbrt::RenderingCoordinateSystem::World;
        pbrt::InitPBRT(options);

        pbrt::Filter filter = new pbrt::BoxFilter(pbrt::Vector2f(0.5, 0.5));
        pbrt::Point2i resolution(width, height);
        pbrt::FilmBaseParameters filmParameters(
            resolution, pbrt::Bounds2i(pbrt::Point2i(0, 0), resolution), filter,
            1., pbrt::PixelSensor::CreateDefault(), "/private/tmp/cam0-unused.exr");
        auto *film = new pbrt::RGBFilm(filmParameters, pbrt::RGBColorSpace::sRGB);

        // pbrt camera convention: +x right, +y up, +z forward, raster y down.
        // Blackhole convention: planeX=right, planeY=up, z=back and n_LOS
        // points into the scene.  Therefore the rigid camera-to-world columns
        // are (right, -up, -back).
        pbrt::SquareMatrix<4> matrix(
            right.x, -up.x, -back.x, origin.x,
            right.y, -up.y, -back.y, origin.y,
            right.z, -up.z, -back.z, origin.z,
            0, 0, 0, 1);
        pbrt::Transform worldFromCamera(matrix);
        pbrt::AnimatedTransform animated(worldFromCamera, 0, worldFromCamera, 1);
        pbrt::CameraTransform cameraTransform(animated);
        pbrt::CameraBaseParameters cameraParameters;
        cameraParameters.cameraTransform = cameraTransform;
        cameraParameters.film = film;
        cameraParameters.medium = nullptr;
        cameraParameters.shutterOpen = 0;
        cameraParameters.shutterClose = 1;

        // Explicit window makes the pbrt fov horizontal for every aspect:
        // x in [-1,1], y in [-H/W,H/W].  pbrt's default wide-screen window
        // instead interprets the same number as a vertical fov.
        const pbrt::Float yExtent = pbrt::Float(height) / pbrt::Float(width);
        pbrt::Bounds2f screenWindow(pbrt::Point2f(-1, -yExtent),
                                    pbrt::Point2f(1, yExtent));
        pbrt::PerspectiveCamera camera(cameraParameters, fov, screenWindow,
                                       lensRadius, focalDistance);

        std::cout << std::setprecision(17);
        std::cout << "{\"schema\":\"pbrt-camera-probe-v1\",\"floatBytes\":"
                  << sizeof(pbrt::Float)
                  << ",\"width\":" << width
                  << ",\"height\":" << height
                  << ",\"horizontalFovDegrees\":" << fov
                  << ",\"lensRadius\":" << lensRadius
                  << ",\"focalDistance\":" << focalDistance << "}\n";

        std::string label;
        double filmX = 0, filmY = 0;
        double lensU = 0.5, lensV = 0.5;
        while (std::cin >> label >> filmX >> filmY >> lensU >> lensV) {
            pbrt::CameraSample sample;
            sample.pFilm = pbrt::Point2f(filmX, filmY);
            sample.pLens = pbrt::Point2f(lensU, lensV);
            sample.time = 0.5;
            sample.filterWeight = 1;

            pbrt::SampledWavelengths lambdaRay =
                pbrt::SampledWavelengths::SampleVisible(0.5);
            pbrt::SampledWavelengths lambdaDifferential =
                pbrt::SampledWavelengths::SampleVisible(0.5);
            auto generated = camera.GenerateRay(sample, lambdaRay);
            auto differential =
                camera.GenerateRayDifferential(sample, lambdaDifferential);
            if (!generated || !differential)
                throw std::runtime_error("PerspectiveCamera rejected a frozen sample");

            const pbrt::Ray &ray = generated->ray;
            const pbrt::RayDifferential &rd = differential->ray;
            const pbrt::Vector3f localDirection =
                cameraTransform.CameraFromRender(ray.d, ray.time);
            const pbrt::Point3f localOrigin =
                cameraTransform.CameraFromRender(ray.o, ray.time);
            const pbrt::Point3f localDifferentialOrigin =
                cameraTransform.CameraFromRender(rd.o, rd.time);
            const pbrt::Point3f localRxOrigin =
                cameraTransform.CameraFromRender(rd.rxOrigin, rd.time);
            const pbrt::Point3f localRyOrigin =
                cameraTransform.CameraFromRender(rd.ryOrigin, rd.time);
            const pbrt::Vector3f localRx =
                cameraTransform.CameraFromRender(rd.rxDirection, rd.time);
            const pbrt::Vector3f localRy =
                cameraTransform.CameraFromRender(rd.ryDirection, rd.time);

            pbrt::SampledWavelengths lambdaImportance =
                pbrt::SampledWavelengths::SampleVisible(0.5);
            pbrt::Point2f importanceRaster;
            const pbrt::SampledSpectrum importance =
                camera.We(ray, lambdaImportance, &importanceRaster);
            pbrt::Float pdfPosition = 0, pdfDirection = 0;
            camera.PDF_We(ray, &pdfPosition, &pdfDirection);

            std::cout << "{\"label\":\"" << label
                      << "\",\"pFilm\":[" << filmX << ',' << filmY << ']'
                      << ",\"pLens\":[" << lensU << ',' << lensV << ']'
                      << ",\"rayOrigin\":";
            point_json(ray.o);
            std::cout << ",\"cameraOrigin\":";
            point_json(localOrigin);
            std::cout << ",\"rayDirection\":";
            vector_json(ray.d);
            std::cout << ",\"cameraDirection\":";
            vector_json(localDirection);
            std::cout << ",\"differentialOrigin\":";
            point_json(rd.o);
            std::cout << ",\"cameraDifferentialOrigin\":";
            point_json(localDifferentialOrigin);
            std::cout << ",\"differentialDirection\":";
            vector_json(rd.d);
            std::cout << ",\"rxOrigin\":";
            point_json(rd.rxOrigin);
            std::cout << ",\"cameraRxOrigin\":";
            point_json(localRxOrigin);
            std::cout << ",\"rxDirection\":";
            vector_json(rd.rxDirection);
            std::cout << ",\"ryOrigin\":";
            point_json(rd.ryOrigin);
            std::cout << ",\"cameraRyOrigin\":";
            point_json(localRyOrigin);
            std::cout << ",\"ryDirection\":";
            vector_json(rd.ryDirection);
            std::cout << ",\"cameraRxDirection\":";
            vector_json(localRx);
            std::cout << ",\"cameraRyDirection\":";
            vector_json(localRy);
            std::cout << ",\"importance\":" << importance[0]
                      << ",\"importanceRaster\":[" << importanceRaster.x << ','
                      << importanceRaster.y << ']'
                      << ",\"pdfPosition\":" << pdfPosition
                      << ",\"pdfDirection\":" << pdfDirection;
            std::cout << ",\"hasDifferentials\":"
                      << (rd.hasDifferentials ? "true" : "false") << "}\n";
        }

        delete film;
        pbrt::CleanupPBRT();
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "pbrt camera probe error: " << error.what() << '\n';
        return 1;
    }
}
