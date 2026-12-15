# CryoMap-Surrogate

从 SHI 原厂矢量 PDF 提取制冷机性能曲线，根据冷头温度估算稳态制冷量。项目覆盖三种机型的 50 Hz 和 60 Hz 工况，保留从原厂标注、取点到模型系数和验证误差的完整记录。

**[打开五台机组汇总页 ↗](https://thefoxxu.github.io/rdk408s-loadmap/#fleet-summary)** · [下载离线图谱](outputs/figures/low_temperature/loadmaps.zip?raw=true) · [逐步复核 Notebook](notebooks/00_loadmap_walkthrough.ipynb) · [阅读论文 PDF](outputs/pdf/RDK-408S制冷功率拟合.pdf)

[![点击打开 50 Hz 在线 Loadmap](docs/images/loadmap-preview.png)](https://thefoxxu.github.io/rdk408s-loadmap/)

## 按机型查数据

点击机型查看原厂取点表、拟合图、模型系数和误差。双级机分别拟合两个频率，单级机按频率直接读取 PDF 线段。

| 机型 | 原厂图与拟合数据 | 每个频率的数据 | 计算方法 | 留出误差 |
| --- | --- | ---: | --- | --- |
| [RDK-408S](cryocoolers/RDK-408S/) | [PDF](cryocoolers/RDK-408S/data/raw/capacity_map.pdf) · [CSV](cryocoolers/RDK-408S/data/processed/fit_samples.csv) | 8 条线 × 50 点 | 一级三次、二级二次 | [整线留出](cryocoolers/RDK-408S/outputs/metrics/holdout_summary.csv) |
| [RDE-418D4](cryocoolers/RDE-418D4/) | [PDF](cryocoolers/RDE-418D4/data/raw/capacity_map.pdf) · [CSV](cryocoolers/RDE-418D4/data/processed/fit_samples.csv) | 11 条线 × 50 点 | 两级二次 | [整线留出](cryocoolers/RDE-418D4/outputs/metrics/holdout_summary.csv) |
| [RDK-400B](cryocoolers/RDK-400B/) | [PDF](cryocoolers/RDK-400B/data/raw/capacity_map.pdf) · [CSV](cryocoolers/RDK-400B/data/interim/source_curves.csv) | 50 Hz 115 段、60 Hz 116 段 | [单级原厂线段直读](new_maps/README.md#rdk-400b-单级图) | [标记点模型对照](cryocoolers/RDK-400B/outputs/metrics/holdout_summary.csv) |

[三机型归档说明](cryocoolers/README.md) · [数据字段与单位](docs/data_dictionary.md) · [原厂来源与许可](docs/references.md)

## 从一条 40 W 曲线开始

打开 [00 · 从原厂 PDF 到制冷量](notebooks/00_loadmap_walkthrough.ipynb)，跟着 RDK-408S 50 Hz 的一级 40 W 曲线走一遍。Notebook 已保存图表与运行结果，也可以[在 VS Code 中逐格运行](notebooks/README.md)。

1. **识别曲线**　PyMuPDF 分别读取文字与矢量路径。[人工标定表](configs/calibration.yaml)将一级 40 W 对应到路径 78。
2. **还原温度**　[提取程序](src/cryocooler/digitize.py)展开两段贝塞尔曲线和一段直线，得到 258 个顶点。用刻度换算温度后，[叠回原图检查](outputs/figures/50hz/02_digitization_overlay.png)。
3. **拟合制冷量**　沿归一化弧长取 50 点，与同级其他负荷线一起[拟合多项式](src/cryocooler/models.py)。每行只标注所在级的负荷。
4. **检验误差**　[整线留出](src/cryocooler/validation.py)每次删除一条完整曲线，重新拟合并预测被删曲线。内部线和边界线分开报告。

这些误差衡量模型复现原厂图的能力。沿线增加采样点不会增加独立实验次数，实机精度仍需稳态测量验证。[验证方法](docs/methodology.md) · [论文各章代码与图表](outputs/README.md)

## 查询制冷量

[在线汇总页](https://thefoxxu.github.io/rdk408s-loadmap/#fleet-summary)默认 50 Hz，可在图谱或汇总表切换至 60 Hz。五台机组共用所选频率，切换时保留输入温度并重新计算各台冷量和温区合计。第 1、3 台使用 RDE-418D4，第 2 台使用 RDK-400B，第 4、5 台使用 RDK-408S。温区名称表示分组，计算采用实际输入温度。缺少所需冷头的结果时，该组合计留空或显示破折号。

| 30 K 组 | 10 K 组 | 3.2 K 组 |
| --- | --- | --- |
| 第 1–5 台一级之和 | 第 4、5 台二级之和 | 第 1、3 台二级之和 |

[汇总页 HTML](outputs/figures/low_temperature/combined_loadmap_50hz.html) · [离线包](outputs/figures/low_temperature/loadmaps.zip?raw=true)包含汇总页和三种机型各自的 50/60 Hz 页面。解压后在浏览器打开 HTML。也可单独下载 [RDK-408S](outputs/figures/low_temperature/RDK-408S.html)、[RDE-418D4](outputs/figures/low_temperature/RDE-418D4.html)、[RDK-400B](outputs/figures/low_temperature/RDK-400B.html)。

**用 Python 对照网页时，请使用 `predict_operating_load`。** 双级机在原厂图内优先按级查线，其余位置使用发布模型。研究用 `predict_load` 默认对 RDK-408S 两级都做二次回归，因此结果可能不同。[安装与调用示例](docs/reproduction.md)

低温域外仅在限定范围内估算。RDE-418D4 的 50 Hz 图使用拟合的 0 W 边界和邻近负荷线。请查看结果来源与警告，域外估算尚未经实机验证。[适用范围](docs/limitations.md) · [区域图与工况对照](docs/low_temperature_validation.md)

## 代码与复算

| 目标 | 入口 |
| --- | --- |
| 运行 Notebook 或从 PDF 重新生成结果 | [学习顺序](notebooks/) · [环境与复算命令](docs/reproduction.md) · [批处理脚本](scripts/) |
| 查看模型实现、配置和测试 | [Python 源码](src/cryocooler/) · [配置](configs/) · [测试](tests/) |
| 查 RDK-408S 论文、图 16–18 与候选方法 | [研究结果索引](outputs/) · [第五节方法比较](outputs/reports/section5_method_comparison.md) |
| 查看另两款机型的提取过程或增加新机型 | [RDE-418D4 与 RDK-400B 工作目录](new_maps/) · [新机型建模流程](docs/cryocooler_workflow.md) |

[更新记录](CHANGELOG.md)
