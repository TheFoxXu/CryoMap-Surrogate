"""Build the Chinese research report directly from pipeline results."""
import numpy as np
import pandas as pd


def md_table(frame: pd.DataFrame) -> str:
    return frame.to_markdown(index=False, floatfmt=".5g", disable_numparse=False)


def equation(stage: int, poly) -> str:
    terms = dict(zip(map(tuple, poly.powers), poly.physical_coefficients()))
    order = [(0, 0), (1, 0), (0, 1), (2, 0), (0, 2), (1, 1)]
    variables = ["", "T1", "T2", "T1^2", "T2^2", "T1*T2"]
    expression = f"Q{stage} = {terms[0, 0]:.12g}"
    for power, var in zip(order[1:], variables[1:]):
        if power not in terms:
            continue
        coefficient = terms[power]
        symbol = "+" if coefficient >= 0 else "-"
        expression += f" {symbol} {abs(coefficient):.12g}*{var}"
    return expression


def linear_fit_report(config: dict, results: dict, tables: dict, bars: pd.DataFrame) -> str:
    """Record matched model errors and the meaning of the contour error bars."""
    keys = ["frequency_Hz", "stage", "model"]
    fits = tables["reconstruction"].query('strategy == "contours" and model in ["poly1", "poly2"]')
    folds = tables["contour_cv"].query('strategy == "contours" and model in ["poly1", "poly2"]')
    summary = fits.set_index(keys)[["RMSE_W"]].rename(columns={"RMSE_W": "重建"})
    summary = summary.join(folds.pivot(index=keys, columns="split", values="RMSE_W"))
    summary = summary.rename(columns={"boundary": "边界留出", "interior": "内部留出"}).reset_index()
    summary["model"] = summary.model.map({"poly1": "一阶", "poly2": "二阶"})
    summary = summary.rename(columns={"frequency_Hz": "频率（Hz）", "stage": "级别", "model": "模型"})
    worst = bars.query('model == "poly1"').sort_values("RMSE_W", ascending=False).iloc[0]
    paired = bars.pivot(index=["frequency_Hz", "stage", "held_load_W"], columns="model", values="RMSE_W").dropna()
    n_lower = int((paired.poly2 < paired.poly1).sum())
    n_sites = int(bars.n_test.iloc[0])
    sections = [
        "# 一阶线性拟合与误差棒分析",
        "## 模型与比较口径",
        f"用普通最小二乘拟合 Q = c₀ + c₁T1 + c₂T2。两种频率、两个级别独立估计，"
        f"每条等负荷线取 {config['samples_per_contour']} 点。一阶与二阶使用相同的训练点及整条曲线留出划分。"
        "下式温度用 K，制冷功率用 W。",
    ]
    for frequency, item in results.items():
        linear = item["poly1"]
        sections += [f"**{frequency} Hz**", "```text\n" + equation(1, linear.first) + "\n"
                     + equation(2, linear.second) + "\n```"]
    sections += [
        "## 每条留出曲线的误差棒",
        f"每次留出一条完整曲线，在该线上均匀取 {n_sites} 个评估点。图中圆点或菱形为各点残差的平均值"
        "（预测负荷减标注负荷），半棒长为残差的总体标准差（ddof=0），单位 W。"
        "灰底对应各级别的最低和最高标注负荷。曲线上各点属于同一条数字化曲线，"
        "误差棒描述沿线波动，实验测量不确定度和置信区间需另行估计。",
        "![一阶与二阶留线误差棒](../figures/16_linear_fit_errorbars.png)",
        "[图件 PDF](../figures/16_linear_fit_errorbars.pdf) · "
        "[逐曲线误差棒数据](../metrics/linear_fit_errorbars.csv) · "
        "[留出点预测](../metrics/heldout_predictions.csv)",
        "## RMSE 对比（W）",
        md_table(summary[["频率（Hz）", "级别", "模型", "重建", "内部留出", "边界留出"]]),
        f"二阶在 {len(paired)} 条配对评估曲线中的 {n_lower} 条上取得较低 RMSE。"
        f"一阶误差最大的折出现在 {int(worst.frequency_Hz)} Hz、第 {int(worst.stage)} 级、"
        f"标注负荷 {worst.held_load_W:g} W，RMSE 为 {worst.RMSE_W:.3f} W。"
        f"该折平均残差为 {worst.bias_W:+.3f} W，标准差为 {worst.residual_sd_W:.3f} W。"
        "棒较短时仍可能有明显的偏差。RMSE 的平方等于平均残差的平方加残差方差。",
    ]
    return "\n\n".join(sections) + "\n"


