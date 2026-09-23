"""Independent scalar oracles; never import a numerical provider or CIW."""
from fractions import Fraction
import math

from .canonical import canonical
from .declared import _digest, _equal, _hash, _keys, _require, _text
from .geodesic_profiles import POLICIES

FRAME = "transverse-to-gamma, parallel-transported"
FLAT_RTOL = FLAT_ATOL = 1e-10
# Fixed numerical allowance for the bounded native RK4 grid. This is unrelated
# to the caller's heading-linearization tolerance carried by the native record.
TRANSFER_RTOL = TRANSFER_ATOL = 1e-4


def _number(value):
    _require(type(value) in (int, float) and math.isfinite(value), "expected a finite real number, not a boolean")
    _require(type(value) is not int or int(float(value)) == value, "number loses precision in binary64")
    return float(value)


def _vector(value, count):
    _require(isinstance(value, list) and len(value) == count, "wrong vector size")
    return [_number(v) for v in value]


def _near(actual, expected, *, rtol=FLAT_RTOL, atol=FLAT_ATOL):
    _require(math.isclose(_number(actual), expected, rel_tol=rtol, abs_tol=atol), "independent numerical oracle mismatch")


def _pair(value, expected):
    _keys(value, {"re", "im"})
    _near(value["re"], expected.real)
    _near(value["im"], expected.imag)


def _covariance(value):
    _require(isinstance(value, list) and len(value) == 2, "covariance must be 2 by 2")
    matrix = [_vector(row, 2) for row in value]
    _require(matrix[0][1] == matrix[1][0] and matrix[0][0] >= 0 and matrix[1][1] >= 0,
             "declared covariance must be symmetric with nonnegative variances")
    a, b, d = map(Fraction, (matrix[0][0], matrix[0][1], matrix[1][1]))
    _require(a * d >= b * b, "declared covariance must be positive semidefinite")
    return matrix


def source_contract(kind, source):
    fields = {"tau", "winding", "start", "samples"} if kind == "flat-torus-reference" else {
        "arclength", "gaussian_curvature", "units", "initial_perturbation", "starting_covariance", "relative_tolerance"}
    _keys(source, {"schema", "experiment_id", "configuration"} | fields)
    _require(source["schema"] == "ciw." + kind + "-source.v1" and _equal(source["configuration"], POLICIES[kind]),
             "geodesic source must retain its declared geometry and uncertainty policy")
    _text(source["experiment_id"])
    if kind == "flat-torus-reference":
        x, y = _vector(source["tau"], 2)
        _require(abs(x) <= 4 and .125 <= y <= 8, "flat shape exceeds declared bounds")
        _require(all(abs(v) <= 8 for v in _vector(source["start"], 2)), "flat start exceeds declared bounds")
        winding = source["winding"]
        _require(isinstance(winding, list) and len(winding) == 2 and all(type(v) is int and abs(v) <= 16 for v in winding)
                 and any(winding), "invalid integer winding")
        _require(type(source["samples"]) is int and 2 <= source["samples"] <= 128, "invalid flat sample count")
        return
    grid = source["arclength"]
    _require(isinstance(grid, list) and 2 <= len(grid) <= 128, "invalid arclength sample count")
    grid = _vector(grid, len(grid))
    _require(grid[0] == 0 and grid[-1] <= 8 and all(b > a for a, b in zip(grid, grid[1:])), "invalid increasing arclength")
    curvature = _number(source["gaussian_curvature"])
    _require(abs(curvature) <= 1 and all(abs(curvature) * (b - a)**2 <= .01000000000001 for a, b in zip(grid, grid[1:])),
             "curvature or RK4 grid exceeds numerical eligibility")
    _keys(source["units"], {"length", "angle"})
    _require(source["units"]["length"] in {"m", "mm", "normalized_length"} and source["units"]["angle"] == "radian", "unsupported units")
    _require(all(abs(v) <= .1 for v in _vector(source["initial_perturbation"], 2)), "perturbation exceeds declared bounds")
    covariance = source["starting_covariance"]
    _keys(covariance, {"matrix", "basis", "note"})
    _require(covariance["basis"] == "assumed", "starting covariance must remain assumed")
    _text(covariance["note"])
    matrix = _covariance(covariance["matrix"])
    _require(all(abs(value) <= 1 for row in matrix for value in row), "starting covariance exceeds the reference bound")
    _require(0 < _number(source["relative_tolerance"]) <= .01, "invalid heading-linearization tolerance")


