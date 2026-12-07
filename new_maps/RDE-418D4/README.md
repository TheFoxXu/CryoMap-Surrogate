# RDE-418D4 归档

双级冷头，使用 SHI 2019-12 图谱中的 50 Hz 和 60 Hz 工况。压缩机为 F-50，氦气管路长 20 m。每个频率保留 5 条一级功率线和 6 条二级功率线，默认模型为按级拟合的二元二次式。

| 分类 | 50 Hz | 60 Hz |
| --- | --- | --- |
| 原厂数据 | [原厂 PDF](data/raw/RDE-418D4_Capacity_Map-2.pdf) | [标定配置和 SHA-256](configs/calibration.yaml) |
| 数字化取点 | [中心线](data/interim/50hz/centerlines.csv) · [原图叠加](outputs/figures/50hz/digitization_overlay.png) | [中心线](data/interim/60hz/centerlines.csv) · [原图叠加](outputs/figures/60hz/digitization_overlay.png) |
| 拟合输入 | [分级沿线样本与交点](data/processed/50hz) | [分级沿线样本与交点](data/processed/60hz) |
| 拟合结果 | [系数及有效域](outputs/models/capacity_map_50hz.json) · [拟合等负荷线坐标](outputs/figures/50hz/additional_contours.csv) | [系数及有效域](outputs/models/capacity_map_60hz.json) · [拟合等负荷线坐标](outputs/figures/60hz/additional_contours.csv) |
| 误差与覆盖率 | [逐折、逐点、重建及共同覆盖](outputs/metrics/50hz) | [逐折、逐点、重建及共同覆盖](outputs/metrics/60hz) |
| 数字化和稳定性检查 | [标定与物理检查](outputs/qa/50hz) | [标定与物理检查](outputs/qa/60hz) |

[图谱静态图](outputs/figures/loadmap.png) · [单机交互图](loadmap.html) · [留出误差图 PNG](outputs/figures/contour_holdout_errors.png) · [PDF](outputs/figures/contour_holdout_errors.pdf) · [SVG](outputs/figures/contour_holdout_errors.svg)

留出误差图沿用 RDK-408S 的画法，比较一阶和二阶回归在同一批留出等负荷线上的表现。每条线取 401 个测试点。图中点为沿线平均残差，误差棒为沿线总体标准差，灰色带标出最低和最高负荷线。

[正算和反解样例](outputs/metrics/solver_examples.json) · [运行清单](outputs/run_records/run_manifest.json) · [计算说明与命令](../README.md#正算反解与复算)
