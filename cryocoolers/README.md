# 三种制冷机的统一模块

| 模块 | 级数 | 原厂 PDF 取点结果 | 默认归档模型 |
| --- | ---: | --- | --- |
| [RDK-408S](RDK-408S/) | 2 | [50 Hz](RDK-408S/README.md#50-hz) · [60 Hz](RDK-408S/README.md#60-hz) | 50 Hz 一级三次、二级二次，60 Hz 两级二次 |
| [RDK-400B](RDK-400B/) | 1 | [50 Hz](RDK-400B/README.md#50-hz) · [60 Hz](RDK-400B/README.md#60-hz) | [原厂线段直读](../new_maps/README.md#rdk-400b-单级图)，PCHIP 仅作对照 |
| [RDE-418D4](RDE-418D4/) | 2 | [50 Hz](RDE-418D4/README.md#50-hz) · [60 Hz](RDE-418D4/README.md#60-hz) | 一级四次、二级三次 |

双级机取点表列出原厂等负荷线交点的两级温度和负荷。单级 RDK-400B 取点表列出原厂标记点的一级温度和负荷。

| 目录 | 内容 |
| --- | --- |
| `configs` | 原厂来源、页码、图谱条件、PDF SHA-256 和坐标标定 |
| `data/raw` | 原厂容量图 PDF |
| `data/interim` | 原厂曲线的数字化顶点 |
| `data/processed` | 分频率 PDF 取点表、拟合样本和等负荷线交点 |
| `outputs/models` | 分频率的模型系数、有效域和可用的候选系数 |
| `outputs/metrics` | 重建误差、留出误差汇总、逐点预测、正算及反解样例 |
| `outputs/figures` | 静态图谱、留出误差图和离线交互图 |
| `outputs/qa`、`outputs/run_records` | 数字化检查、模型稳定性检查、来源及文件校验和 |

## 双级机拟合数据

- [各阶误差 CSV](fit_comparison.csv) 按机型、频率和级别列出一至五次等权多项式。筛选 `selected_for_module=True` 可查看当前发布的 8 组拟合结果。`interior_rmse_W`、`boundary_rmse_W` 和 `reconstruction_rmse_W` 分别为内部整线留出、边界整线留出和全图重建误差，单位均为 W。选阶只比较内部整线留出误差。
- [发布系数 CSV](fit_coefficients.csv) 每行代表一个多项式项。先按 `machine`、`frequency_Hz` 和 `stage` 筛选，再把各行的 `coefficient × T₁^T1_power × T₂^T2_power` 相加。两个温度直接使用 K，无需标准化，结果为 W。原厂查线、插值和低温判区另按[取值规则](../docs/limitations.md)处理。

## 统一字段

- 温度以 K 为单位，制冷功率以 W 为单位。拟合样本中的 `load_W` 是 `stage` 对应的标注功率。
- 双级机的原厂曲线表以 `load_W` 标记等负荷线。单级机的 `Q_W` 是原厂温度–功率曲线的纵坐标，`T2_K` 留空，交点表保留列名。
- `observed_W` 和 `predicted_W` 分别是留出标签和预测功率，残差为预测减标签。RDK-400B 的对照模型按原厂标记留点，直读方法不参与留点训练，双级机按等负荷线留出。样本数量、覆盖率和图谱边缘误差可在汇总表中查看。
- `selected_method_by_stage` 和 `parameters_by_stage` 按级次给出所用方法和参数，`solver_examples.json` 使用同一组参数。RDK-408S 的模块与离线交互图均按频率选阶。验证表的 `selected_for_module` 标出各级所用模型对应的误差，其他行保留候选方法的验证结果。
- 双级机的误差图显示各留出线的平均残差和沿线标准差。灰色带标出留出最低或最高负荷线的外推测试。

## 重新生成

从项目根目录安装现有项目依赖后运行以下命令。打包器读取原厂 PDF 和各机型已有的计算结果，核对源文件后生成同构目录。

```sh
python scripts/build_cryocooler_modules.py
```

从 PDF 重新拟合时，先运行 `python scripts/run_pipeline.py`、`python scripts/plot_loadmap.py --stage1-cubic`、`python scripts/build_interactive_loadmap.py` 和 `python new_maps/build_maps.py`，再运行打包命令。RDK-408S 的原厂 PDF 与数字化表位于本模块的 `data/`，标定核验位于仓库的 [`outputs/qa/rdk408s_digitization/`](../outputs/qa/rdk408s_digitization/)。[取点和拟合流程](../docs/cryocooler_workflow.md)
