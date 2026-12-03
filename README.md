# CryoMap-Surrogate

本项目研究 RDK-408S 双级制冷机，从 SHI 原厂矢量 PDF 分别提取 50 Hz、60 Hz 图谱，比较插值与 1–5 阶多项式，并提供二次基准的正反向求解。原厂配置为单个 RDK-408S 双级冷头、F-50 压缩机、6 m 氦气管路。

[论文 Word](outputs/word/RDK-408S制冷功率拟合_论文正文.docx) · [论文 PDF](outputs/pdf/RDK-408S制冷功率拟合.pdf) · [中文研究报告及英文摘要](outputs/reports/research_report.md) · [数据字典](docs/data_dictionary.md) · [方法](docs/methodology.md) · [适用范围](docs/limitations.md) · [参考文献](docs/references.md)

## 运行

在项目根目录使用 Python 3.11。下列命令中的 `python` 指向已激活的虚拟环境。macOS 运行 `source .venv/bin/activate`，Windows PowerShell 运行 `.venv\Scripts\Activate.ps1`。

```sh
python -m venv .venv
python -m pip install -r requirements.txt
python -m pip install -e ".[test]"
python scripts/run_pipeline.py
python -m pytest
```

提供的环境快照在 macOS ARM64 和 Python 3.11 上实际运行。Windows 需要相应平台的二进制轮子，若冻结版本不可用，可先用 `python -m pip install -e ".[test]"` 解析兼容依赖。运行记录写入 `outputs/run_records/run_manifest.json`。流程从校验 PDF 开始，离线时可用仓库内 PDF，或通过 `--local-pdf` 指定 SHA-256 一致的文件。

`python scripts/run_pipeline.py --digitize-only` 仅重建数据。可复制 `configs/default.yaml` 修改每条线的采样数、随机种子、蒙特卡洛次数等参数，再通过 `--config` 指定。曲线序号映射在 `configs/calibration.yaml`。用 `python scripts/inspect_calibration.py 60` 生成离线悬停查看器，检查原图上的 PDF 路径及分段。

## 正向与反向 API

```python
from cryocooler import predict_load, predict_temperature

loads = predict_load(T1=55, T2=12, frequency=50)
temperatures = predict_temperature(Q1=60, Q2=8, frequency=60)
linear = predict_load(T1=55, T2=12, frequency=50, model="linear_nd")
```

温度单位 K，负荷 W，频率 Hz。默认 `poly2`。正向也接受 `poly1`–`poly5`、`linear_nd`、`clough_tocher`、`rbf`，反向支持拟合后的多项式对。检查 `status` 和 `warnings`。对图谱外的点返回空负荷。插值另需在温度交点凸包内。域内的超标注范围负荷保留原值及警告。反解若发现多解，顶层温度为空，所有可用根列于 `solutions`。角点可能存在于原厂图中，但在代理中找不到精确域内根。

`CapacityMap(frequency, model_directory=...)` 可以读取迁移后的 `outputs/models`。加入新模型时实现 `Surrogate` 协议中的批量 `predict` 与 `jacobian`，复用交点或曲线数据和留出协议。

## 命令行稳态模拟

安装项目后，在仓库根目录运行以下命令。脚本读取 `outputs/models` 中已拟合的模型，输出含求解状态和单位的 JSON。温度输入按 T1、T2 排列，热负荷输入按 Q1、Q2 排列。默认使用二次回归，可通过 `--degree` 指定 1–5 阶。

```sh
python scripts/simulate.py --frequency 50 --temperatures 55 12
python scripts/simulate.py --frequency 60 --loads 60 8
```

## 交互式 Loadmap

用浏览器打开[离线 HTML](outputs/figures/18_cubic_stage1_loadmap_interactive.html)，选择频率并输入两级温度。图中的边界和内部等负荷线均为原厂数字化曲线。输入点距该级原厂线不超过配置中的几何容差时，直接读取负荷标注。图谱内的其他点按一级三次、二级二次公式分别计算。页面会标记工况点并显示各级结果来源，展开图下方可查看拟合系数。

修改数据或显示样式后，在项目根目录运行 `python scripts/build_interactive_loadmap.py` 重新生成页面。

## 产出位置

| 路径 | 内容 |
| --- | --- |
| [data/raw](data/raw) | SHA-256 核验过的官方 PDF |
| [data/interim](data/interim) | 路径与标定清单、细分收敛、曲线中心线、校准查看器 |
| [data/processed](data/processed) | 每个频率的交点及分级曲线样本 |
| [outputs/word](outputs/word) | 可编辑的 Word 论文正文及代码附录 |
| [outputs/pdf](outputs/pdf) | 论文 PDF 成稿 |
| [outputs/latex](outputs/latex) | 可编辑的 LaTeX 源稿、样式和插图 |
| [outputs/reports](outputs/reports) | 中文研究报告、英文摘要及[一阶拟合与误差棒分析](outputs/reports/linear_fit_comparison.md) |
| [outputs/models](outputs/models) | JSON 模型包、物理系数和 Monte Carlo 系数样本 |
| [outputs/metrics](outputs/metrics) | 回归与插值误差、留线预测、采样密度、局部趋势和求解记录 |
| [outputs/figures](outputs/figures) | 英文图件含[一阶与二阶对照误差棒](outputs/figures/16_linear_fit_errorbars.pdf)，两级交互曲面附 HTML |
| [outputs/qa](outputs/qa) | 图件质量检查和交付复核 |
| [outputs/run_records](outputs/run_records) | 已验证的环境清单。运行日志和编译文件在本地生成 |

过程代码在 [src](src)、[scripts](scripts) 和 [notebooks](notebooks)，参数与校准在 [configs](configs)，测试在 [tests](tests)。Agent 的项目说明集中在 [codex](codex)。

交互曲面的 HTML 与同目录的 `plotly.min.js` 一起保留可离线使用。图 01 的 PDF 为原厂矢量文件，PNG/SVG 为等比例转换。科研图的标注用英文。

在 `outputs/latex` 下用 XeLaTeX 编译两遍，编译文件写到 `outputs/run_records/latex`。Windows 上也可先手动建立编译目录。

```sh
mkdir -p ../run_records/latex
xelatex -output-directory=../run_records/latex main.tex
xelatex -output-directory=../run_records/latex main.tex
```

## 复算核对

原厂 PDF、模型选择和技术限制见[研究报告](outputs/reports/research_report.md)。每个频率应生成 16 个交点，两级各 200 个曲线取样点。用两组 JSON 模型包的二次系数和误差 CSV 中的二次全曲线结果核对复算。数值、路径与排版的已测范围见[交付复核](outputs/qa/verification.md)。

Word 与 PDF 是归档成稿，PDF 由 LaTeX 源稿编译得到。Python 流程重建研究数据、模型、误差表、图件和 Markdown 报告。第三方来源见[参考与许可](docs/references.md)。
