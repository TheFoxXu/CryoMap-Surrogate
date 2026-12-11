# RDK-408S

2 级制冷机 · 50 Hz 和 60 Hz

默认模型使用一级三次回归，二级二次回归。

| 资料 | 文件 |
| --- | --- |
| 原始数据 | [原厂 PDF](data/raw/capacity_map.pdf) · [来源与标定](configs/calibration.yaml) |
| PDF 取点结果 | [50 Hz](#50-hz) · [60 Hz](#60-hz) |
| 沿线拟合取点 | [50 Hz](../../docs/fit_samples/RDK-408S.md#50-hz) · [60 Hz](../../docs/fit_samples/RDK-408S.md#60-hz) |
| 数字化 | [原厂曲线坐标](data/interim/source_curves.csv) · [拟合样本](data/processed/fit_samples.csv) · [交点](data/processed/intersections.csv) |
| 拟合 | [50 Hz 模型](outputs/models/capacity_map_50hz.json) · [60 Hz 模型](outputs/models/capacity_map_60hz.json) · [拟合图](outputs/figures/loadmap.png) |
| 误差 | [重建](outputs/metrics/reconstruction.csv) · [留出汇总](outputs/metrics/holdout_summary.csv) · [逐点预测](outputs/metrics/heldout_predictions.csv.gz) · [误差图](outputs/figures/holdout_errors.png) |
| 求解 | [正算、反解与回算](outputs/metrics/solver_examples.json) · [离线交互图](outputs/figures/loadmap.html) |
| 核验 | [数字化与模型检查](outputs/qa/checks.json) · [运行清单](outputs/run_records/manifest.json) |

[统一字段和复算入口](../README.md) · [完整研究与扩展图件](../../)

## 原厂 PDF 取点结果

### 50 Hz

|   一级负荷 (W) |   二级负荷 (W) |   一级温度 (K) |   二级温度 (K) |
|-----------:|-----------:|-----------:|-----------:|
|          0 |          0 |     24.599 |      7.792 |
|          0 |          4 |     25.410 |      9.572 |
|          0 |          8 |     27.033 |     11.759 |
|          0 |         20 |     30.632 |     20.693 |
|         40 |          0 |     38.057 |      7.520 |
|         40 |          4 |     41.004 |      9.022 |
|         40 |          8 |     43.555 |     10.008 |
|         40 |         20 |     48.886 |     19.748 |
|         60 |          0 |     53.438 |      6.850 |
|         60 |          4 |     57.119 |      8.102 |
|         60 |          8 |     62.104 |      9.488 |
|         60 |         20 |     67.878 |     18.897 |
|         80 |          0 |     75.666 |      6.657 |
|         80 |          4 |     83.516 |      7.561 |
|         80 |          8 |     89.461 |      9.466 |
|         80 |         20 |     93.089 |     19.095 |

[下载 CSV](data/processed/pdf_points_50hz.csv)

### 60 Hz

|   一级负荷 (W) |   二级负荷 (W) |   一级温度 (K) |   二级温度 (K) |
|-----------:|-----------:|-----------:|-----------:|
|          0 |          0 |     23.273 |      7.263 |
|          0 |          4 |     24.719 |      9.357 |
|          0 |          8 |     26.763 |     10.730 |
|          0 |         20 |     28.087 |     20.693 |
|         40 |          0 |     37.777 |      7.263 |
|         40 |          4 |     39.039 |      8.695 |
|         40 |          8 |     41.041 |     10.706 |
|         40 |         20 |     45.351 |     18.000 |
|         60 |          0 |     50.916 |      7.035 |
|         60 |          4 |     53.003 |      8.567 |
|         60 |          8 |     54.869 |     10.730 |
|         60 |         20 |     62.664 |     18.818 |
|         80 |          0 |     68.430 |      7.263 |
|         80 |          4 |     71.921 |      8.803 |
|         80 |          8 |     77.813 |     10.558 |
|         80 |         20 |     80.518 |     19.606 |

[下载 CSV](data/processed/pdf_points_60hz.csv)
