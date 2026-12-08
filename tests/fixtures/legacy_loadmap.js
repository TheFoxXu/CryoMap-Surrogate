// Published RDE-418D4 and RDK-400B calculator at 44e0cd4. Kept as a numerical test oracle.
function segmentDistance(point, a, b) {
  const dx = b[0] - a[0], dy = b[1] - a[1];
  const length2 = dx * dx + dy * dy;
  const f = length2 === 0 ? 0 : Math.max(0, Math.min(1, ((point[0] - a[0]) * dx +
    (point[1] - a[1]) * dy) / length2));
  return Math.hypot(point[0] - a[0] - f * dx, point[1] - a[1] - f * dy);
}

function inPolygon(point, outline, tolerance) {
  let inside = false;
  for (let i = 1; i < outline.length; i++) {
    const a = outline[i - 1], b = outline[i];
    if (segmentDistance(point, a, b) <= tolerance) return true;
    if ((a[1] > point[1]) !== (b[1] > point[1]) &&
        point[0] < a[0] + (point[1] - a[1]) * (b[0] - a[0]) / (b[1] - a[1])) inside = !inside;
  }
  return inside;
}

function pchip(t, panel) {
  const knots = panel.knot_T_K;
  const next = knots.findIndex(x => x > t);
  const i = next < 0 ? knots.length - 2 : next - 1;
  const h = t - knots[i];
  return panel.local_cubic_coefficients.reduce((value, row) => value * h + row[i], 0);
}

function evaluate(point, panel, single) {
  if (!point.every(Number.isFinite)) {
    return {note: single ? "请输入有效的温度值。" : "请输入两个有效的温度值。"};
  }
  if (single) {
    const [lo, hi] = panel.domain_K;
    if (point[0] < lo || point[0] > hi) return {note: "输入温度超出原厂图谱范围。", warning: true};
    return {loads: [pchip(point[0], panel)], methods: ["PCHIP 插值"],
            note: `图上已标记 T = ${report(point[0])} K。`};
  }
  if (!inPolygon(point, panel.outline_K, panel.geometry_tolerance_K)) {
    return {note: "该工况超出当前机型的原厂图谱范围。", warning: true};
  }
  const methods = [];
  const loads = panel.polynomials.map((model, index) => {
    let best = panel.contour_tolerance_K, original = null;
    for (const curve of panel.source_curves) {
      if (curve.stage !== index + 1) continue;
      for (let i = 1; i < curve.xy.length; i++) {
        const distance = segmentDistance(point, curve.xy[i - 1], curve.xy[i]);
        if (distance <= best) {
          best = distance;
          original = curve.load_W;
        }
      }
    }
    methods.push(original === null
      ? degreeNames[Math.max(...model.powers.map(([i, j]) => i + j))] + "拟合"
      : "原厂曲线");
    if (original !== null) return original;
    const z = point.map((t, axis) => (t - model.center[axis]) / model.scale[axis]);
    return model.powers.reduce((sum, [i, j], term) =>
      sum + model.coefficients[term] * z[0] ** i * z[1] ** j, 0);
  });
  const warning = loads.some((q, i) =>
    q < panel.load_limits_W[i][0] - 1e-8 || q > panel.load_limits_W[i][1] + 1e-8);
  return {loads, methods, warning, note: warning
    ? "工况位于图谱内，拟合值超出原厂标注的负荷范围。"
    : `图上已标记 T₁ = ${report(point[0])} K，T₂ = ${report(point[1])} K。`};
}
