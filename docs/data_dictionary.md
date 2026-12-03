# 数据字典

| 对象 | 字段 | 含义 |
| --- | --- | --- |
| 交点 | T1_K, T2_K | 两级冷头温度 K |
| 交点 | Q1_W, Q2_W | 原厂等负荷线的已知负荷 W |
| 交点 | pdf_x_pt, pdf_y_pt | 使用的交点位置，PDF pt，原点为左上 |
| 交点 | intersection_method, gap_pt | 中心线实交、近接或笔划内交点簇。距离为近接间隙或交点簇直径，实交记录零 |
| 曲线样本、交点 | source_page, frequency_Hz | 1 起始的 PDF 页码和面板频率 Hz |
| 曲线样本 | T1_K, T2_K, load_W | 沿曲线的温度 K 及该级的标注负荷 W |
| 曲线样本 | contour_id | 级别与负荷的标识，如 Q1_40W，需与频率组合 |
| 曲线样本 | sampling_method | 归一化等弧长 |
| 中心线 | vertex, path_seq | 路径近似的顶点索引和 PDF 显示序号 |
| 指标 | n_test, n_scored, coverage | 参考点数、具有有限预测的点数、两者之比 |
| 指标 | RMSE_W, MAE_W, max_abs_W, bias_W | 平方均值开根、绝对均值、最大绝对误差及有符号均值。残差定义为预测减原厂曲线标签 |
| 指标 | R2, condition, rank | R²、标准化设计矩阵 2-范数条件数与数值列秩。无定义的误差留空 |
| 模型/MC | powers, T1pi_T2pj | 单项式 T1^i T2^j 的指数或对应物理单位系数 |
| 留出预测 | observed_W, predicted_W | 原图的留出线标签与折外模型预测 |
| 预测区间 | p05_W, p50_W, p95_W | 指定读数扰动下预测功率的百分位 |

每条曲线的温度坐标是相关读数。只有原厂标注为训练标签。模型生成的值在模型与指标目录内供验证或调用。

## 制图数据

| 数据 | 字段与用途 |
| --- | --- |
| 原厂矢量中心线 | 按 `stage`、`load_W` 分组并按 `vertex` 连线。两列温度坐标单位均为 K，交互页使用这组曲线。 [50 Hz](../data/interim/vector_centerlines_50hz.csv) · [60 Hz](../data/interim/vector_centerlines_60hz.csv) |
| 静态拟合图坐标 | 按 `frequency_Hz`、`stage`、`load_W`、`segment_id` 分组并按 `point_index` 连线。`curve_source` 记录曲线来源，`fit_degree` 记录内部等值线的阶数，原厂边界留空。 [图 18 CSV](../outputs/figures/18_cubic_stage1_loadmap.csv) |
