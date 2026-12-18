# 在 VS Code 中复核原厂取点和拟合

[返回首页](../README.md) · [安装 Python 环境](../docs/reproduction.md) · [下载脚本与原厂 SHA-256](../scripts/download_data.py)

首次阅读建议从 **[00 · 从原厂 PDF 到制冷量](00_loadmap_walkthrough.ipynb)** 开始。GitHub 可以直接查看保存的结果。要修改频率或检查变量，请在本地运行。

1. 用 VS Code 打开仓库根目录，安装 Python 和 Jupyter 扩展。在已安装项目依赖的环境中安装 `ipykernel`。
2. 打开 00，点击右上角 **Select Kernel**，选项目的 `.venv`。按 **Shift + Enter** 逐格执行。
3. 默认 `HZ = 50`。改为 60 后从头运行全部单元格。默认校验本地文件，将 `CHECK_WEB` 设为 True 可下载 RDK-408S 官网文件并比较哈希。
4. 末节固定核对三种机型、两个频率的 1,900 行双级拟合样本、231 条单级线段、16 个单级标记和发布参数。若出现断言错误，先检查原厂文件、标定表和依赖版本。

## 跟踪 50 Hz 一级 40 W

| 在 00 中查看 | 程序读到或计算出什么 | 人工确定的内容 |
| --- | --- | --- |
| 第 2–3 节 | 文字框、路径序号、颜色、线宽和绘图指令 | 50 Hz 面板所在位置，以及文字、级别与路径的对应关系 |
| 第 4–5 节 | 从控制点展开曲线，用刻度做线性标定 | 外框、刻度路径、温度范围，以及叠图是否吻合 |
| 第 6–7 节 | 计算归一化弧长，取样并求解最小二乘系数 | 每线样本数与各级多项式阶数 |
| 第 8–9 节 | 计算重建与整线留出误差，比较归档参数 | 判断误差能否满足实际用途 |

[标定表](../configs/calibration.yaml)中的 `[1, 40, 78, 0, 3]` 表示一级、40 W、路径 78、取第 0 至第 2 段。运行第 2 节后，可在新单元格查看原始记录。

```python
for word in words:
    if word[4] == "40W":
        print(word[:5])  # 同一页的两幅图各有一个 40 W 标签

for index, item in enumerate(paths[78]["items"][0:3]):
    print(index, item[0], *item[1:])  # 依次为 c、c、l
```

这个编号仅适用于当前 PDF 的 50 Hz 面板。60 Hz 的一级 40 W 使用路径 115。文字数量和线型检查无法排除两条曲线标反的情况，请对照 [50 Hz 叠图](../outputs/figures/50hz/png/02_digitization_overlay.png) 和 [60 Hz 叠图](../outputs/figures/60hz/png/02_digitization_overlay.png)。

## 按问题继续阅读

| 笔记本 | 适合回答的问题 |
| --- | --- |
| [01 · PDF 结构](01_pdf_analysis.ipynb) | 文件、页数、图元数量和坐标范围是否符合预期？ |
| [02 · 数据提取](02_data_extraction.ipynb) | 两级曲线交点和沿线拟合样本分别怎样生成？ |
| [03 · 二次回归](03_polynomial_regression.ipynb) | 如何展开两级二次方程、正算与反解？查看发布版分频率拟合请回到 00。 |
| [04 · 模型验证](04_model_validation.ipynb) | 如何阅读二次回归留出指标和采样密度对比？ |

[原厂中心线](../cryocoolers/RDK-408S/data/interim/source_curves.csv)按顶点记录曲线。[拟合样本](../cryocoolers/RDK-408S/data/processed/fit_samples.csv)每行只有一个已知负荷。[交点表](../cryocoolers/RDK-408S/data/processed/intersections.csv)每行同时给出两级负荷。