def flat_oracle(source, data):
    _keys(data, {"schema", "reference", "trajectory"})
    _require(data["schema"] == "ciw.flat-torus-reference-native.v1", "wrong flat native schema")
    x, y = map(float, source["tau"])
    m, n = source["winding"]
    w1, w2 = complex(1 / math.sqrt(y), 0), complex(x, y) / math.sqrt(y)
    raw_start = complex(*source["start"])
    beta = raw_start.imag / w2.imag
    alpha = (raw_start.real - beta * w2.real) / w1.real
    alpha, beta = alpha % 1, beta % 1
    start = alpha * w1 + beta * w2
    direction = m * w1 + n * w2
    length = math.hypot(direction.real, direction.imag)
    reference = data["reference"]
    _keys(reference, {"schema", "claim_scope", "source_repository", "consumer_repository", "geometry", "geometry_digest", "handoff", "limitations"})
    _require(reference["schema"] == "flat-geodesic-reference-v1" and reference["claim_scope"] == "exact-flat-geodesic-reference"
             and reference["source_repository"] == "giasonpooni/Flat-Torus-Geodesic-Reference"
             and reference["consumer_repository"] == "giasonpooni/Curved-Surface-Geodesic-Sensitivity-Runtime", "flat reference owner or scope changed")
    geometry = reference["geometry"]
    _keys(geometry, {"tau", "omega1", "omega2", "area", "winding", "start", "cover_vector", "length", "unit_tangent", "closed", "gaussian_curvature", "arclength_interval"})
    for key, value in {"tau": complex(x, y), "omega1": w1, "omega2": w2, "start": start,
                       "cover_vector": direction, "unit_tangent": direction / length}.items():
        _pair(geometry[key], value)
    _near(geometry["area"], 1)
    _near(geometry["length"], length)
    _require(_equal(geometry["winding"], source["winding"]) and geometry["closed"] is True,
             "flat winding or closed quotient binding changed")
    _near(geometry["gaussian_curvature"], 0)
    _vector(geometry["arclength_interval"], 2)
    _near(geometry["arclength_interval"][0], 0)
    _near(geometry["arclength_interval"][1], length)
    _require(reference["geometry_digest"] == _hash(canonical(geometry))[7:], "native geometry digest mismatch")
    _require(_equal(reference["handoff"], {"quantity": "declared-curvature-profile", "curvature_model": "constant",
              "gaussian_curvature": 0.0, "arclength_interval": geometry["arclength_interval"]}), "flat handoff changed")
    _require(reference["limitations"] == ["Zero local curvature does not encode quotient edge identifications.",
              "This reference does not propagate Jacobi fields or manufacturing tolerances.",
              "The exact closed-loop claim applies to the declared integer winding."], "flat claim limits changed")
    trajectory = data["trajectory"]
    _keys(trajectory, {"lattice", "winding", "start", "length", "times", "parallelogram_points", "cover_points", "crossings", "closed", "notes"})
    lattice = trajectory["lattice"]
    _keys(lattice, {"shape", "omega1", "omega2"})
    _keys(lattice["shape"], {"x", "y"})
    _near(lattice["shape"]["x"], x)
    _near(lattice["shape"]["y"], y)
    _pair(lattice["omega1"], w1)
    _pair(lattice["omega2"], w2)
    _require(_equal(trajectory["winding"], {"m": m, "n": n}) and trajectory["closed"] is True,
             "trajectory winding or quotient closure changed")
    _pair(trajectory["start"], start)
    _near(trajectory["length"], length)
    count = source["samples"]
    times = _vector(trajectory["times"], count)
    _require(all(isinstance(trajectory[key], list) and len(trajectory[key]) == count for key in ("cover_points", "parallelogram_points")), "trajectory sample count mismatch")
    for i, t in enumerate(times):
        _near(t, i / (count - 1))
        a, b = alpha + m * t, beta + n * t
        _pair(trajectory["cover_points"][i], a * w1 + b * w2)
        # Quotient edge representatives can differ by an ulp at an integer.
        # Retain the native half-open representative and verify its coordinates
        # modulo the declared lattice rather than invent a smooth embedding.
        point = trajectory["parallelogram_points"][i]
        _keys(point, {"re", "im"})
        pb = _number(point["im"]) / w2.imag
        pa = (_number(point["re"]) - pb * w2.real) / w1.real
        _require(-1e-10 <= pa <= 1 + 1e-10 and -1e-10 <= pb <= 1 + 1e-10, "wrapped point is outside the quotient cell")
        _near(a - pa, round(a - pa))
        _near(b - pb, round(b - pb))
    crossings = trajectory["crossings"]
    _require(isinstance(crossings, list) and len(crossings) <= abs(m) + abs(n), "too many quotient crossings")
    expected_times = sorted({(integer - origin) / winding for origin, winding in ((alpha, m), (beta, n)) if winding
                             for integer in range(-17, 18) if 1e-14 < (integer - origin) / winding <= 1 + 1e-14})
    actual_times = []
    for crossing in crossings:
        _keys(crossing, {"parameter", "edge", "incoming", "outgoing", "lattice_step"})
        t = _number(crossing["parameter"])
        actual_times.append(t)
        _pair(crossing["incoming"], (alpha + m * t) * w1 + (beta + n * t) * w2)
        step = crossing["lattice_step"]
        _require(isinstance(step, list) and len(step) == 2 and all(type(v) is int and v in (-1, 0, 1) for v in step), "invalid quotient edge step")
        before = max(t - 1e-12, 0)
        after = min(t + 1e-12, 1)
        expected_step = [math.floor(alpha + m * after) - math.floor(alpha + m * before),
                         math.floor(beta + n * after) - math.floor(beta + n * before)]
        _require(step == expected_step, "quotient crossing direction mismatch")
        name = {(1, 0): "omega1+", (-1, 0): "omega1-", (0, 1): "omega2+", (0, -1): "omega2-", (0, 0): "tangent"}.get(tuple(step), f"corner({step[0]},{step[1]})")
        _require(crossing["edge"] == name, "quotient crossing edge mismatch")
        _pair(crossing["outgoing"], ((alpha + m * after) % 1) * w1 + ((beta + n * after) % 1) * w2)
    _require(len(actual_times) == len(expected_times), "missing quotient crossing")
    for actual, expected in zip(actual_times, expected_times): _near(actual, min(expected, 1))
    _require(trajectory["notes"] == "Path is a straight line in the cover and a broken line in the identified parallelogram. Closure is exact for integer windings.", "trajectory interpretation changed")


