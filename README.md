<p align="center">
  <img src="docs/images/cryomap.svg" width="78" height="78" alt="">
</p>

<h1 align="center">CryoMap</h1>

<p align="center">
  输入冷头温度，查询稳态制冷量。<br>
  基于 SHI 原厂性能图，支持三款制冷机、两种频率和五台机组汇总。
</p>

<p align="center">
  <strong><a href="https://thefoxxu.github.io/rdk408s-loadmap/">打开在线图谱 ↗</a></strong>
  &nbsp; · &nbsp; <a href="outputs/figures/low_temperature/loadmaps.zip?raw=true">下载离线版</a>
  &nbsp; · &nbsp; <a href="notebooks/00_loadmap_walkthrough.ipynb">运行 Notebook</a>
</p>

<a href="https://thefoxxu.github.io/rdk408s-loadmap/">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="docs/images/loadmap-preview-dark.png">
    <img src="docs/images/loadmap-preview-light.png" width="100%" alt="CryoMap 在线图谱，RDK-408S 在 50 Hz、55 K 和 12 K 下的查询示例">
  </picture>
</a>

<p align="center"><sub>RDK-408S　·　50 Hz　·　拟合法　·　一级 55 K → 52.21 W　·　二级 12 K → 12.57 W</sub></p>

## 查询制冷量

