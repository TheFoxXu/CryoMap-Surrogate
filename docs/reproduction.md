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

## 从 PDF 重新生成文件

以下命令会更新工作目录中的数据、图件和模型。请在 Git 仓库根目录依次运行。完整测试需要 Node.js。

```sh
python scripts/run_pipeline.py
python scripts/plot_loadmap.py
python scripts/plot_loadmap.py --stage1-cubic
python scripts/build_interactive_loadmap.py
python new_maps/build_maps.py
python scripts/build_cryocooler_modules.py
python -m pytest
```

冻结依赖在 macOS ARM64 和 Python 3.11 上运行过。若 Windows 上缺少某个冻结版本的二进制轮子，可直接用 `python -m pip install -e ".[test]"` 解析兼容依赖。主流程会核验原厂 PDF 的 SHA-256，使用仓库内 PDF 即可离线运行，也可通过 `--local-pdf` 传入校验和相同的文件。[环境快照](../outputs/run_records/run_manifest.json)

- `python scripts/run_pipeline.py --digitize-only` 只重建数字化数据。采样数、随机种子和蒙特卡洛次数可通过 `--config` 指定。[默认配置](../configs/default.yaml)
- `python scripts/inspect_calibration.py 60` 生成原厂 PDF 路径与分段的离线查看器。[校准配置](../configs/calibration.yaml)
- 修改 RDK-408S 图谱数据或模板后，运行 `python scripts/build_interactive_loadmap.py` 生成原版单文件 HTML 和 ZIP。运行 `python new_maps/build_maps.py` 生成新机型计算结果及三机型 HTML。

## 三机型 Loadmap 正算

需要和网页对照时，使用 [predict_operating_load](../src/cryocooler/operating.py)。温度单位为 K，负荷单位为 W。双级机按级查找最近的原厂曲线，RDK-408S 容差为 0.001 K，RDE-418D4 为 0.10 K。域内未命中曲线的级别用该机型的发布模型计算。

```python
from cryocooler import LowTemperatureLimits, predict_operating_load

result = predict_operating_load("RDK-408S", 50, 25, 14.3)
# 区域 A，Q1_W = 0，Q2_W ≈ 13.60；原始值见 Q1_raw_W 和 Q2_raw_W
neighbor = predict_operating_load("RDE-418D4", 50, 28.682, 3.2)
# 区域 A，Q1_W = 0，Q2_W ≈ 0.815，二级来源为 neighbor_estimate
print(neighbor["status"], neighbor["sources"], neighbor["warnings"])
single = predict_operating_load("RDK-400B", 50, 30)  # 原厂线段 49.658 W
print(single["Q1_W"], single["sources"])
restricted = predict_operating_load(
    "RDE-418D4", 50, 30, 1.5,
    limits=LowTemperatureLimits(max_T1_offset_K=4, max_T2_offset_K=1),
)
```

在线、离线和 Python 正算共用归档数据和默认限值。修改[低温外推配置](../configs/low_temperature.json)后，启动新的 Python 进程并重建 HTML。在线汇总页发布的是同一份离线汇总 HTML。

```sh
python new_maps/build_maps.py --low-temperature-preview
python scripts/plot_low_temperature_regions.py
python -m pytest
```

完整测试使用 Node.js 执行生成 HTML 内嵌的 JavaScript，并对照原版数值。

示例中的 RDE-418D4 工况会返回 `Q2_boundary_model_conflict`，表明拟合边界与原始回归值的判断存在冲突。请保留该警告，结合原始值和邻线估算来源解读 0.815 W。查看 [低温估算边界](limitations.md#低温侧域外估算预览) 和 [工况对照](low_temperature_validation.md)。返回值中的 `Q1_raw_W`、`Q2_raw_W` 保留原始计算值，`Q1_W`、`Q2_W` 为按区域规则处理后的结果。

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
