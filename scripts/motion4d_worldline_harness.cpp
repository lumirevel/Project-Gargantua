#include <metric/m4dMetric.h>
#include <metric/m4dMetricDatabase.h>
#include <motion/m4dFermiWalker.h>
#include <motion/m4dGeodesicRK4.h>

#include <algorithm>
#include <cfloat>
#include <cmath>
#include <cstdlib>
#include <iomanip>
#include <iostream>
#include <memory>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>

namespace {

struct CircularWorldline {
    double radius;
    double theta;
    double phi0;
    double uTime;
    double uPhi;
};

m4d::vec4 xTau(double tau, void* opaque)
{
    const auto* worldline = static_cast<CircularWorldline*>(opaque);
    return m4d::vec4(
        worldline->uTime * tau,
        worldline->radius,
        worldline->theta,
        worldline->phi0 + worldline->uPhi * tau);
}

m4d::vec4 uTau(double, void* opaque)
{
    const auto* worldline = static_cast<CircularWorldline*>(opaque);
    return m4d::vec4(worldline->uTime, 0.0, 0.0, worldline->uPhi);
}

std::vector<double> parseTimes(const std::string& csv)
{
    std::vector<double> times;
    std::stringstream stream(csv);
    std::string token;
    while (std::getline(stream, token, ',')) {
        if (!token.empty()) {
            times.push_back(std::stod(token));
        }
    }
    if (times.empty()) {
        throw std::runtime_error("proper-time list is empty");
    }
    for (std::size_t i = 0; i < times.size(); ++i) {
        if (!std::isfinite(times[i]) || times[i] < 0.0 || (i > 0 && times[i] < times[i - 1])) {
            throw std::runtime_error("proper times must be finite, nonnegative, and sorted");
        }
    }
    return times;
}

double product(m4d::Metric* metric, const m4d::vec4& pos, const m4d::vec4& left, const m4d::vec4& right)
{
    double result = 0.0;
    if (!metric->calcProduct(pos, left, right, result, true)) {
        throw std::runtime_error("Motion4D metric product failed");
    }
    return result;
}

m4d::vec4 normalizedSpatial(
    m4d::Metric* metric,
    const m4d::vec4& pos,
    const m4d::vec4& seed,
    const m4d::vec4& velocity)
{
    const double projection = product(metric, pos, seed, velocity);
    const m4d::vec4 spatial = seed + projection * velocity;
    const double normSquared = product(metric, pos, spatial, spatial);
    if (!(normSquared > 0.0) || !std::isfinite(normSquared)) {
        throw std::runtime_error("initial spatial axis is not normalizable");
    }
    return spatial / std::sqrt(normSquared);
}

void emitVector(const m4d::vec4& vector)
{
    for (int mu = 0; mu < 4; ++mu) {
        std::cout << '\t' << vector[mu];
    }
}

void emitSample(
    const std::string& mode,
    double spin,
    double radius,
    double omega,
    double step,
    double mutation,
    double tau,
    m4d::Metric* metric,
    const m4d::vec4& pos,
    const m4d::vec4& velocity,
    const m4d::vec4& acceleration,
    const m4d::vec4& right,
    const m4d::vec4& up,
    const m4d::vec4& back,
    const m4d::vec4& lockedRight,
    const m4d::vec4& lockedBack)
{
    const m4d::vec4 basis[] = {velocity, right, up, back};
    double gramMaximum = 0.0;
    for (int i = 0; i < 4; ++i) {
        for (int j = 0; j < 4; ++j) {
            const double expected = i == j ? (i == 0 ? -1.0 : 1.0) : 0.0;
            gramMaximum = std::max(
                gramMaximum,
                std::abs(product(metric, pos, basis[i], basis[j]) - expected));
        }
    }

    std::cout << mode << '\t' << spin << '\t' << radius << '\t' << omega << '\t'
              << step << '\t' << mutation << '\t' << tau;
    emitVector(pos);
    emitVector(velocity);
    emitVector(acceleration);
    emitVector(right);
    emitVector(up);
    emitVector(back);
    std::cout << '\t' << gramMaximum
              << '\t' << product(metric, pos, back, lockedBack)
              << '\t' << product(metric, pos, back, lockedRight)
              << '\n';
}

} // namespace