def _convergence(value, note):
    expected = {"basis": "not-established: " + note, "note": note, "established": False, "worst": None,
                **{key: None for key in ("order", "refinement", "position", "transfer", "curvature", "focus", "covariance")}}
    _require(_equal(value, expected), "unperformed convergence study was promoted")


def curved_oracle(source, data):
    _keys(data, {"schema", "record", "propagated_covariance", "separation", "heading_change", "determinant"})
    _require(data["schema"] == "ciw.curved-path-transfer-native.v1", "wrong curved native schema")
    record = data["record"]
    _keys(record, {"schema", "contract", "frame", "units", "source_digest", "resolution", "validity", "observation_mode",
                   "domain", "samples", "grid", "covariance", "provenance", "calibration", "path_type", "path_type_basis",
                   "chart", "geometry", "arclength", "gaussian_curvature", "a", "a_rate", "b", "b_rate"})
    grid = list(map(float, source["arclength"]))
    count, curvature = len(grid), float(source["gaussian_curvature"])
    _require(record["schema"] == "path-transfer-record-v2" and record["contract"] == "path-sensitivity-boundary-v1"
             and record["frame"] == FRAME and _equal(record["units"], source["units"])
             and record["domain"] == "constant-curvature" and record["observation_mode"] == "intrinsic-surface-distance"
             and type(record["samples"]) is int and record["samples"] == count and record["path_type"] == "geodesic"
             and record["geometry"] is None and record["chart"] is None, "native geometry, coordinates or observation scope changed")
    _require(record["path_type_basis"] == "declared: K(s) is given as the curvature along a geodesic, which is what makes j'' + K j = 0 the right equation", "geodesic basis changed")
    _require(_equal(record["arclength"], grid) and _equal(record["gaussian_curvature"], [curvature] * count), "curvature/grid differs from declaration")
    description = {"curvature": [curvature], "constant": True, "span": [grid[0], grid[-1]]}
    _require(record["source_digest"] == _digest(description)[:39], "native geometry description digest mismatch")
    covariance = _covariance(source["starting_covariance"]["matrix"])
    expected_covariance = {"declared": True, "matrix": covariance, "frame": FRAME, "units": source["units"],
        "basis": "assumed", "coverage_factor": None, "note": source["starting_covariance"]["note"]}
    _require(_equal(record["covariance"], expected_covariance), "starting covariance, frame, units or assumed status changed")
    _require(_equal(record["provenance"], {"producer": "curved-surface-geodesic-sensitivity-runtime", "producer_version": "0.3.0",
        "upstream": [], "note": "Jacobi transfer from a declared curvature profile", "extra": {}}), "native provenance changed")
    _require(_equal(record["calibration"], {"bound": False, "calibration_ids": [], "registration_id": "", "reconstruction_version": "",
        "instrument_id": "", "note": "no instrument took part in this computation"}), "declared curvature acquired false calibration authority")
    steps = [b - a for a, b in zip(grid, grid[1:])]
    _keys(record["grid"], {"start", "end", "samples", "min_step", "max_step", "uniform"})
    _require(_equal(record["grid"], {"start": grid[0], "end": grid[-1], "samples": count, "min_step": min(steps),
              "max_step": max(steps), "uniform": all(abs(step - steps[0]) <= 1e-12 * abs(steps[0]) for step in steps)}), "native grid summary mismatch")
    resolution = record["resolution"]
    _keys(resolution, {"method", "samples", "max_step", "uniform", "convergence"})
    _require(_equal({k: v for k, v in resolution.items() if k != "convergence"}, {"method": "rk4", "samples": count,
              "max_step": max(steps), "uniform": all(abs(step - steps[0]) <= 1e-8 + 1e-5 * abs(steps[0]) for step in steps)}), "native resolution changed")
    _convergence(resolution["convergence"], "no step-doubling comparison was run")
    columns = {key: _vector(record[key], count) for key in ("a", "a_rate", "b", "b_rate")}
    _require(_equal([record[key][0] for key in ("a", "a_rate", "b", "b_rate")], [1.0, 0.0, 0.0, 1.0]),
             "native transfer initial condition differs from the identity")
    _require(all(isinstance(data[key], list) and len(data[key]) == count for key in ("propagated_covariance", "separation", "heading_change", "determinant")), "derived sample count mismatch")
    perturbation = list(map(float, source["initial_perturbation"]))
    _require(_equal([data["separation"][0], data["heading_change"][0]], perturbation), "initial perturbation binding differs")
    for i, s in enumerate(grid):
        if curvature == 0:
            a, b = 1.0, s
        else:
            rate = math.sqrt(abs(curvature))
            a = math.cos(rate * s) if curvature > 0 else math.cosh(rate * s)
            b = (math.sin(rate * s) if curvature > 0 else math.sinh(rate * s)) / rate
        expected = {"a": a, "b": b, "a_rate": -curvature * b, "b_rate": a}
        for key in expected: _near(columns[key][i], expected[key], rtol=TRANSFER_RTOL, atol=TRANSFER_ATOL)
        phi = [[columns["a"][i], columns["b"][i]], [columns["a_rate"][i], columns["b_rate"][i]]]
        for row, key in zip(phi, ("separation", "heading_change")):
            _near(data[key][i], sum(v * z for v, z in zip(row, perturbation)))
        _near(data["determinant"][i], phi[0][0] * phi[1][1] - phi[1][0] * phi[0][1], rtol=1e-10, atol=1e-8)
        pushed = data["propagated_covariance"][i]
        _require(isinstance(pushed, list) and len(pushed) == 2, "wrong propagated covariance shape")
        for r in range(2):
            _vector(pushed[r], 2)
            for c in range(2):
                # Independent scalar contraction, retaining off-diagonal terms.
                value = sum(phi[r][j] * covariance[j][k] * phi[c][k] for j in range(2) for k in range(2))
                _near(pushed[r][c], value, rtol=1e-9, atol=1e-14)
        _require(pushed[0][0] >= 0 and pushed[1][1] >= 0, "negative propagated variance")
    validity = record["validity"]
    _keys(validity, {"basis", "established", "observation_mode", "relative_tolerance", "tolerance_basis", "max_lateral", "max_heading",
        "directions", "probe_magnitudes", "pointwise_error", "route_error", "probe_limited", "probe_limited_directions", "fits",
        "reference", "reference_method", "reference_samples", "reference_digest", "convergence", "note"})
    tolerance = float(source["relative_tolerance"])
    _near(validity["max_heading"], math.sqrt(24 * tolerance) / max(abs(v) for v in columns["a"]))
    expected_validity = {"basis": "closed-form: relative error is cn_K(s)^2 eps^2 / 24", "established": True,
        "observation_mode": "intrinsic-surface-distance", "relative_tolerance": tolerance,
        "tolerance_basis": "declared by the caller of as_transfer_record", "max_lateral": None, "directions": ["heading"],
        "probe_magnitudes": [], "pointwise_error": tolerance, "route_error": None, "probe_limited": False,
        "probe_limited_directions": [], "fits": [], "reference": "closed-form", "reference_method": "", "reference_samples": None,
        "reference_digest": "", "note": "the heading column only. The lateral column has its own coefficient and is not bounded by this, which is why the direction is named rather than assumed"}
    _require(_equal({k: v for k, v in validity.items() if k not in {"max_heading", "convergence"}}, expected_validity), "heading-only validity was relabelled or widened")
    _convergence(validity["convergence"], "no step-doubling comparison was run on the validity probe")
