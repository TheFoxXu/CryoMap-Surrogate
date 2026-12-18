/* Loadmap forward calculations. Keep field names and thresholds aligned with cryocooler.operating. */
"use strict";

const FLEET_LEVELS = [
  {level: "30 K", stage: 0, units: ["1", "2", "3", "4", "5"]},
  {level: "10 K", stage: 1, units: ["4", "5"]},
  {level: "3.2 K", stage: 1, units: ["1", "3"]},
];

function calculateFleetLevelTotals(loadsByUnit) {
  return FLEET_LEVELS.map(group => {
    const loads = group.units.map(unit => loadsByUnit[unit]?.[group.stage]);
    const missing = group.units.filter((_, index) => !Number.isFinite(loads[index]));
    return {missing, total_W: missing.length ? null : loads.reduce((total, load) => total + load, 0)};
  });
}

function nearestOnPath(point, path, scales = [1, 1]) {
  let best = {distance: Infinity, point: null};
  for (let i = 1; i < path.length; i++) {
    const a = path[i - 1], b = path[i];
    const dx = (b[0] - a[0]) / scales[0], dy = (b[1] - a[1]) / scales[1];
    const px = (point[0] - a[0]) / scales[0], py = (point[1] - a[1]) / scales[1];
    const length2 = dx * dx + dy * dy;
    const t = length2 ? Math.max(0, Math.min(1, (px * dx + py * dy) / length2)) : 0;
    const distance = Math.hypot(px - t * dx, py - t * dy);
    if (distance < best.distance) {
      best = {distance, point: [a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1])]};
    }
  }
  return best;
}

function insideOutline([x, y], outline) {
  let inside = false;
  for (let i = 1; i < outline.length; i++) {
    const a = outline[i - 1], b = outline[i];
    if ((a[1] > y) !== (b[1] > y) &&
        x < a[0] + (y - a[1]) * (b[0] - a[0]) / (b[1] - a[1])) inside = !inside;
  }
  return inside;
}

function smoothstep(value) {
  const t = Math.min(1, Math.max(0, value));
  return t * t * (3 - 2 * t);
}

function boundaryAt(point, path, i) {
  const axis = 1 - i;
  const next = path.findIndex(p => p[axis] > point[axis]);
  if (next === 0) return path[0][i];
  if (next < 0) return path.at(-1)[i];
  const a = path[next - 1], b = path[next];
  const fraction = (point[axis] - a[axis]) / (b[axis] - a[axis]);
  return a[i] + fraction * (b[i] - a[i]);
}

function marginsAt(point, edges) {
  return edges.map((path, i) => point[i] - boundaryAt(point, path, i));
}

function interpolate(t, low, high) {
  const fraction = Math.min(1, (t - low.t) / (high.t - low.t));
  return {low, high, fraction, load: low.q + fraction * (high.q - low.q)};
}

// Hold the other stage temperature fixed. Only intersect real PDF segments,
// including contours whose points run in descending temperature order.
function interpolateChart(point, panel, i) {
  const axis = 1 - i;
  let low, high;
  const curves = panel.source_curves.filter(c => c.stage === i + 1).sort((a, b) => a.load_W - b.load_W);
  for (const [index, curve] of curves.entries()) {
    for (let j = 1; j < curve.xy.length; j++) {
      const a = curve.xy[j - 1], b = curve.xy[j];
      if (a[axis] === b[axis]) continue;
      const r = (point[axis] - a[axis]) / (b[axis] - a[axis]);
      if (r < 0 || r > 1) continue;
      const t = a[i] + r * (b[i] - a[i]);
      const hit = {t, q: curve.load_W, index};
      if (t < point[i] && (!low || t > low.t)) low = hit;
      if (t > point[i] && (!high || t < high.t)) high = hit;
    }
  }
  if (low && high && high.index === low.index + 1) return interpolate(point[i], low, high);
  return null;
}

function estimateNeighbor(point, band, margin, i) {
  if (margin <= 1e-9) return [0, "zeroed", null];
  let low = {t: point[i] - margin, q: 0};
  for (const edge of [band, band.upper]) {
    if (!edge) break;
    const high = {t: boundaryAt(point, edge.line, i), q: edge.load_W};
    if (high.t <= low.t) return [null, "neighbor_unavailable", "invalid_neighbor_order"];
    if (point[i] <= high.t + 1e-9) {
      const span = interpolate(point[i], low, high);
      return [span.load, "neighbor_estimate", null, span];
    }
    low = high;
  }
  return [null, "neighbor_unavailable", "above_neighbor_band"];
}

