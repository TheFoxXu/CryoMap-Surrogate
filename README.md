# CryoMap-Surrogate

本项目从 SHI 的 RDK-408S 原厂矢量图提取 50 Hz 和 60 Hz 稳态性能曲线，建立两级热负荷模型，并提供交互式 Loadmap、命令行和 Python API。

## 快速入口

| 需要做什么 | 打开 |
| --- | --- |
| 阅读按方法编排的论文 | [更新后的归档 PDF](outputs/pdf/RDK-408S制冷功率拟合.pdf) · [方法扩展 Word 源稿](outputs/word/RDK-408S制冷功率拟合_论文正文_按方法编排版_补充最小二乘与正则化.docx) |
| 输入两级温度，读取负荷并在图上定位 | [下载离线 Loadmap ZIP](outputs/figures/18_cubic_stage1_loadmap_interactive.zip?raw=true) · [HTML 文件页](outputs/figures/18_cubic_stage1_loadmap_interactive.html) |
| 查看或复画静态拟合等值线 | [PDF](outputs/figures/18_cubic_stage1_loadmap.pdf) · [SVG](outputs/figures/18_cubic_stage1_loadmap.svg) · [CSV](outputs/figures/18_cubic_stage1_loadmap.csv) |
| 获取原厂数字化曲线 | [50 Hz CSV](data/interim/vector_centerlines_50hz.csv) · [60 Hz CSV](data/interim/vector_centerlines_60hz.csv) · [矢量 PDF](data/raw/RDK-408S_RoHS_Capacity_Map.pdf) |
| 查阅模型精度和适用条件 | [研究报告](outputs/reports/research_report.md) · [整线留出指标](outputs/metrics/contour_cv.csv) · [适用范围](docs/limitations.md) |

登录 GitHub 后下载 ZIP，解压并双击其中的 `18_cubic_stage1_loadmap_interactive.html`，用 Chrome、Edge 或 Safari 打开。也可在 HTML 文件页使用 **Download raw file** 保存原始文件，GitHub 的文件预览只用于查看源文件。打开本地 HTML 后即可离线输入两级温度（K），读取两级热负荷（W）、结果来源和工况点。

## 按论文章节查看

| 论文章节 | 计算代码 | 数据与图件 |
| --- | --- | --- |
| **1 取点方法** | [PDF 校准与矢量提取](src/cryocooler/digitize.py) · [提取笔记本](notebooks/02_data_extraction.ipynb) | [原厂 PDF](data/raw/RDK-408S_RoHS_Capacity_Map.pdf) · [中心线与校准](data/interim) · [交点及分级样本](data/processed) |
| **2 多项式回归** | [最小二乘拟合](src/cryocooler/models.py) · [拟合笔记本](notebooks/03_polynomial_regression.ipynb) · [稳态求解](src/cryocooler/api.py) | [模型与系数](outputs/models) · [拟合阶数对比](outputs/metrics/reconstruction.csv) · [静态图 18](outputs/figures/18_cubic_stage1_loadmap.pdf) |
| **3 插值方法** | [交点线性、Clough–Tocher 和 RBF 插值](src/cryocooler/models.py) | [共同覆盖点重建指标](outputs/metrics/matched_reconstruction_support.csv) · [插值与适用范围](docs/limitations.md) |
| **4 正则化、单调约束与边界加权** | [边界加权二次拟合](scripts/plot_loadmap.py) | [静态图 17](outputs/figures/17_weighted_loadmap.pdf) · [方法扩展稿](outputs/pdf/RDK-408S制冷功率拟合.pdf) |
| **5 各方法比较** | [整线留出、误差和边界检查](src/cryocooler/validation.py) · [验证笔记本](notebooks/04_model_validation.ipynb) | [整线留出指标](outputs/metrics/contour_cv.csv) · [逐点预测](outputs/metrics/heldout_predictions.csv) · [误差棒报告](outputs/reports/linear_fit_comparison.md) |
| **附录 A 模型拟合代码与注释** | [主流程脚本](scripts/run_pipeline.py) · [命令行求解](scripts/simulate.py) | [运行配置与依赖版本](outputs/run_records/run_manifest.json) |

