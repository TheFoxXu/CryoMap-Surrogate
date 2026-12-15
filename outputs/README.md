# RDK-408S 研究结果与论文索引

[返回首页](../README.md) · [论文 PDF](pdf/RDK-408S制冷功率拟合.pdf) · [研究报告](reports/research_report.md) · [三机型发布参数](../cryocoolers/README.md)

这里主要保存 RDK-408S 的研究结果。要复画图 18，请使用[图 18 的顶点 CSV](figures/18_cubic_stage1_loadmap.csv)。要复核原厂线，请使用[矢量中心线](../cryocoolers/RDK-408S/data/interim/source_curves.csv)。两者的区别见[数据字典](../docs/data_dictionary.md)。

## 按章节查找

| 论文章节 | 计算代码 | 数据与图件 |
| --- | --- | --- |
| **1 取点方法** | [PDF 校准与矢量提取](../src/cryocooler/digitize.py) · [提取笔记本](../notebooks/02_data_extraction.ipynb) | [原厂 PDF](../cryocoolers/RDK-408S/data/raw/capacity_map.pdf) · [中心线](../cryocoolers/RDK-408S/data/interim) · [交点及分级样本](../cryocoolers/RDK-408S/data/processed) · [标定核验](qa/rdk408s_digitization/) |
| **2 多项式回归** | [最小二乘拟合](../src/cryocooler/models.py) · [拟合笔记本](../notebooks/03_polynomial_regression.ipynb) · [稳态求解](../src/cryocooler/api.py) | [模型与系数](models) · [拟合阶数对比](metrics/reconstruction.csv) · [静态图 18](figures/18_cubic_stage1_loadmap.pdf) |
| **3 插值方法** | [交点线性、Clough–Tocher 和 RBF 插值](../src/cryocooler/models.py) | [共同覆盖点重建指标](metrics/matched_reconstruction_support.csv) · [插值与适用范围](../docs/limitations.md) |
| **4 正则化、单调约束与边界加权** | [边界加权二次拟合](../scripts/plot_loadmap.py) | [静态图 17](figures/17_weighted_loadmap.pdf) · [方法扩展稿](pdf/RDK-408S制冷功率拟合.pdf) |
| **5 各方法比较** | [整线留出、误差和边界检查](../src/cryocooler/validation.py) · [验证笔记本](../notebooks/04_model_validation.ipynb) | [第五节表格与图件](reports/section5_method_comparison.md) · [整线留出指标](metrics/contour_cv.csv) · [11 种方法共同测试点 CSV](metrics/section5_common_interior_rmse.csv) |
| **附录 A 模型拟合代码与注释** | [主流程脚本](../scripts/run_pipeline.py) · [命令行求解](../scripts/simulate.py) | [运行配置与依赖版本](run_records/run_manifest.json) |

方法扩展稿还记录了相邻负荷线插值、允许外推的分段估算、岭回归和单调约束等探索对比。上表链接到当前仓库能直接执行的对应流程。

[RDK-408S 原版离线 ZIP](figures/18_cubic_stage1_loadmap_interactive.zip?raw=true) 解压后打开 `18_cubic_stage1_loadmap_interactive.html`。在 50 Hz 下输入 62.104 K、9.488 K，可从原厂线分别读出 60 W、8 W。Python 生成模型系数及原厂曲线数据，浏览器内的 JavaScript 在打开页面后执行查线和公式计算。[生成脚本](../scripts/build_interactive_loadmap.py) · [交互页模板](../scripts/loadmap_viewer.html)

## 图件与误差

| 图件 | 如何阅读 |
| --- | --- |
| [50 Hz 图集](figures/50hz/) · [60 Hz 图集](figures/60hz/) | 先看 02 原图叠加、03 取样，再看 06 重建与 10 整线留出。 |
| [图 16](figures/16_linear_fit_errorbars.pdf) · [一阶与二阶比较](reports/linear_fit_comparison.md) | 误差棒表示沿线残差的均值和标准差，不能当作设备测量不确定度。 |
| [图 17](figures/17_weighted_loadmap.pdf) | 两级二次，一级边界加权，二级等权。 |
| 图 18 · [PDF](figures/18_cubic_stage1_loadmap.pdf) · [SVG](figures/18_cubic_stage1_loadmap.svg) · [CSV](figures/18_cubic_stage1_loadmap.csv) | 原厂边界用实线，内部虚线由一级三次和二级二次模型生成。 |
| [低温区域图](figures/low_temperature/regions.png) · [工况对照](../docs/low_temperature_validation.md) | 三机型的有限域外估算，按机型和频率查看。 |

[全部指标](metrics/) · [数字化检查](qa/rdk408s_digitization/) · [运行记录](run_records/) · [复算指南](../docs/reproduction.md)