在[在线图谱](https://thefoxxu.github.io/rdk408s-loadmap/)选择机组，输入温度或点击曲线图即可读数。页面跟随系统切换浅色和深色。每台机组独立选择 **50 Hz / 60 Hz**，默认 50 Hz。图谱只切换当前机组，汇总表按各台实际频率和输入温度计算。

双级机每台独立选择**插值法**（默认）或**拟合法**，域内外均生效。插值时图上标出两端和工况点，图下列出温差比例与冷量算式。缺少邻线时显示「—」。低温域外选择拟合时，负值归零并提示。RDK-400B 固定原厂直读。

[五台机组汇总表](https://thefoxxu.github.io/rdk408s-loadmap/#fleet-summary)按实际输入温度加总。实际平均温度为组内对应冷头温度的算术平均值，缺一项就显示「—」。冷量仍按各台读数求和。

| 温区 | 计入冷头 | 机型 |
| --- | --- | --- |
| **30 K** | 第 1–5 台一级 | 全部机型 |
| **10 K** | 第 4、5 台二级 | RDK-408S |
| **3.2 K** | 第 1、3 台二级 | RDE-418D4 |

> [!NOTE]
> 原厂图外的低温估算尚未经实机验证。请查看每级读数来源和警告，特别留意邻线支持范围和负值归零提示。[适用范围](docs/limitations.md) · [区域图与工况对照](docs/low_temperature_validation.md)

<details>
<summary><strong>离线使用与 Python 调用</strong></summary>

解压[离线包](outputs/figures/low_temperature/loadmaps.zip?raw=true)后，用浏览器打开 <code>combined_loadmap_50hz.html</code>。文件名保留了最初的频率，实际可切换 50 Hz 和 60 Hz。

[汇总页 HTML](outputs/figures/low_temperature/combined_loadmap_50hz.html) · [RDK-408S](outputs/figures/low_temperature/RDK-408S.html) · [RDE-418D4](outputs/figures/low_temperature/RDE-418D4.html) · [RDK-400B](outputs/figures/low_temperature/RDK-400B.html)

[安装环境](docs/reproduction.md)后，用 `predict_operating_load` 复算上图。

```python
from cryocooler import predict_operating_load

result = predict_operating_load("RDK-408S", 50, 55, 12, method="fit")
print(result["Q1_W"], result["Q2_W"], result["sources"])
```

**Python 默认已改为网页插值法**（`method="interpolate"`），缺少邻线时该级返回 `None`。上图使用 `method="fit"`。复算旧脚本请显式指定 `method="legacy"`。研究用 `predict_load` 默认对 RDK-408S 两级都做二次回归，因此结果可能不同。

</details>

## 按机型查数据

点击型号查看原厂取点表、曲线图和计算参数。双级机按频率和级别，在一至五次等权多项式中选取内部整线留出 RMSE 最低的模型。418D4 一级在部分区域随温度升高预测冷量反而下降，网页会提示用户对照插值结果。[适用范围](docs/limitations.md)

| 机型 | 原厂数据 | 取点 | 计算方法 | 留出误差 |
| --- | --- | ---: | --- | --- |
| [RDK-408S](cryocoolers/RDK-408S/) | [PDF](cryocoolers/RDK-408S/data/raw/capacity_map.pdf) · [CSV](cryocoolers/RDK-408S/data/processed/fit_samples.csv) | 8 条线 × 50 点 | 50 Hz 一级三次、二级二次，60 Hz 两级二次 | [整线留出](cryocoolers/RDK-408S/outputs/metrics/holdout_summary.csv) |
| [RDE-418D4](cryocoolers/RDE-418D4/) | [PDF](cryocoolers/RDE-418D4/data/raw/capacity_map.pdf) · [CSV](cryocoolers/RDE-418D4/data/processed/fit_samples.csv) | 11 条线 × 50 点 | 一级四次、二级三次 | [整线留出](cryocoolers/RDE-418D4/outputs/metrics/holdout_summary.csv) |
| [RDK-400B](cryocoolers/RDK-400B/) | [PDF](cryocoolers/RDK-400B/data/raw/capacity_map.pdf) · [CSV](cryocoolers/RDK-400B/data/interim/source_curves.csv) | 50 Hz 115 段<br>60 Hz 116 段 | [单级原厂线段直读](new_maps/README.md#rdk-400b-单级图) | [标记点对照](cryocoolers/RDK-400B/outputs/metrics/holdout_summary.csv) |

**双级机拟合数据**　[一至五次拟合误差 CSV](cryocoolers/fit_comparison.csv) · [当前发布模型系数 CSV](cryocoolers/fit_coefficients.csv) · [系数用法](cryocoolers/README.md#双级机拟合数据)

[三机型归档说明](cryocoolers/README.md) · [数据字段与单位](docs/data_dictionary.md) · [原厂来源与许可](docs/references.md)

## 从一条 40 W 曲线开始

打开 [00 · 从原厂 PDF 到制冷量](notebooks/00_loadmap_walkthrough.ipynb)，跟着 RDK-408S 50 Hz 的一级 40 W 曲线走一遍。Notebook 已保存图表与运行结果，也可以[在 VS Code 中逐格运行](notebooks/README.md)。

1. **识别曲线**　PyMuPDF 分别读取文字与矢量路径。[人工标定表](configs/calibration.yaml)将一级 40 W 对应到路径 78。
2. **还原温度**　[提取程序](src/cryocooler/digitize.py)展开两段贝塞尔曲线和一段直线，得到 258 个顶点。用刻度换算温度后，[叠回原图检查](outputs/figures/50hz/02_digitization_overlay.png)。
3. **拟合制冷量**　沿归一化弧长取 50 点，与同级其他负荷线一起[拟合多项式](src/cryocooler/models.py)。每行只标注所在级的负荷。
4. **检验误差**　[整线留出](src/cryocooler/validation.py)每次删除一条完整曲线，重新拟合并预测被删曲线。内部线和边界线分开报告。

这些误差衡量模型复现原厂图的能力。沿线增加采样点不会增加独立实验次数，实机精度仍需稳态测量验证。[验证方法](docs/methodology.md) · [研究代码与图表](outputs/README.md)

## 代码与复算

| 目标 | 入口 |
| --- | --- |
| 生成网页、模型和数据表 | [统一构建入口](docs/reproduction.md#统一构建入口) · [网页源码](web/) · [Makefile](Makefile) |
| 运行 Notebook 或从 PDF 重新生成结果 | [学习顺序](notebooks/) · [环境与复算命令](docs/reproduction.md) · [批处理脚本](scripts/) |
| 查看模型实现、配置和测试 | [Python 源码](src/cryocooler/) · [配置](configs/) · [测试](tests/) |
| 查 RDK-408S 图 16–18 与候选方法 | [研究结果索引](outputs/) · [方法比较](outputs/reports/section5_method_comparison.md) |
| 查看另两款机型的提取过程或增加新机型 | [RDE-418D4 与 RDK-400B 工作目录](new_maps/) · [新机型建模流程](docs/cryocooler_workflow.md) |

[更新记录](CHANGELOG.md)
