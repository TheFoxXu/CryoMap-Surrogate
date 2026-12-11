# RDE-418D4

2 级制冷机 · 50 Hz 和 60 Hz

默认模型使用一级二次回归，二级二次回归。

| 资料 | 文件 |
| --- | --- |
| 原始数据 | [原厂 PDF](data/raw/capacity_map.pdf) · [来源与标定](configs/calibration.yaml) |
| PDF 取点结果 | [50 Hz](data/processed/pdf_points_50hz.csv) · [60 Hz](data/processed/pdf_points_60hz.csv) |
| 数字化 | [原厂曲线坐标](data/interim/source_curves.csv) · [拟合样本](data/processed/fit_samples.csv) · [交点](data/processed/intersections.csv) |
| 拟合 | [50 Hz 模型](outputs/models/capacity_map_50hz.json) · [60 Hz 模型](outputs/models/capacity_map_60hz.json) · [拟合图](outputs/figures/loadmap.png) |
| 误差 | [重建](outputs/metrics/reconstruction.csv) · [留出汇总](outputs/metrics/holdout_summary.csv) · [逐点预测](outputs/metrics/heldout_predictions.csv.gz) · [误差图](outputs/figures/holdout_errors.png) |
| 求解 | [正算、反解与回算](outputs/metrics/solver_examples.json) · [离线交互图](outputs/figures/loadmap.html) |
| 核验 | [数字化与模型检查](outputs/qa/checks.json) · [运行清单](outputs/run_records/manifest.json) |

[统一字段和复算入口](../README.md) · [完整研究与扩展图件](../../new_maps/RDE-418D4/)
