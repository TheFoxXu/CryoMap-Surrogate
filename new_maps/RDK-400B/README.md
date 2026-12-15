# RDK-400B 归档

单级冷头，使用 SHI 2019-08 图谱中的 50 Hz 和 60 Hz 工况。压缩机为 F-50，氦气管路长 20 m。默认[直接读取原厂线段](../README.md#rdk-400b-单级图)。每个频率的 8 个标记点保留用于 PCHIP 等方法的比较。

| 分类 | 资料 |
| --- | --- |
| 原厂数据 | [原厂 PDF](data/raw/RDK-400B_Capacity_Map.pdf) · [标定配置和 SHA-256](configs/calibration.yaml) |
| 数字化取点 | [矢量线段和原厂标记](data/interim) · [图谱叠加](outputs/figures/digitization_overlay.png) · [标定检查](outputs/qa) |
| 对照模型输入 | [50 Hz](data/processed/fit_points_50hz.csv) · [60 Hz](data/processed/fit_points_60hz.csv)，每个文件记录实际用于拟合的温度、功率和源路径 |
| 拟合结果 | [50 Hz 模型](outputs/models/capacity_map_50hz.json) · [60 Hz 模型](outputs/models/capacity_map_60hz.json) · [重建静态图](outputs/figures/loadmap.png) · [单机交互图](loadmap.html) |
| 误差与覆盖率 | [留点汇总](outputs/metrics/cv_summary.csv) · [逐点结果](outputs/metrics/marker_holdout.csv) · [重建对照](outputs/metrics/reconstruction.csv) · [重建逐点结果](outputs/metrics/reconstruction_predictions.csv) |
| 留出误差图 | [PNG](outputs/figures/holdout_errors.png) · [PDF](outputs/figures/holdout_errors.pdf) · [SVG](outputs/figures/holdout_errors.svg) |
| 运行与复算 | [正算和反解样例](outputs/metrics/solver_examples.json) · [运行清单](outputs/run_records/run_manifest.json) · [计算说明与命令](../README.md#正算反解与复算) |

留出误差图显示每个频率 6 个内部留出点的功率残差，取预测值减原厂标记功率。最冷和最热的两个端点留出后均超出训练温区，其外推压力测试另列在逐点与汇总 CSV 中。