int main(int argc, char** argv)
{
    try {
        if (argc != 8) {
            std::cerr << "usage: motion4d_worldline_harness <parallel|fermi-walker> <spin> <radius-M> "
                         "<coordinate-omega-M^-1> <max-step-M> <proper-times-csv> <initial-yaw-mutation-rad>\n";
            return 2;
        }

        const std::string mode = argv[1];
        const double spin = std::stod(argv[2]);
        const double radius = std::stod(argv[3]);
        const double omega = std::stod(argv[4]);
        const double maxStep = std::stod(argv[5]);
        const std::vector<double> times = parseTimes(argv[6]);
        const double mutation = std::stod(argv[7]);
        if ((mode != "parallel" && mode != "fermi-walker") || !std::isfinite(spin)
            || std::abs(spin) >= 1.0 || !std::isfinite(radius) || radius <= 0.0 || !std::isfinite(omega)
            || !std::isfinite(maxStep) || maxStep <= 0.0 || !std::isfinite(mutation)) {
            throw std::runtime_error("invalid harness argument");
        }

        m4d::MetricDatabase database;
        std::unique_ptr<m4d::Metric> metric(database.getMetric(spin == 0.0 ? "Schwarzschild" : "KerrBL"));
        if (!metric) {
            throw std::runtime_error("Motion4D metric database returned null");
        }
        if (!metric->setParam("mass", 1.0)) {
            throw std::runtime_error("Motion4D rejected mass=1");
        }
        if (spin != 0.0 && !metric->setParam("angmom", spin)) {
            throw std::runtime_error("Motion4D rejected signed Kerr angular momentum");
        }

        const m4d::vec4 initialPosition(0.0, radius, M_PI_2, 0.0);
        metric->calculateMetric(initialPosition);
        const double gtt = metric->getMetricCoeff(0, 0);
        const double gtphi = metric->getMetricCoeff(0, 3);
        const double gphiphi = metric->getMetricCoeff(3, 3);
        const double normalization = -(gtt + 2.0 * omega * gtphi + omega * omega * gphiphi);
        if (!(normalization > 0.0) || !std::isfinite(normalization)) {
            throw std::runtime_error("requested circular tangent is not timelike");
        }
        const double uTime = 1.0 / std::sqrt(normalization);
        const m4d::vec4 initialVelocity(uTime, 0.0, 0.0, omega * uTime);
        const m4d::vec4 initialRight = normalizedSpatial(
            metric.get(), initialPosition, m4d::vec4(0.0, 0.0, 0.0, 1.0), initialVelocity);
        const double grr = metric->getMetricCoeff(1, 1);
        const double gthetaTheta = metric->getMetricCoeff(2, 2);
        const m4d::vec4 initialUp(0.0, 0.0, -1.0 / std::sqrt(gthetaTheta), 0.0);
        const m4d::vec4 initialBack(0.0, 1.0 / std::sqrt(grr), 0.0, 0.0);

        const m4d::vec4 right = std::cos(mutation) * initialRight + std::sin(mutation) * initialBack;
        const m4d::vec4 back = -std::sin(mutation) * initialRight + std::cos(mutation) * initialBack;

        std::cout << std::scientific << std::setprecision(17);
        std::cout << "mode\tspin\tradiusM\tomegaCoordinate\tmaxStepM\tmutationRad\tproperTimeM"
                     "\tx0\tx1\tx2\tx3\tu0\tu1\tu2\tu3"
                     "\ta0\ta1\ta2\ta3"
                     "\tright0\tright1\tright2\tright3"
                     "\tup0\tup1\tup2\tup3"
                     "\tback0\tback1\tback2\tback3\tgramMaxAbs"
                     "\tbackDotLockedBack\tbackDotLockedRight\n";

        double currentTau = 0.0;
        if (mode == "parallel") {
            m4d::GeodesicRK4 transport(metric.get(), m4d::enum_geodesic_timelike);
            transport.setBoundingBox(
                m4d::vec4(-DBL_MAX, -DBL_MAX, -DBL_MAX, -DBL_MAX),
                m4d::vec4(DBL_MAX, DBL_MAX, DBL_MAX, DBL_MAX));
            if (transport.setInitialPosition(initialPosition)) {
                throw std::runtime_error("initial event meets Motion4D break condition");
            }
            if (!transport.setInitialDirection(initialVelocity)) {
                throw std::runtime_error("Motion4D rejected normalized initial four-velocity");
            }
            transport.setInitialTetrad(initialVelocity, right, initialUp, back);
            for (double target : times) {
                while (currentTau < target) {
                    const double h = std::min(maxStep, target - currentTau);
                    if (h <= std::max(1.0e-15, 1.0e-15 * target)) {
                        currentTau = target;
                        break;
                    }
                    transport.setAffineParamStep(h);
                    int status = 0;
                    if (!transport.nextStepPar(status)) {
                        throw std::runtime_error("Motion4D parallel step failed");
                    }
                    currentTau += h;
                }
                emitSample(
                    mode, spin, radius, omega, maxStep, mutation, target, metric.get(),
                    transport.getPosition(), transport.getDirection(), m4d::vec4(), transport.getE(1),
                    transport.getE(2), transport.getE(3), initialRight, initialBack);
            }
        } else {
            CircularWorldline worldline {radius, M_PI_2, 0.0, uTime, omega * uTime};
            m4d::FermiWalker transport(metric.get());
            transport.setCalcWithWorldline(true);
            transport.set_x_tau(xTau);
            transport.set_u_tau(uTau);
            transport.set_params(&worldline);
            if (transport.setInitialPosition(initialPosition)) {
                throw std::runtime_error("initial event meets Motion4D break condition");
            }
            if (!transport.setInitialDirection(initialVelocity)) {
                throw std::runtime_error("Motion4D rejected normalized initial four-velocity");
            }
            transport.setInitialTetrad(initialVelocity, right, initialUp, back);
            if (!transport.initWorldline(0.0)) {
                throw std::runtime_error("Motion4D worldline initialization failed");
            }
            for (double target : times) {
                while (currentTau < target) {
                    const double h = std::min(maxStep, target - currentTau);
                    if (h <= std::max(1.0e-15, 1.0e-15 * target)) {
                        currentTau = target;
                        break;
                    }
                    transport.setAffineParamStep(h);
                    const m4d::enum_break_condition status = transport.nextStepWL();
                    if (status != m4d::enum_break_none) {
                        throw std::runtime_error("Motion4D Fermi-Walker step failed");
                    }
                    currentTau += h;
                }
                if (!transport.updateWorldline(target)) {
                    throw std::runtime_error("Motion4D worldline update failed");
                }
                m4d::vec4 acceleration;
                if (!transport.get_a_tau(target, acceleration)) {
                    throw std::runtime_error("Motion4D acceleration evaluation failed");
                }
                emitSample(
                    mode, spin, radius, omega, maxStep, mutation, target, metric.get(),
                    transport.getPosition(), transport.getDirection(), acceleration, transport.getE(1),
                    transport.getE(2), transport.getE(3), initialRight, initialBack);
            }
        }
        return 0;
    } catch (const std::exception& error) {
        std::cerr << "motion4d_worldline_harness: " << error.what() << '\n';
        return 3;
    }
}
