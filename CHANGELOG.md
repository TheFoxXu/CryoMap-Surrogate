# 更新记录

## 低温侧域外估算预览 · 2026-12-08

- 双级机支持有界的 A、B、C 区估算。各机型和频率使用各自的零负荷线，返回原始回归值、可用冷量、归零标记及符号冲突警告。
- RDK-400B 在可配置的低温范围内返回 0 W，图谱内沿用 PCHIP。
- 新增本地交互图、50 Hz 五台机组汇总和独立的 50／60 Hz 查询。Python 正算入口为 `cryocooler.predict_operating_load`。
- 记录了典型工况的新旧结果、零负荷边界连续性检查及工程近似的适用范围。

[本地预览与 API](README.md#低温侧域外估算预览) · [对照结果](docs/low_temperature_validation.md)
