# CryoMap-Surrogate

本项目从 SHI 的原厂矢量图提取稳态性能曲线，建立两级热负荷模型，并提供交互式 Loadmap、命令行和 Python API。

[![50 Hz 制冷功率图谱预览，点击打开在线性能曲线图](docs/images/loadmap-preview.png)](https://thefoxxu.github.io/rdk408s-loadmap/)

[**打开在线性能曲线图 ↗**](https://thefoxxu.github.io/rdk408s-loadmap/)

RDK-408S、RDK-400B 和 RDE-418D4 的数据、模型、误差和求解示例均按同一目录结构归档。[三种制冷机的统一模块](cryocoolers/README.md)

后续计算其他机型时，可按流程记录工况、取点、选模型和验证。[新制冷机建模流程](docs/cryocooler_workflow.md)

## 低温侧域外估算

五台制冷机 50 Hz 汇总页支持输入温度或点击图谱查询。第 1 台和第 3 台共用 RDE-418D4 50 Hz 图谱，按 0 W 取点拟合线判区，并用最近的非零负荷曲线估算低负荷冷量。输入 28.682 K、3.200 K 得到 A 区，一级 0 W、二级约 0.815 W。[在线汇总页](https://thefoxxu.github.io/rdk408s-loadmap/) · [离线汇总页](outputs/figures/low_temperature/combined_loadmap_50hz.html)

汇总下方的温区名称只表示分组。30 K 加总五台机组的一级冷量，10 K 加总第 4、5 台的二级冷量，3.2 K 加总第 1、3 台的二级冷量。所需冷头的结果齐全后才显示该组合计。

三种机型的独立页面各含 50 Hz 和 60 Hz。[RDK-408S](outputs/figures/low_temperature/RDK-408S.html) · [RDE-418D4](outputs/figures/low_temperature/RDE-418D4.html) · [RDK-400B](outputs/figures/low_temperature/RDK-400B.html) · [四个离线页面 ZIP](outputs/figures/low_temperature/loadmaps.zip?raw=true)

双级机按原厂零负荷线及其延长线识别 A、B、C 区。RDK-400B 在允许的低温带内给出 0 W。域外结果是未经实机验证的非负可用制冷功率估算。原厂曲线、域内拟合、域外估算和归零均有来源标记。[适用范围与连续性说明](docs/limitations.md#低温侧域外估算预览) · [区域图与工况对照](docs/low_temperature_validation.md) · [更新记录](CHANGELOG.md)

```python
from cryocooler import LowTemperatureLimits, predict_operating_load

result = predict_operating_load("RDK-408S", 50, 25, 14.3)
# 区域 A，Q1_W = 0，Q2_W ≈ 13.60；原始值见 Q1_raw_W 和 Q2_raw_W
neighbor = predict_operating_load("RDE-418D4", 50, 28.682, 3.2)
# 区域 A，Q1_W = 0，Q2_W ≈ 0.815，二级来源为 neighbor_estimate
single = predict_operating_load("RDK-400B", 60, 18)
restricted = predict_operating_load(
    "RDE-418D4", 50, 30, 1.5,
    limits=LowTemperatureLimits(max_T1_offset_K=4, max_T2_offset_K=1),
)
```

在线、离线和 Python 正算共用归档数据和默认限值。修改[低温外推配置](configs/low_temperature.json)后，启动新的 Python 进程并重建 HTML。在线汇总页发布的是同一份离线汇总 HTML。

```sh
python new_maps/build_maps.py --low-temperature-preview
python scripts/plot_low_temperature_regions.py
python -m pytest
```

完整测试使用 Node.js 执行生成 HTML 内嵌的 JavaScript，并对照原版数值。

## 快速入口

| 需要做什么 | 打开 |
| --- | --- |
| 阅读文章总结 | [总结PDF](outputs/pdf/RDK-408S制冷功率拟合.pdf) |
| 填写五台制冷机的温度，汇总 50 Hz 冷量并切换图谱 | [打开在线 Loadmap](https://thefoxxu.github.io/rdk408s-loadmap/) · [离线 HTML](outputs/figures/low_temperature/combined_loadmap_50hz.html) |
| 按相同目录查阅三种机型的原厂数据、拟合及误差 | [RDK-408S](cryocoolers/RDK-408S/) · [RDK-400B](cryocoolers/RDK-400B/) · [RDE-418D4](cryocoolers/RDE-418D4/) |
| 查看原厂 PDF 取点的温度和负荷 | [各机型 50 Hz 和 60 Hz 取点表](cryocoolers/README.md) |
| 查询 RDK-408S 的 50 Hz 或 60 Hz 图谱 | [下载 RDK-408S 原版离线 ZIP](outputs/figures/18_cubic_stage1_loadmap_interactive.zip?raw=true) |
| 查看或复画静态拟合等值线 | [PDF](outputs/figures/18_cubic_stage1_loadmap.pdf) · [SVG](outputs/figures/18_cubic_stage1_loadmap.svg) · [CSV](outputs/figures/18_cubic_stage1_loadmap.csv) |
| 获取 RDK-408S 原厂数字化曲线 | [50/60 Hz 中心线 CSV](cryocoolers/RDK-408S/data/interim/source_curves.csv) · [矢量 PDF](cryocoolers/RDK-408S/data/raw/capacity_map.pdf) |
| 查阅各方法的精度和适用条件 | [第五节各方法比较](outputs/reports/section5_method_comparison.md) · [研究报告](outputs/reports/research_report.md) · [适用范围](docs/limitations.md) |

在线版和离线 HTML 均可在五台机组汇总表中独立输入温度（K）并计算热负荷（W）。点击列头编号或使用上方下拉列表，可查看对应机组的图谱和工况点。离线使用时，从 HTML 文件页下载原始文件后用浏览器打开。RDK-408S 原版离线 ZIP 解压后打开 `18_cubic_stage1_loadmap_interactive.html`，可查询 50 Hz 和 60 Hz。

## 按章节查看

| 论文章节 | 计算代码 | 数据与图件 |
| --- | --- | --- |
| **1 取点方法** | [PDF 校准与矢量提取](src/cryocooler/digitize.py) · [提取笔记本](notebooks/02_data_extraction.ipynb) | [原厂 PDF](cryocoolers/RDK-408S/data/raw/capacity_map.pdf) · [中心线](cryocoolers/RDK-408S/data/interim) · [交点及分级样本](cryocoolers/RDK-408S/data/processed) · [标定核验](outputs/qa/rdk408s_digitization/) |
| **2 多项式回归** | [最小二乘拟合](src/cryocooler/models.py) · [拟合笔记本](notebooks/03_polynomial_regression.ipynb) · [稳态求解](src/cryocooler/api.py) | [模型与系数](outputs/models) · [拟合阶数对比](outputs/metrics/reconstruction.csv) · [静态图 18](outputs/figures/18_cubic_stage1_loadmap.pdf) |
| **3 插值方法** | [交点线性、Clough–Tocher 和 RBF 插值](src/cryocooler/models.py) | [共同覆盖点重建指标](outputs/metrics/matched_reconstruction_support.csv) · [插值与适用范围](docs/limitations.md) |
| **4 正则化、单调约束与边界加权** | [边界加权二次拟合](scripts/plot_loadmap.py) | [静态图 17](outputs/figures/17_weighted_loadmap.pdf) · [方法扩展稿](outputs/pdf/RDK-408S制冷功率拟合.pdf) |
| **5 各方法比较** | [整线留出、误差和边界检查](src/cryocooler/validation.py) · [验证笔记本](notebooks/04_model_validation.ipynb) | [第五节表格与图件](outputs/reports/section5_method_comparison.md) · [整线留出指标](outputs/metrics/contour_cv.csv) · [11 种方法共同测试点 CSV](outputs/metrics/section5_common_interior_rmse.csv) |
| **附录 A 模型拟合代码与注释** | [主流程脚本](scripts/run_pipeline.py) · [命令行求解](scripts/simulate.py) | [运行配置与依赖版本](outputs/run_records/run_manifest.json) |

方法扩展稿还记录了相邻负荷线插值、允许外推的分段估算、岭回归和单调约束等探索对比。上表链接到当前仓库能直接执行的对应流程。

离线应用在以上结果的基础上封装了查线和计算。Python 生成模型系数及原厂曲线数据，浏览器内的 JavaScript 在打开页面后执行查线和公式计算。[生成脚本](scripts/build_interactive_loadmap.py) · [交互页模板](scripts/loadmap_viewer.html)

## 图谱与计算口径

| 入口 | 曲线及计算口径 |
| --- | --- |
| [三机型在线 Loadmap](https://thefoxxu.github.io/rdk408s-loadmap/) · [离线 HTML](outputs/figures/low_temperature/combined_loadmap_50hz.html) | 展示 50 Hz 工况。双级机域内优先读取原厂曲线，其他域内点使用原拟合。RDE-418D4 低温域外支持邻线估算，其余机型使用各自的低温规则。 |
| [RDK-408S 原版离线 ZIP](outputs/figures/18_cubic_stage1_loadmap_interactive.zip?raw=true) | 50 Hz 和 60 Hz 均可查询。两级分别查线，距该级原厂曲线不超过 0.001 K 时读取负荷标注，其余图谱内的点按一级三次式和二级二次式计算。 |
| [静态图 18](outputs/figures/18_cubic_stage1_loadmap.pdf) · [坐标 CSV](outputs/figures/18_cubic_stage1_loadmap.csv) | 实线为原厂边界，内部虚线由一级三次和二级二次模型生成。CSV 记录实际绘图顶点，适合复画静态图。 |
| [静态图 17](outputs/figures/17_weighted_loadmap.pdf) | 两级均使用二次模型。一级边界线加权，二级等权。 |
| [Python API](src/cryocooler/api.py) · [命令行](scripts/simulate.py) | 默认用 `poly2` 对两个级别做二次正向预测或稳态温度反解。 |

例如，交互页在 50 Hz 下输入 62.104 K、9.488 K，能从两条原厂线分别读出 60.00 W、8.00 W。每个频率有 8 条原厂曲线和 16 个交点，默认每条曲线等弧长取 50 点。整线留出误差衡量对原厂图谱的复现，实机预测精度需用独立稳态测点验证。[取样与验证方法](docs/methodology.md)

## 从源码复现

在仓库根目录，用 Python 3.11 建立虚拟环境。

```sh
python -m venv .venv
```

macOS 使用 `source .venv/bin/activate` 激活。Windows PowerShell 使用 `.venv\Scripts\Activate.ps1`。

```sh
python -m pip install -r requirements.txt
python -m pip install -e ".[test]"
python scripts/run_pipeline.py
python scripts/plot_loadmap.py
python scripts/plot_loadmap.py --stage1-cubic
python scripts/build_interactive_loadmap.py
python new_maps/build_maps.py
python scripts/build_cryocooler_modules.py
python -m pytest
```

冻结依赖在 macOS ARM64 和 Python 3.11 上运行过。若 Windows 上缺少某个冻结版本的二进制轮子，可直接用 `python -m pip install -e ".[test]"` 解析兼容依赖。主流程会核验原厂 PDF 的 SHA-256，使用仓库内 PDF 即可离线运行，也可通过 `--local-pdf` 传入校验和相同的文件。[环境快照](outputs/run_records/run_manifest.json)

- `python scripts/run_pipeline.py --digitize-only` 只重建数字化数据。采样数、随机种子和蒙特卡洛次数可通过 `--config` 指定。[默认配置](configs/default.yaml)
- `python scripts/inspect_calibration.py 60` 生成原厂 PDF 路径与分段的离线查看器。[校准配置](configs/calibration.yaml)
- 修改 RDK-408S 图谱数据或模板后，运行 `python scripts/build_interactive_loadmap.py` 生成原版单文件 HTML 和 ZIP。运行 `python new_maps/build_maps.py` 生成新机型计算结果及三机型 HTML。

## 命令行与 Python API

```sh
python scripts/simulate.py --frequency 50 --temperatures 55 12
python scripts/simulate.py --frequency 60 --loads 60 8
```

脚本输出 JSON。温度、热负荷的输入分别按 T1、T2 和 Q1、Q2 排列，可用 `--degree` 指定 1 至 5 阶。模型参数来自 `outputs/models`。

```python
from cryocooler import predict_load, predict_temperature

loads = predict_load(T1=55, T2=12, frequency=50)
temperatures = predict_temperature(Q1=60, Q2=8, frequency=60)
linear = predict_load(T1=55, T2=12, frequency=50, model="linear_nd")
```

检查返回的 `status` 和 `warnings`。正向计算支持 `poly1` 至 `poly5` 以及 `linear_nd`、`clough_tocher` 和 `rbf`。散点插值还受交点凸包限制。反解支持多项式对，出现多解时可在 `solutions` 中查看可用根。`CapacityMap(frequency, model_directory=...)` 可加载迁移后的模型目录。[API 实现](src/cryocooler/api.py)

## 数据与结果归档

| 目录 | 内容 |
| --- | --- |
| [cryocoolers](cryocoolers/) | 按机型归档原厂 PDF、矢量中心线、拟合样本、交点、模型和验证结果 |
| [outputs/models](outputs/models) · [outputs/metrics](outputs/metrics) | 模型系数、曲线留出、采样密度、误差和反解示例 |
| [outputs/figures](outputs/figures) · [outputs/qa](outputs/qa) | 图件、离线可视化和交付复核 |
| [src](src) · [scripts](scripts) · [notebooks](notebooks) · [tests](tests) | 模型实现、批处理脚本、分析笔记本和测试 |

[数据字典](docs/data_dictionary.md) · [一阶与二阶误差棒报告](outputs/reports/linear_fit_comparison.md) · [误差棒图件](outputs/figures/16_linear_fit_errorbars.pdf) · [第三方来源与许可](docs/references.md)