方法扩展稿还记录了相邻负荷线插值、允许外推的分段估算、岭回归和单调约束等探索对比。上表链接到当前仓库能直接执行的对应流程。

离线应用在以上结果的基础上封装了查线和计算。Python 生成模型系数及原厂曲线数据，浏览器内的 JavaScript 在打开页面后执行查线和公式计算。[生成脚本](scripts/build_interactive_loadmap.py) · [交互页模板](scripts/loadmap_viewer.html)

## 图谱与计算口径

| 入口 | 曲线及计算口径 |
| --- | --- |
| 交互式 Loadmap | 边界和内部等负荷线均沿用原厂数字化曲线。两级分别查线，距该级曲线不超过 0.001 K 时读取负荷标注，其余图谱内的点按一级三次、二级二次公式计算。超出图谱时留空结果。 |
| 静态图 18 及其 CSV | 实线为原厂边界，内部虚线由一级三次和二级二次模型生成。CSV 记录实际绘图顶点，适合复画静态图。 |
| [静态图 17](outputs/figures/17_weighted_loadmap.pdf) | 两级均使用二次模型。一级边界线加权，二级等权。 |
| Python API 与命令行 | 默认用 `poly2` 对两个级别做二次正向预测或稳态温度反解。 |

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
python -m pytest
```

冻结依赖在 macOS ARM64 和 Python 3.11 上运行过。若 Windows 上缺少某个冻结版本的二进制轮子，可直接用 `python -m pip install -e ".[test]"` 解析兼容依赖。主流程会核验原厂 PDF 的 SHA-256，使用仓库内 PDF 即可离线运行，也可通过 `--local-pdf` 传入校验和相同的文件。[环境快照](outputs/run_records/run_manifest.json)

- `python scripts/run_pipeline.py --digitize-only` 只重建数字化数据。采样数、随机种子和蒙特卡洛次数可通过 `--config` 指定。[默认配置](configs/default.yaml)
- `python scripts/inspect_calibration.py 60` 生成原厂 PDF 路径与分段的离线查看器。[校准配置](configs/calibration.yaml)
- 修改图谱数据或交互页模板后，重新运行 `python scripts/build_interactive_loadmap.py` 即可生成单文件 HTML 和 ZIP 下载包。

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
| [data/raw](data/raw) · [data/interim](data/interim) · [data/processed](data/processed) | 原厂 PDF、矢量中心线与校准、分级曲线样本及交点 |
| [outputs/models](outputs/models) · [outputs/metrics](outputs/metrics) | 模型系数、曲线留出、采样密度、误差和反解示例 |
| [outputs/figures](outputs/figures) · [outputs/qa](outputs/qa) | 图件、离线可视化和交付复核 |
| [src](src) · [scripts](scripts) · [notebooks](notebooks) · [tests](tests) | 模型实现、批处理脚本、分析笔记本和测试 |

[数据字典](docs/data_dictionary.md) · [一阶与二阶误差棒报告](outputs/reports/linear_fit_comparison.md) · [误差棒图件](outputs/figures/16_linear_fit_errorbars.pdf) · [第三方来源与许可](docs/references.md)

## 论文材料

- [Word 正文](outputs/word/RDK-408S制冷功率拟合_论文正文.docx)收录一阶与二阶拟合和误差棒分析。
- [归档 PDF](outputs/pdf/RDK-408S制冷功率拟合.pdf)由[方法扩展 Word](outputs/word/RDK-408S制冷功率拟合_论文正文_按方法编排版_补充最小二乘与正则化.docx)导出，覆盖取点、多项式回归、插值、正则化与加权、各方法比较和代码附录。
- [初版 LaTeX 源稿](outputs/latex)可独立复编。在 `outputs/latex` 中创建 `../run_records/latex` 后，用 XeLaTeX 连续编译两次。

```sh
xelatex -output-directory=../run_records/latex main.tex
xelatex -output-directory=../run_records/latex main.tex
```
