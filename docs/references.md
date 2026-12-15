# 来源

## 原厂图谱

三款图谱均为 SHI Cryogenics Group 的 F-50 压缩机工况，包含 50 Hz 和 60 Hz。下表的标定文件中记录了原始文件名和 SHA-256。

| 机型 | 图纸日期 | 氦气管线 | 归档与校验 |
| --- | --- | --- | --- |
| RDK-408S | 2021-01 | 6 m | [PDF](../cryocoolers/RDK-408S/data/raw/capacity_map.pdf) · [标定](../cryocoolers/RDK-408S/configs/calibration.yaml) |
| RDE-418D4 | 2019-12 | 20 m | [PDF](../cryocoolers/RDE-418D4/data/raw/capacity_map.pdf) · [标定](../cryocoolers/RDE-418D4/configs/calibration.yaml) |
| RDK-400B | 2019-08 | 20 m | [PDF](../cryocoolers/RDK-400B/data/raw/capacity_map.pdf) · [标定](../cryocoolers/RDK-400B/configs/calibration.yaml) |

- SHI Cryogenics Group. RDK-408S Cold Head Capacity Map (50/60 Hz), 1/21. [原厂矢量 PDF](https://shicryogenics.com/wp-content/uploads/2021/02/RDK-408S_RoHS_Capacity_Map.pdf)

## 相关研究

- Changxu Qiu, Yunwei Shen, Ruize Li, Tongfei Wu, Bo Wang, Qinyu Zhao, Zhihua Gan. Multi-objective optimization of cooling capacity and input power of precooled JT cryocooler working at liquid helium temperature. International Journal of Refrigeration 173, 18–28 (2025). [DOI](https://doi.org/10.1016/j.ijrefrig.2025.01.035)

此文仅作方法背景，未独立核验全文中的拟合推导与系数。项目按机型从各自的原厂 PDF 提取数据并重新计算模型参数。

## 第三方材料许可

- 厂家性能图及其原始标注归 SHI Cryogenics Group。仓库附上有来源标识的原图，供模型溯源与复算。
- 离线曲面和校准查看器使用 Plotly.js，分发文件保留上游声明。 [MIT 许可证](../outputs/figures/PLOTLY-LICENSE.txt)