function rawLoads(point, panel) {
  return panel.polynomials.map(model => {
    const z = point.map((t, axis) => (t - model.center[axis]) / model.scale[axis]);
    return model.powers.reduce((sum, [i, j], term) =>
      sum + model.coefficients[term] * z[0] ** i * z[1] ** j, 0);
  });
}

// Differentiate the standardized fit only where it supplies the reported load.
function ownSlope(point, model, axis) {
  const z = point.map((t, i) => (t - model.center[i]) / model.scale[i]);
  return model.powers.reduce((sum, powers, k) => {
    const n = powers[axis];
    if (!n) return sum;
    return sum + model.coefficients[k] * n * z[axis] ** (n - 1) * z[1 - axis] ** powers[1 - axis];
  }, 0) / model.scale[axis];
}

function readChart(point, panel, raw) {
  const sources = [];
  const loads = raw.map((q, i) => {
    let best = panel.contour_tolerance_K;
    let original = null;
    for (const curve of panel.source_curves) {
      if (curve.stage !== i + 1) continue;
      const {distance} = nearestOnPath(point, curve.xy);
      if (distance <= best) {
        best = distance;
        original = curve.load_W;
      }
    }
    sources.push(original === null ? "in_domain_fit" : "manufacturer_curve");
    return original ?? q;
  });
  return {loads, sources};
}

// Match read_single_curve: use PDF strokes first, joining only uncovered intervals.
function readSingleCurve(panel, t) {
  const [lo, hi] = panel.domain_K;
  const [qMin, qMax] = panel.load_limits_W;
  if (t === lo || t === hi) return [t === lo ? qMin : qMax, "manufacturer_marker"];
  let lower = [lo, qMin], upper = [hi, qMax];
  const hits = [], vertical = [];
  for (const [a, b] of panel.raw_segments) {
    if (a[0] <= t && t <= b[0]) {
      if (a[0] === b[0]) vertical.push(a[1], b[1]);
      else hits.push(a[1] + (t - a[0]) / (b[0] - a[0]) * (b[1] - a[1]));
    } else if (lower[0] <= b[0] && b[0] < t && b[1] > lower[1]) lower = b;
    else if (t < a[0] && a[0] <= upper[0] && a[1] < upper[1]) upper = a;
  }
  if (vertical.length) return [(Math.min(...vertical) + Math.max(...vertical)) / 2, "segment_midpoint"];
  const q = hits.length ? (Math.min(...hits) + Math.max(...hits)) / 2
    : lower[1] + (t - lower[0]) / (upper[0] - lower[0]) * (upper[1] - lower[1]);
  if (q > qMax) return [q, "marker_limit"];
  return [q, hits.length > 1 ? "segment_midpoint" : hits.length ? "manufacturer_curve" : "segment_gap"];
}

