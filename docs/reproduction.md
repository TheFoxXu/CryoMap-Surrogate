# 安装、计算与复算

[返回首页](../README.md) · [Notebook 学习顺序](../notebooks/README.md) · [研究结果索引](../outputs/README.md)

## 安装环境

在仓库根目录，用 Python 3.11 建立虚拟环境。

```sh
python -m venv .venv
```

macOS 使用 `source .venv/bin/activate` 激活。Windows PowerShell 使用 `.venv\Scripts\Activate.ps1`。

```sh
python -m pip install -r requirements.txt
python -m pip install -e ".[test]"
python -m pip install ipykernel  # 运行 Notebook 时需要
```

只学习提取与拟合时，安装到这里即可。按[笔记本指南](../notebooks/README.md)选择内核。

## 统一构建入口

在仓库根目录运行 [Makefile](../Makefile)。默认优先使用本地 `.venv/bin/python`。没有 Make 时，网页生成可直接运行 `python -m cryocooler.viewer`，完整复算见下一节。

| 命令 | 使用场景 | 输出 |
| --- | --- | --- |
| `make web` | 改三机型页面、样式、计算逻辑或低温配置 | 三份单机页、汇总页及 [离线 ZIP](../outputs/figures/low_temperature/loadmaps.zip) |
| `make rebuild` | 修改原厂数据、标定或拟合方法 | 从 PDF 重新生成数据、模型、图件、误差表、系数表和网页 |
| `make test` | 验证计算和生成结果 | 执行 pytest，跨语言对照需要 Node.js |

[网页构建模块](../src/cryocooler/viewer.py) 通过 `OperatingMap` 读取 [机型归档](../cryocoolers/)。双级机使用原厂曲线与发布模型，单级机使用原厂线段与标记表。各机型的 `outputs/models/viewer_layout.json` 保存坐标轴范围、示例点和制图标注，随研究流程生成。已有 HTML 无需参与计算或构建。

日常只编辑 [网页模板](../web/loadmap_template.html)、[样式](../web/loadmap.css) 和 [浏览器计算函数](../web/operating_load.js)。汇总页可作为在线入口，也可离线打开。历史 RDK-408S [研究页模板](../web/loadmap_viewer.html) 仍单独保留，用于复算和版本对照。

## 从 PDF 重新生成文件

以下命令会更新工作目录中的数据、图件和模型。请在 Git 仓库根目录依次运行。运行 `make rebuild` 可按顺序重建模型、数据表、网页和离线包。以下是等价的分步命令及 Python 验证。

```sh
python scripts/run_pipeline.py
python scripts/plot_loadmap.py
python scripts/plot_loadmap.py --stage1-cubic
python scripts/build_interactive_loadmap.py
python new_maps/build_maps.py --studies-only
python scripts/build_cryocooler_modules.py
python -m cryocooler.viewer
python -m pytest
```

冻结依赖在 macOS ARM64 和 Python 3.11 上运行过。若 Windows 上缺少某个冻结版本的二进制轮子，可直接用 `python -m pip install -e ".[test]"` 解析兼容依赖。主流程会核验原厂 PDF 的 SHA-256，使用仓库内 PDF 即可离线运行，也可通过 `--local-pdf` 传入校验和相同的文件。[环境快照](../outputs/run_records/run_manifest.json)

- `python scripts/run_pipeline.py --digitize-only` 只重建数字化数据。采样数、随机种子和蒙特卡洛次数可通过 `--config` 指定。[默认配置](../configs/default.yaml)
- `python scripts/inspect_calibration.py 60` 生成原厂 PDF 路径与分段的离线查看器。[校准配置](../configs/calibration.yaml)
- 修改 RDK-408S 图谱数据或模板后，运行 `python scripts/build_interactive_loadmap.py` 生成原版单文件 HTML 和 ZIP。要同步研究数据、机型归档和三机型 HTML，运行 `make rebuild`。

## 三机型 Loadmap 正算

需要和网页对照时，使用 [predict_operating_load](../src/cryocooler/operating.py)。温度单位为 K，负荷单位为 W。双级机按级查找最近的原厂曲线，RDK-408S 容差为 0.001 K，RDE-418D4 为 0.10 K。域内命中曲线时直接取原厂标注值。

`predict_operating_load` 和 `OperatingMap.predict_load` 默认使用 `method="interpolate"`。双级机插值时可从 `spans` 查看各级的邻线端点和比例。缺少邻线支持时该级冷量为 `None`，请检查 `sources` 和 `warnings`。选择 `method="fit"` 可对照网页拟合法。**旧脚本复算需加 `method="legacy"`**，特别是 RDK-408S 50 Hz 低温域外的平滑过渡。RDK-400B 的原厂直读规则不受选项影响。

```python
from cryocooler import LowTemperatureLimits, predict_operating_load

result = predict_operating_load("RDK-408S", 50, 25, 14.3)
# 默认插值超出二级邻线范围，Q1_W = 0，Q2_W = None
legacy = predict_operating_load("RDK-408S", 50, 25, 14.3, method="legacy")
# 区域 A，Q1_W = 0，Q2_W ≈ 13.60；原始值见 Q1_raw_W 和 Q2_raw_W
neighbor = predict_operating_load("RDE-418D4", 50, 28.682, 3.2)
# 区域 A，Q1_W = 0，Q2_W ≈ 0.815，二级来源为 neighbor_estimate
fit = predict_operating_load("RDE-418D4", 50, 28.682, 3.2, method="fit")
# 同一工况拟合法 Q2_W ≈ 0.523
print(neighbor["status"], neighbor["sources"], neighbor["warnings"])
single = predict_operating_load("RDK-400B", 50, 30)  # 原厂线段 49.658 W
print(single["Q1_W"], single["sources"])
restricted = predict_operating_load(
    "RDE-418D4", 50, 30, 1.5,
    limits=LowTemperatureLimits(max_T1_offset_K=4, max_T2_offset_K=1),
)
```

在线、离线和 Python 正算共用归档数据和默认限值。修改[低温外推配置](../configs/low_temperature.json)后，启动新的 Python 进程并重建 HTML。线上和离线版的机型数据应完全相同。

```sh
python -m cryocooler.viewer
python scripts/plot_low_temperature_regions.py
python -m pytest
```

完整测试使用 Node.js 执行生成 HTML 内嵌的 JavaScript，并对照原版数值。

示例中的 RDE-418D4 工况二级三次式原值约 0.523 W，按邻线估算得到 0.815 W。查看 [低温估算边界](limitations.md#低温侧域外估算预览) 和 [工况对照](low_temperature_validation.md)。返回值中的 `Q1_raw_W`、`Q2_raw_W` 保留原始计算值，`Q1_W`、`Q2_W` 为按区域规则处理后的结果。

## RDK-408S 研究用命令行与 API

下列接口默认两级二次回归，可用于比较候选模型或反求温度。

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

检查返回的 `status` 和 `warnings`。正向计算支持 `poly1` 至 `poly5` 以及 `linear_nd`、`clough_tocher` 和 `rbf`。散点插值还受交点凸包限制。反解支持多项式对，出现多解时可在 `solutions` 中查看可用根。`CapacityMap(frequency, model_directory=...)` 可加载迁移后的模型目录。[API 实现](../src/cryocooler/api.py)
