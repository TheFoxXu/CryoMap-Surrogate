# RDK-400B 与 RDE-418D4 Capacity Map

两机的图谱均来自 SHI Cryogenics Group，配置为 F-50 压缩机和 20 m 氦气管路。每张 PDF 第 1 页均包含 50 Hz 和 60 Hz 两个工况。取点、模型比较和求解沿用[项目 workflow](../docs/cryocooler_workflow.md)。下文的误差来自原图内的留出检验。实机验收阈值和独立稳态测点待提供。

三机型合并页可切换查看 RDK-408S、RDK-400B 和 RDE-418D4 的 50 Hz 和 60 Hz 工况。五台机组分别选择频率，双级机分别选择[插值法或拟合法](../docs/limitations.md#低温侧域外估算预览)，切换时保留已输入的温度，只重算对应机组并更新温区合计。RDK-408S 沿用原交互页的一级三次式和二级二次式，另外两台沿用下文模型。从项目根目录运行 `.venv/bin/python new_maps/build_maps.py` 即可复算合并页及两机型工作文件。[打开 50/60 Hz 三机型离线 Loadmap](../outputs/figures/combined_loadmap_50hz.html)

汇总表按机组编号输入温度。#1 和 #3 使用 RDE-418D4 图谱，#2 使用 RDK-400B 图谱，#4 和 #5 使用 RDK-408S 图谱。同型号的机组独立记录温度和冷量。#2 为单级机组，只填一级温度。点击表头编号可在上方查看相应工况点。

两个机型目录都沿用 RDK-408S 的归档顺序。原厂 PDF 在 `data/raw`，数字化中心线或标记在 `data/interim`，实际拟合输入在 `data/processed`。模型、误差、静态图、检查结果及运行清单分别放在 `outputs/models`、`outputs/metrics`、`outputs/figures`、`outputs/qa` 和 `outputs/run_records`。进入机型目录可通过索引直接查看对应文件。[RDK-400B 归档](RDK-400B/README.md) · [RDE-418D4 归档](RDE-418D4/README.md)

| 机型与原图 | 查询和制图 | 取点检查 |
| --- | --- | --- |
| RDK-400B 单级 · [SHI 2019-08 PDF](RDK-400B/data/raw/RDK-400B_Capacity_Map.pdf) | [交互图](RDK-400B/loadmap.html) · [静态图](RDK-400B/outputs/figures/loadmap.png) | [叠加图](RDK-400B/outputs/figures/digitization_overlay.png) |
| RDE-418D4 双级 · [SHI 2019-12 PDF](RDE-418D4/data/raw/RDE-418D4_Capacity_Map-2.pdf) | [交互图](RDE-418D4/loadmap.html) · [静态图](RDE-418D4/outputs/figures/loadmap.png) | [50 Hz 叠加](RDE-418D4/outputs/figures/50hz/digitization_overlay.png) · [60 Hz 叠加](RDE-418D4/outputs/figures/60hz/digitization_overlay.png) |

## RDK-400B 单级图

默认方法为 `pdf_segments`。50 Hz 使用 115 条原厂线段，60 Hz 使用 116 条。查询 50 Hz、30 K 时，竖直查询线与 PDF 路径 124 相交，读出 **49.658 W**。同温度下，八点 PCHIP 对照值为 46.986 W。

| 情况 | 取值和来源 |
| --- | --- |
| 落在普通线段 | 按两端坐标在该段内线性读数，来源为 `manufacturer_curve`。 |
| 同温度多值 | 优先取该温度全部竖线的功率范围中值。若只有斜线重叠，取交点功率范围中值。来源为 `segment_midpoint`。 |
| 线段之间有空隙 | 在空隙两侧最近的端点间直线补读，标为 `segment_gap`。例如 50 Hz 的 73.5 K。 |
| 图谱两端 | 采用最冷、最热标记的温度和标注负荷，标为 `manufacturer_marker`。端点与线段之间也按空隙处理。60 Hz 末段略超 220 W，输出以 220 W 为上限，标为 `marker_limit`，原始值保留。 |

反查温度时用水平线与同一批线段求交。竖线上的多个功率会对应同一温度，正算回读可能产生非零 `residual_W`。研究命令行限于标记范围，运行图谱和 Python 正算另保留[低温归零规则](../docs/limitations.md)。

### 标记点模型对照

每个频率从 PDF 矢量路径提取 8 个原厂标记中心。取中心横坐标作为温度，将中心纵坐标与最近的 20 W 网格值对照，取该网格值作为建模标签。中心读数另列为 `marker_Q_W`，与所用标签的最大差值约为 0.56 W（50 Hz）和 2.06 W（60 Hz）。图上原始曲线的矢量线段另存，保留标记覆盖处的断段和近低温端的折线形状。复画误差按这些源线段上的等参数点计算。

分别比较线性回归、二次回归、线性插值和 PCHIP。每次留出一个原厂标记并重拟合，用原厂细线段评估候选模型的重建误差。PCHIP 使用相邻标记之间的单调分段三次式，在两个频率都有最低的内部留出 RMSE，且在全图标记范围内保持单调，可以由功率反算温度。

| 工况 | 模型温度范围（K） | 功率范围（W） | 重建 RMSE（W） | 内部留点 RMSE / 最大误差（W） | 内部覆盖 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 50 Hz | 20.638–105.907 | 0–180 | 2.06 | 2.07 / 3.52 | 6/6 |
| 60 Hz | 19.738–107.321 | 0–220 | 4.27 | 3.83 / 5.21 | 6/6 |

每个频率的两次端点留出都超出训练温区，实际插值规则的覆盖率为 0%。另行允许外推做压力测试时，PCHIP 端点 RMSE 分别为 38.21 W 和 27.60 W。这些误差只评价标记点模型，不能作为直读误差。

[对照拟合输入 50 Hz](RDK-400B/data/processed/fit_points_50hz.csv) · [对照拟合输入 60 Hz](RDK-400B/data/processed/fit_points_60hz.csv) · [PCHIP 内部留点误差图](RDK-400B/outputs/figures/holdout_errors.png)

[标记 50 Hz](RDK-400B/data/interim/markers_50hz.csv) · [标记 60 Hz](RDK-400B/data/interim/markers_60hz.csv) · [原图线段 50 Hz](RDK-400B/data/interim/segments_50hz.csv) · [原图线段 60 Hz](RDK-400B/data/interim/segments_60hz.csv) · [数字化核验](RDK-400B/outputs/qa/digitization_qa.json) · [逐点留出](RDK-400B/outputs/metrics/marker_holdout.csv) · [验证汇总](RDK-400B/outputs/metrics/cv_summary.csv) · [重建指标](RDK-400B/outputs/metrics/reconstruction.csv)

[PCHIP 参数 50 Hz](RDK-400B/outputs/models/capacity_map_50hz.json) · [PCHIP 参数 60 Hz](RDK-400B/outputs/models/capacity_map_60hz.json) · [求解样例](RDK-400B/outputs/metrics/solver_examples.json) · [标定配置](RDK-400B/configs/calibration.yaml) · [复算记录](RDK-400B/outputs/run_records/run_manifest.json)

## RDE-418D4 双级图

两个面板均有 5 条一级功率线（0、20、40、60、80 W）和 6 条二级功率线。二级最低三条依次为 0、1.8、5 W（50 Hz）和 0、2、5 W（60 Hz），再往上为 10、15、20 W。中心线每条按归一化等弧长取 50 个拟合点。有限宽度的矢量线以中心线相交为先，距离不超过 0.317 PDF 点时才记录近距离交点。50 Hz 的一级 0 W 与二级 15 W 线端相差约 0.395 PDF 点，这一对未计入交点。两频率分别得到 29、30 个交点。

选用两级二次回归作为默认连续模型。交点插值在共同覆盖的内部测试点上误差一般更低，但留出极值线后边界覆盖为 0%。较高阶的多项式能改善部分内部和重建误差，可能明显放大缺失极值线时的误差，部分拟合出现本级导数为负的区域。默认二次式的标准化设计矩阵秩均为 6，完整拟合条件数为 4.70–6.00，最差留出折约 7.69。每条线从 50 点增至 200 点时，一级预测最大变动约为 0.29 W，二级不超过 0.06 W。

| 工况 | 级别 | 重建 RMSE（W） | 内部整线留出 RMSE / 最大误差（W） | 边界整线留出 RMSE / 最大误差（W） |
| --- | --- | ---: | ---: | ---: |
| 50 Hz | 一级 | 2.83 | 3.26 / 9.81 | 11.14 / 21.43 |
| 50 Hz | 二级 | 0.77 | 1.20 / 3.79 | 1.88 / 6.06 |
| 60 Hz | 一级 | 2.91 | 3.78 / 9.24 | 17.55 / 33.22 |
| 60 Hz | 二级 | 0.43 | 0.64 / 1.86 | 1.01 / 3.28 |

表内二次式在全部留出的原图采样点上都可求值。每条测试线取 401 个点，边界误差反映移除最低或最高负荷线后的外推。实际部署用原厂边界围成的多边形检查温度，几何容差为 0.001 K。交互页另用 0.10 K 距离判断是否优先读取本级原厂线的标签，约为该图半线宽对应的一个坐标轴温差量级。多边形边缘若出现负功率或超出图示范围，结果会提示。60 Hz 的低负荷边缘对二次式反求尤其敏感，域内网格的缩放 Jacobian 条件数第 95 百分位约 6.27，最大约 2090。

[一阶和二阶整线留出误差图](RDE-418D4/outputs/figures/contour_holdout_errors.png)。各点为平均残差，误差棒为该线 401 个样本残差的总体标准差。

| 资料 | 50 Hz | 60 Hz |
| --- | --- | --- |
| 原厂中心线与交点 | [中心线](RDE-418D4/data/interim/50hz/centerlines.csv) · [交点](RDE-418D4/data/processed/50hz/intersections.csv) · [数字化核验](RDE-418D4/outputs/qa/50hz/digitization_qa.json) | [中心线](RDE-418D4/data/interim/60hz/centerlines.csv) · [交点](RDE-418D4/data/processed/60hz/intersections.csv) · [数字化核验](RDE-418D4/outputs/qa/60hz/digitization_qa.json) |
| 拟合输入与模型 | [一级样本](RDE-418D4/data/processed/50hz/stage1_contours.csv) · [二级样本](RDE-418D4/data/processed/50hz/stage2_contours.csv) · [系数和域](RDE-418D4/outputs/models/capacity_map_50hz.json) | [一级样本](RDE-418D4/data/processed/60hz/stage1_contours.csv) · [二级样本](RDE-418D4/data/processed/60hz/stage2_contours.csv) · [系数和域](RDE-418D4/outputs/models/capacity_map_60hz.json) |
| 模型验证 | [重建](RDE-418D4/outputs/metrics/50hz/reconstruction.csv) · [留出汇总](RDE-418D4/outputs/metrics/50hz/cv_summary.csv) · [共同覆盖](RDE-418D4/outputs/metrics/50hz/cv_common_support.csv) · [物理检查](RDE-418D4/outputs/qa/50hz/physics_audit.json) | [重建](RDE-418D4/outputs/metrics/60hz/reconstruction.csv) · [留出汇总](RDE-418D4/outputs/metrics/60hz/cv_summary.csv) · [共同覆盖](RDE-418D4/outputs/metrics/60hz/cv_common_support.csv) · [物理检查](RDE-418D4/outputs/qa/60hz/physics_audit.json) |

每个频率的 `outputs/metrics` 子目录另附逐折验证、逐点预测（CSV.gz）、残差均值与标准差及取样密度对比。模型生成的中间等负荷线坐标见 `outputs/figures`。模型系数 JSON 中，`physical_coefficients` 与 `powers` 一一对应，指数对 `[i, j]` 对应以 K 为单位的 `T1_K**i * T2_K**j`。[求解样例](RDE-418D4/outputs/metrics/solver_examples.json) · [标定配置](RDE-418D4/configs/calibration.yaml) · [复算记录](RDE-418D4/outputs/run_records/run_manifest.json)

## 正算、反解与复算

两个 HTML 都内嵌绘图库及图谱数据，打开后可独立查询温度对应的功率。反解用命令行。双级命令行的正算与反解均使用二次式，便于正反算自洽。反解返回域内根、功率残差及缩放 Jacobian 条件数。原图范围内的目标功率组合有时也找不到可用的二次式域内根。

从项目根目录运行，依赖沿用现有项目环境。

```sh
.venv/bin/python new_maps/simulate.py RDK-400B --frequency 50 --temperatures 50
.venv/bin/python new_maps/simulate.py RDK-400B --frequency 60 --loads 100
.venv/bin/python new_maps/simulate.py RDE-418D4 --frequency 50 --temperatures 65 12
.venv/bin/python new_maps/simulate.py RDE-418D4 --frequency 60 --loads 50 8
.venv/bin/python new_maps/build_maps.py
.venv/bin/python -m pytest
```

已在干净目录用新建 Python 3.11 环境和仓库冻结依赖复算。两机型的原厂 PDF 校验和、拟合输入、模型系数、留出误差和正反算样例均已核对。取样密度表的拟合耗时随运行环境变化。