function calculateOperatingLoad(point, panel, machine, frequency, method) {
  const single = Boolean(panel.knot_T_K);
  const result = {
    machine, frequency_Hz: Number(frequency), T1_K: point[0], T2_K: point[1] ?? null,
    Q1_raw_W: null, Q2_raw_W: null, Q1_W: null, Q2_W: null, region: null,
    status: "outside_calibration_domain", in_calibration_domain: false, extrapolated: false,
    clipped: single ? [false] : [false, false], sources: single ? [null] : [null, null], warnings: [],
  };
  if (!point.every(Number.isFinite)) return {...result, status: "invalid_temperature"};
  const cold = panel.low_temperature;
  if (single) {
    const [t] = point;
    const [lo, hi] = panel.domain_K;
    if (lo <= t && t <= hi) {
      const [q, source] = readSingleCurve(panel, t);
      return {...result, Q1_raw_W: q, Q1_W: Math.min(q, panel.load_limits_W[1]), status: "ok", in_calibration_domain: true,
        sources: [source], clipped: [source === "marker_limit"]};
    }
    if (cold && 0 < t && t < lo && lo - t <= cold.offsets_K[0]) {
      return {...result, Q1_W: 0, status: "low_temperature_zero", clipped: [true], sources: ["zeroed"]};
    }
    return result;
  }

  const edge = nearestOnPath(point, panel.outline_K);
  const tolerance = panel.geometry_tolerance_K;
  const inside = edge.distance <= tolerance || insideOutline(point, panel.outline_K);
  let raw, loads, sources;
  if (inside) {
    raw = rawLoads(point, panel);
    ({loads, sources} = readChart(point, panel, raw));
    Object.assign(result, {status: "ok", in_calibration_domain: true});
    if (method === "interpolate") {
      result.spans = sources.map((source, i) => {
        if (source === "manufacturer_curve") return null;
        const span = interpolateChart(point, panel, i);
        loads[i] = span?.load ?? null;
        sources[i] = span ? "chart_interpolation" : "neighbor_unavailable";
        if (!span) result.warnings.push(`Q${i + 1}_missing_contours`);
        return span;
      });
    }
  } else {
    if (!cold || point.some(t => t <= 0)) return result;
    const margins = marginsAt(point, cold.cold);
    const [first, second] = margins.map(m => m < -1e-9);
    if (!(first || second) || marginsAt(point, cold.warm).some(m => m > 1e-9) ||
        nearestOnPath(point, panel.outline_K, cold.offsets_K).distance > 1 + 1e-12) return result;
    const region = first && second ? "C" : first ? "A" : "B";
    raw = rawLoads(point, panel);
    Object.assign(result, {region, status: "extrapolated", extrapolated: true});
    raw.forEach((q, i) => {
      const margin = margins[i];
      if ((margin < -1e-9 && q > 1e-8) || (margin > 1e-9 && q < -1e-8) ||
          (Math.abs(margin) <= 1e-9 && Math.abs(q) > 1e-8)) {
        result.warnings.push(`Q${i + 1}_boundary_model_conflict`);
      }
    });
    // Explicit viewer choices override the historical Python-compatible default.
    const bands = cold.neighbor_bands ?? cold.interpolation_bands;
    if (method === "interpolate" || (!method && cold.neighbor_bands)) {
      const stages = bands.map((band, i) => estimateNeighbor(point, band, margins[i], i));
      stages.forEach(([, , warning], i) => {
        if (warning) result.warnings.push(`Q${i + 1}_${warning}`);
      });
      if (method) result.spans = stages.map(stage => stage[3] ?? null);
      return {...result, Q1_raw_W: raw[0], Q2_raw_W: raw[1], Q1_W: stages[0][0], Q2_W: stages[1][0],
        clipped: stages.map(([, source]) => source === "zeroed"), sources: stages.map(([, source]) => source)};
    }
    if (method === "fit") {
      raw.forEach((q, i) => {
        if (q < 0) result.warnings.push(`Q${i + 1}_negative_fit`);
        if (margins[i] > 1e-9 && q > panel.load_limits_W[i][1]) result.warnings.push(`Q${i + 1}_outside_chart_load`);
      });
      const clipped = raw.map((q, i) => q < 0 || margins[i] <= 1e-9);
      clipped.forEach((zero, i) => {
        if (!zero && ownSlope(point, panel.polynomials[i], i) < -1e-8) result.warnings.push(`Q${i + 1}_negative_slope`);
      });
      return {...result, Q1_raw_W: raw[0], Q2_raw_W: raw[1], clipped,
        Q1_W: clipped[0] ? 0 : raw[0], Q2_W: clipped[1] ? 0 : raw[1],
        sources: clipped.map(zero => zero ? "zeroed" : "outside_fit")};
    }
    const depth = edge.distance - tolerance;
    const width = cold.transition_K;
    let boundary = [0, 0];
    if (depth < width && region !== "C") {
      const anchor = edge.point.map((t, i) => t + (point[i] - t) * tolerance / edge.distance);
      boundary = readChart(anchor, panel, rawLoads(anchor, panel)).loads;
    }
    loads = raw.map((q, i) => {
      const margin = margins[i];
      if (margin <= 1e-9) return 0;
      const weight = smoothstep(depth / width);
      const fit = Math.max(0, q) * smoothstep(margin / width);
      const anchor = Math.max(0, boundary[i]) * smoothstep(margin / Math.min(width, depth));
      return (1 - weight) * anchor + weight * fit;
    });
    boundary.forEach((q, i) => {
      if (margins[i] > 1e-9 && q < -1e-8) result.warnings.push(`Q${i + 1}_negative_legacy_edge`);
    });
    const clipped = loads.map(q => q === 0);
    sources = clipped.map(zero => zero ? "zeroed" : "outside_estimate");
    result.clipped = clipped;
  }
  loads.forEach((q, i) => {
    if (sources[i] === "in_domain_fit" && ownSlope(point, panel.polynomials[i], i) < -1e-8) {
      result.warnings.push(`Q${i + 1}_negative_slope`);
    }
    const [lo, hi] = panel.load_limits_W[i];
    if (q < lo - 1e-8 || q > hi + 1e-8) result.warnings.push(`Q${i + 1}_outside_chart_load`);
  });
  return {...result, Q1_W: loads[0], Q2_W: loads[1], Q1_raw_W: raw[0], Q2_raw_W: raw[1], sources};
}

if (typeof module !== "undefined") module.exports = {calculateOperatingLoad, calculateFleetLevelTotals};
