# RDK-400B

1 级制冷机 · 50 Hz 和 60 Hz

按原厂 PDF 线段直接读取制冷量，50 Hz 共 115 段，60 Hz 共 116 段。下表为原厂标记点。PCHIP 仅作对照，留点误差只适用于标记点模型。[断段、竖线与端点规则](../../new_maps/README.md#rdk-400b-单级图)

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

|   一级负荷 (W) |   一级温度 (K) |
|---------------:|---------------:|
|              0 |         20.638 |
|             20 |         23.920 |
|             40 |         28.296 |
|             60 |         33.574 |
|             80 |         41.167 |
|            100 |         49.276 |
|            140 |         73.344 |
|            180 |        105.907 |

[下载 CSV](data/processed/pdf_points_50hz.csv)

### 60 Hz

|   一级负荷 (W) |   一级温度 (K) |
|---------------:|---------------:|
|              0 |         19.738 |
|             20 |         22.119 |
|             40 |         26.559 |
|             80 |         34.989 |
|            100 |         41.361 |
|            140 |         55.904 |
|            180 |         77.589 |
|            220 |        107.321 |

[下载 CSV](data/processed/pdf_points_60hz.csv)