def research_report(config: dict, results: dict, tables: dict) -> str:
    full = tables["reconstruction"]
    cv = tables["contour_cv"]
    quad = full.query("model == 'poly2' and strategy == 'contours'")
    i_cv = cv.query("model == 'poly2' and strategy == 'contours' and split == 'interior'")
    n_lines = sum(len(item["qa"]["contours"]) for item in results.values())
    n_nodes = sum(item["node_count"] for item in results.values())
    n_samples = sum(sum(item["sample_count"].values()) for item in results.values())
    sections = [
        "# RDK-408S 双级低温制冷机性能图谱数字化与代理模型",
        "## English abstract",
        f"The manufacturer's RDK-408S capacity maps were digitized from vector paths at 50 and 60 Hz. "
        f"Extraction recovered {n_lines} load contours and {n_nodes} paired intersections. "
        f"Equal-arc-length sampling yielded {n_samples} correlated chart samples. "
        f"Quadratic contour-trained surrogates gave reconstruction RMSEs of "
        f"{quad.query('stage == 1').RMSE_W.min():.3f}–{quad.query('stage == 1').RMSE_W.max():.3f} W "
        f"for stage 1 and {quad.query('stage == 2').RMSE_W.min():.3f}–"
        f"{quad.query('stage == 2').RMSE_W.max():.3f} W for stage 2. "
        f"Whole-contour interior holdouts gave "
        f"{i_cv.query('stage == 1').RMSE_W.min():.3f}–{i_cv.query('stage == 1').RMSE_W.max():.3f} W "
        f"and {i_cv.query('stage == 2').RMSE_W.min():.3f}–"
        f"{i_cv.query('stage == 2').RMSE_W.max():.3f} W, respectively. Wider boundary errors "
        "and negative low-load predictions constrain use of the quadratic baseline. "
        "The forward solver applies a chart-domain check. Bounded multistart inversion reports "
        "admissible roots, residuals and Jacobian conditioning. Validation measures chart reconstruction.",
        "## 1. 研究目标与标定条件",
        "从 SHI 的稳态性能图构建双输出连续映射，求解任意域内温度对应的制冷功率，以及给定热负荷下的平衡温度。"
        "两种供电频率独立建模。图中两种频率均使用 F-50 压缩机和 6 m（20 ft）氦气管线，"
        "图版注明 RoHS、©SHI Cryogenics Group 1/21，并说明图谱仅供参考。"
        "PDF 未提供原始测量点、重复测量、实验误差、温度瞬态或压缩机电功率。",
        "## 2. PDF 数字化与数据集",
        "原厂下载件和用户提供的 PDF 具有相同 SHA-256。第 1 页包含两张图，无栅格图像，"
        "包含 112 个矢量绘制记录。蓝色实线的 RGB 约为 (0.220, 0.493, 0.757)，其线宽约为 0.65 pt。"
        "依据原厂标注人工核对曲线级别及负荷，将各频率下五个蓝色描边路径拆成四条外边界和四条内部曲线。"
        "一级负荷为 0、40、60、80 W，二级负荷为 0、4、8、20 W。黑色网格、文字标记及填充路径不进入数据集。",
        "使用画框两端和中间矢量网格线线性标定各轴。对三次 Bézier 段逐段求值，保留线段，"
        "以分辨率加倍检查分段离散误差。交点优先使用中心线实交点，对距离小于半个笔划的近接点用中点，"
        "并合并直径小于半线宽的接头交点簇。端点附近的笔划几何差异及其处理方式保存在交点表。",
        f"沿原厂曲线在各坐标轴量程归一化后的二维空间做等弧长采样，默认每线 {config['samples_per_contour']} 点。"
        "一级表只含一级标签，二级表只含二级标签。交点表含两个标签。厂家印刷负荷是标定信息，"
        "曲线上坐标与交点是图谱的数字化读数，代理模型的输出另存为预测值。密集采样提供曲线形状，"
        "有效独立实验样本量无法从 PDF 推断。",
    ]
    summary_rows = []
    for freq, item in results.items():
        qa = item["qa"]
        xlo, ylo, xhi, yhi = qa["bounds_K"]
        summary_rows.append({
            "频率 (Hz)": freq, "画框 T1 (K)": f"{qa['plot_limits_K'][0][0]}–{qa['plot_limits_K'][0][1]}",
            "曲线": len(qa["contours"]), "交点": item["node_count"],
            "一级样本": item["sample_count"][1], "二级样本": item["sample_count"][2],
            "域包围盒 T1 (K)": f"{xlo:.3f}–{xhi:.3f}", "域包围盒 T2 (K)": f"{ylo:.3f}–{yhi:.3f}",
            "最大刻度残差 (pt)": max(qa["axis_tick_max_residual_pt"]),
            "细分收敛差 (pt)": max(c["subdivision_hausdorff_pt"] for c in qa["contours"]),
            "最大接头差异 (pt)": qa["maximum_intersection_join_gap_pt"],
        })
    sections += [
        md_table(pd.DataFrame(summary_rows)),
        "两图的二级轴画框均为 6–22 K。表中包围盒用于定位，实际区域为图 15 的不规则蓝色多边形。"
        "刻度残差反映格线自洽性，细分收敛差为两级近似的 Hausdorff 距离，二者均用于检查几何实现。"
        "50 Hz 使用 11 个中心线交点和 5 个近接连接，60 Hz 分别为 10、5，"
        "另有一处 0.04451 pt 的接头簇（一级 0 W 与二级 4 W）。"
        "图 02 将原始渲染与拟合前的路径、采样及交点对照显示。",
        "下载、路径序号、分段索引、刻度和对照图可由项目重建。"
        "核对路径与标签请运行 [校准查看器](../../scripts/inspect_calibration.py)。",
        "## 3. 回归与插值",
        "对每个级别先按各自训练样本的均值和标准差标准化 T1/T2。"
        "PolynomialFeatures 构造总次数不超过 d 的项，LinearRegression 以最小二乘拟合，"
        "并用 SVD 核查列秩及条件数。对二次项按二项式展开恢复物理单位。"
        "比较 1–5 阶全曲线拟合及交点拟合的二次模型。"
        "对交点坐标按量程缩放后，分别以 Delaunay 线性、Clough–Tocher 和薄板 RBF 作温度空间插值，"
        "三种方法统一限制在交点凸包内，发布接口额外要求进入原厂多边形。"
        "原图的温度节点不构成规则矩形格。",
        "### 二次方程",
        "T1、T2 输入 K，Q1、Q2 输出 W。模型包同时保存标准化表示及完整物理单位系数。"
        "常数项单位 W，一次项 W/K，二次及混合项 W/K²。",
    ]
    for freq, item in results.items():
        pair = item["poly2"]
        sections.extend([f"**{freq} Hz**",
                         "```text\n" + equation(1, pair.first) + "\n" + equation(2, pair.second) + "\n```"])

    columns = ["frequency_Hz", "stage", "model", "strategy", "coverage",
               "R2", "MAE_W", "RMSE_W", "max_abs_W", "bias_W"]
    sections += [
        "## 4. 原图重建与整线留出",
        "对每条原厂曲线用 401 个统一等弧长站位评分。重建评分考察已见曲线，"
        "表中插值误差只按可覆盖的站位计算。覆盖率差异使原始 RMSE 不能直接作为同域排名，"
        "相同域上的对比见 [共同覆盖评分](../metrics/matched_reconstruction_support.csv)。"
        "Bias 定义为预测减参考，零负荷进入绝对误差统计。单曲线的参考负荷恒定，因而 R² 无定义。"
        "图 06 中若某一级别的黑色虚线缺失，表示该值在掩膜后的网格上未形成等值线。",
        md_table(full[columns]),
        "在每个频率和级别的四条线中分别留出一条，"
        "训练策略 A 删除测试线全部交点，策略 B 删除测试线全部采样点，使用相同的测试站位。"
        "内部/边界按测试负荷是否为该级别的两个端值划分。"
        "即使留出的是内部负荷，个别测试温度仍可能在训练交点凸包外，已计入 coverage。"
        "聚合表按两个留出曲线的站位合并后计算，coverage 为零时误差缺失。"
        "每个折的矩阵秩、条件数和评分参见 [逐曲线明细](../metrics/contour_folds.csv)。",
        md_table(cv[["split", *columns]]),
        "全曲线二次拟合降低了四个组合的已见曲线重建 RMSE，以及其中三个组合的内部留出 RMSE。"
        "60 Hz 二级的交点二次拟合在内外边界留出均更低。多项式在边界留出处可产生远大于拟合残差的误差。"
        "四、五阶在原图重建分数上有优势，但留出失稳及负或近零的 Jacobian 行列式限制其实际用途。"
        "内部留出每一级/频率仅有两条可测曲线，排序对选中的负荷区间敏感。",
        "## 5. 采样密度与数值稳定性",
        "每线改变采样数，始终在相同 401 站位评价。二次拟合的计时为单线程 7 次拟合的中位数，"
        "包含标准化、列秩检查和回归，随硬件和负载变化。各项物理系数相对于最高密度的差见"
        " [密度完整表](../metrics/sampling_density.csv)。",
        md_table(tables["sampling_density"][[
            "frequency_Hz", "stage", "n_per_contour", "RMSE_W", "cv_interior_RMSE_W",
            "cv_boundary_RMSE_W", "max_prediction_delta_vs_max_density_W", "condition",
            "fit_ms_median_7_runs",
        ]]),
    ]
    density = tables["sampling_density"]
    if 50 in config["density_sweep"]:
        d50 = density.query("n_per_contour == 50")
        dmax = density[density.n_per_contour == max(config["density_sweep"])]
        differences = (d50.cv_interior_RMSE_W.to_numpy() - dmax.cv_interior_RMSE_W.to_numpy())
        sections.append(
            f"每线 50 点时，相对最高密度模型的最大逐点重建功率差为 "
            f"{d50.query('stage == 1').max_prediction_delta_vs_max_density_W.max():.4g} W（一级）和 "
            f"{d50.query('stage == 2').max_prediction_delta_vs_max_density_W.max():.4g} W（二级）。"
            f"内部留出 RMSE 的最大变化为 {np.max(np.abs(differences)):.4g} W。"
            "这些变化相对于整线留出的误差较小，50 点适合作为本图谱的默认采样密度。")
    sections += [
        "## 6. 数字化不确定度",
        f"执行 {config['monte_carlo_draws']} 次固定种子的 Monte Carlo。"
        f"每次独立扰动画框两角的 x/y 坐标，均匀范围 ±{config['axis_systematic_pt']:g} pt，"
        "同次扰动对两级共享。为模拟选择笔划中心的位置差，在每条曲线的六个归一化弧长站位"
        "抽取 ±半线宽的法向位移，对中间点线性插值。"
        "300 dpi 的显示像素间距为 0.24 pt，原始提取使用矢量坐标。"
        "这些扰动是关于图谱读数的假设，没有用厂家测量统计校准。"
        "位移按各图轴比例换算，单独半线宽对应 50 Hz 最大约 0.097 K/0.037 K、"
        "60 Hz 最大约 0.085 K/0.037 K 的 T1/T2 投影。"
        "同一线内误差相关，区间为假设下的 5–95 百分位。",
        md_table(tables["mc_example_predictions"].query("T1_K == 55 and T2_K == 12")),
        "完整的[物理单位系数抽样](../metrics/mc_physical_coefficients.csv)和"
        "[交点预测区间](../metrics/mc_example_predictions.csv)可用于复核带入式结果。"
        "图谱残差和留线误差另外报告。缺少实测误差模型，无法推断实际设备功率的置信区间。",
        "## 7. 原厂区域内的物理合理性",
        f"将每个图谱的温度包围盒离散为 {config['domain_grid']}×{config['domain_grid']} 网格，"
        "统计多边形内网格点。四个偏导按解析式计算，见图 13。"
        "用交点网格相邻四个角的平均边差估算每个负荷单元中心的 dT/dQ，"
        "再用线性求解得到参考 dQ/dT，供比较局部符号。"
        "交叉导数随位置变化，大小受到拟合及交点差分分辨率限制。条件数同时按 W/K 原单位和"
        "各轴的温度跨度及标注负荷跨度归一化计算，后者用于求解警告。",
    ]
    for freq, item in results.items():
        stat = item["physics"]["poly2"]
        signs = item["trends"].groupby(["stage", "axis"]).same_sign.sum()
        sections.append(
            f"**{freq} Hz**。二次模型的 dQ1/dT1 为 {stat['derivative_min_W_per_K'][0][0]:.3f} 至 "
            f"{stat['derivative_max_W_per_K'][0][0]:.3f} W/K，dQ2/dT2 为 "
            f"{stat['derivative_min_W_per_K'][1][1]:.3f} 至 {stat['derivative_max_W_per_K'][1][1]:.3f} W/K。"
            f"dQ1/dT2 为 {stat['derivative_min_W_per_K'][0][1]:.3f} 至 "
            f"{stat['derivative_max_W_per_K'][0][1]:.3f} W/K，dQ2/dT1 为 "
            f"{stat['derivative_min_W_per_K'][1][0]:.3f} 至 "
            f"{stat['derivative_max_W_per_K'][1][0]:.3f} W/K。"
            f"各偏导与图谱单元中心参考符号一致的数量（按 J11、J12、J21、J22 排列）为 "
            f"{', '.join(map(str, signs.to_list()))}，每项共 9 个。"
            f"det J 范围为 {stat['determinant_min']:.4g} 至 {stat['determinant_max']:.4g} W²/K²，"
            f"原单位条件数 95 百分位/最大值为 {stat['condition_p50_p95_max'][1]:.3g}/"
            f"{stat['condition_p50_p95_max'][2]:.3g}。域内 {stat['grid_n']} 个网格点中，"
            f"一级/二级负值点数为 {stat['negative_count'][0]}/{stat['negative_count'][1]}，"
            f"最小预测为 {stat['load_min_W'][0]:.3f}/{stat['load_min_W'][1]:.3f} W。")
    sections += [
        "二次模型的自身导数和行列式在所测网格点为正，两个交叉项均可变号。一级温度升高"
        "对二级制冷量的影响依工况变化，部分区段的符号和幅值受图谱局部斜率及二次近似影响。"
        "四、五阶的自身导数在部分区域反号，显示振荡或局部极值风险。"
        "Delaunay 线性插值在所测覆盖网格中没有负值，60 Hz 边界存在秩退化或极病态的三角形。"
        "Clough–Tocher 与 RBF 可在节点之间产生超调。各模型的网格范围和诊断见"
        " [50 Hz](../metrics/physical_audit_50hz.json) 与 [60 Hz](../metrics/physical_audit_60hz.json)。"
        "网格诊断无法证明整个连续域上的全局单射。",
        "## 8. 求解实例",
        "正向先判断原厂多边形，散点插值另要求位于其训练凸包内。"
        f"多边形几何容差为 {config['geometry_tolerance_K']:g} K。模型保留负功率及超标注范围的值并返回警告。"
        "反向从原始交点及域内网格多初值执行有界最小二乘，"
        "只接收在原厂形状内且两个功率残差绝对值均不大于 1e-6 W 的收敛解。"
        "若有多个解，返回候选清单，若无解，保留最佳数值尝试及状态。"
        "多初值搜索有有限覆盖，Jacobian 条件数较大时局部反演对功率偏差更敏感。",
    ]
    for freq, item in results.items():
        example = item["examples"]
        forward, inv, roundtrip = (example[key] for key in ("forward", "inverse", "roundtrip"))
        tx, ty = example["manufacturer_Q60W_Q8W_T1_T2_K"]
        corners = [f"({int(c['Q1_W'])}, {int(c['Q2_W'])})"
                   for c in example["corner_load_requests"] if not c["converged"]]
        inverse_summary = (f"二次反解为 ({inv['T1_K']:.4f}, {inv['T2_K']:.4f}) K，"
                           f"原单位条件数 {inv['jacobian_condition']:.3g}，"
                           f"最大功率残差 {max(map(abs, inv['residual_W'])):.3g} W。"
                           if inv["T1_K"] is not None else f"反解状态为 `{inv['status']}`。")
        sections.append(
            f"**{freq} Hz**。输入 (55, 12) K，得 ({forward['Q1_W']:.4f}, {forward['Q2_W']:.4f}) W，"
            f"模型往返求解返回状态 `{roundtrip['status']}`，"
            f"搜得 {len(roundtrip['solutions'])} 个域内解。输入 (60, 8) W 时，原图交点位于 "
            f"({tx:.4f}, {ty:.4f}) K，{inverse_summary}"
            f"四个标注角点中未搜得二次域内精确根的请求为 {', '.join(corners) or '无'}。"
            f"详见[求解记录](../metrics/solver_examples_{freq}hz.json)。")
    sections += [
        "## 9. 基准模型与适用范围",
        "推荐以整曲线二次模型作通用平滑基准。它提供显式方程及解析 Jacobian，两个频率的二级内部留出误差"
        "较低，在区域网格内的自身导数和 det J 均保持正。50 Hz 一级三次的内部留出误差更低，"
        "但两频率和两级总体上二次的跨负荷稳定性更均衡。"
        "当需求是在交点凸包内还原厂家节点与获得非负功率时，可使用 LinearND 正向模型并检查 60 Hz 边缘的反演风险。"
        "低负荷边缘、二级 8–20 W 的宽间隔以及图谱外的工况需要独立实测或更细标定。"
        "两个模型的适用配置都是图示的单个 RDK-408S 双级冷头，避免迁移到一台压缩机驱动两个独立冷头的系统。",
        "## 10. 后续机器学习研究",
        "优先采集独立稳态负荷扫点、重复测量及环境/压缩机状态。用新增点验证温度反解与负荷预测，"
        "特别覆盖零负荷边缘和二级 8–20 W 区间。可通过统一 Surrogate 接口引入 GPR、SVR、"
        "随机森林、RBF 神经网络、MLP 或物理约束模型。四条负荷线支撑的交叉验证样本有限，"
        "应继续按整线分组，指标同时报告覆盖、拟合误差、导数符号及反解稳定性。"
        "对于稳态数字孪生，建议进一步研究带原图多边形和局部单调约束的网格插值。",
        "## 11. 参考文献与图件",
        "1. SHI Cryogenics Group. RDK-408S Cold Head Capacity Map (50/60 Hz), 1/21. "
        "[原厂 PDF](https://shicryogenics.com/wp-content/uploads/2021/02/RDK-408S_RoHS_Capacity_Map.pdf)",
        "2. Qiu C. et al. Multi-objective optimization of cooling capacity and input power of precooled JT cryocooler working at liquid helium temperature. "
        "International Journal of Refrigeration 173, 18–28 (2025). [期刊论文](https://doi.org/10.1016/j.ijrefrig.2025.01.035)",
        "已核对论文书目信息和可访问摘要/片段，未核验全文中的预冷机拟合公式与系数。"
        "模型形式按项目任务给出的二元二次式实施，所有系数由 RDK-408S 原图重新拟合。",
        "[原图](../figures/01_manufacturer_capacity_map.pdf) · "
        "[50 Hz 曲线叠加](../figures/50hz/02_digitization_overlay.pdf) · "
        "[60 Hz 曲线叠加](../figures/60hz/02_digitization_overlay.pdf) · "
        "[50 Hz 英文图件目录](../figures/50hz) · [60 Hz 英文图件目录](../figures/60hz)",
    ]
    return "\n\n".join(sections) + "\n"
