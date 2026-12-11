# RDK-400B

1 级制冷机 · 50 Hz 和 60 Hz

默认模型使用一级PCHIP。

| 资料 | 文件 |
| --- | --- |
| 原始数据 | [原厂 PDF](data/raw/capacity_map.pdf) · [来源与标定](configs/calibration.yaml) |
| PDF 取点结果 | [50 Hz](#50-hz) · [60 Hz](#60-hz) |
| 数字化 | [原厂曲线坐标](data/interim/source_curves.csv) · [拟合样本](data/processed/fit_samples.csv) · [交点](data/processed/intersections.csv) |
| 拟合 | [50 Hz 模型](outputs/models/capacity_map_50hz.json) · [60 Hz 模型](outputs/models/capacity_map_60hz.json) · [拟合图](outputs/figures/loadmap.png) |
| 误差 | [重建](outputs/metrics/reconstruction.csv) · [留出汇总](outputs/metrics/holdout_summary.csv) · [逐点预测](outputs/metrics/heldout_predictions.csv.gz) · [误差图](outputs/figures/holdout_errors.png) |
| 求解 | [正算、反解与回算](outputs/metrics/solver_examples.json) · [离线交互图](outputs/figures/loadmap.html) |
| 核验 | [数字化与模型检查](outputs/qa/checks.json) · [运行清单](outputs/run_records/manifest.json) |

[统一字段和复算入口](../README.md) · [完整研究与扩展图件](../../new_maps/RDK-400B/)

## 原厂 PDF 取点结果

### 50 Hz

|           一级温度 (K) |   一级负荷 (W) |
|-------------------:|-----------:|
| 20.637627245559912 |          0 |
| 23.920156360287564 |         20 |
|  28.29569719090415 |         40 |
|  33.57361089491718 |         60 |
|  41.16747184289494 |         80 |
| 49.276163543392215 |        100 |
|  73.34364978978823 |        140 |
| 105.90685223280869 |        180 |

[下载 CSV](data/processed/pdf_points_50hz.csv)

### 60 Hz

|           一级温度 (K) |   一级负荷 (W) |
|-------------------:|-----------:|
| 19.738389531159115 |          0 |
| 22.119292799117815 |         20 |
|  26.55880146102433 |         40 |
| 34.988932249015875 |         80 |
|  41.36079292272706 |        100 |
|  55.90375437187677 |        140 |
|  77.58944915330031 |        180 |
| 107.32125009729702 |        220 |

[下载 CSV](data/processed/pdf_points_60hz.csv)
