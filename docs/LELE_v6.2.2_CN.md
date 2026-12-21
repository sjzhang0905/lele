# LELE 6.2.2 使用说明

## F11 隐藏或恢复面板

显示结构时按 **F11**，菜单、左侧栏和底部面板会隐藏。标题栏与窗口控制按钮保留，普通窗口和最大化窗口都保持当前状态。再按 **F11** 恢复面板，保留视角、选区、标签页和分隔条布局。隐藏面板期间仍可移动、缩放、最大化或还原主窗口。

**Ctrl+A** 全选、**Ctrl+I** 反选、**Ctrl+S** 保存 PNG 等快捷键仍可用。按 **Alt+A** 会恢复面板并打开 Analysis，按 **Alt+O** 或 **Alt+P** 会直接显示 Atoms 或 Appearance。**Alt+S** 仍留给外部截屏工具。

## Analysis 菜单

| 子菜单 | 包含的功能 |
| --- | --- |
| NEB | VASP NEB from loaded outputs、VASP SSNEB from loaded outputs、CP2K NEB path |
| Spectra | IR / Raman / UV-Vis spectra、NMR spectrum / shielding table、Simulate powder XRD |

各项的文件要求保持不变。振动筛选和指定 QE 声子参考结构仍放在 Analysis 主菜单。

## 只统计选中的 Ni–O 键

1. 在画布上选中 1 个 Ni 和 6 个 O，打开 **Analysis → Bond-length statistics**。
2. 将 **Endpoint 1** 设为 Ni，**Endpoint 2** 设为 O。
3. 点击任意一行的 **Use selected atoms** 一次。两个端点分别显示 **1 selected** 和 **6 selected**。若六条距离都在设定范围内，且未启用其他过滤条件，表格会列出 6 条 Ni–O 距离。
4. 可继续调节 **Minimum** 和 **Maximum**，或勾选 **Only bonds from current bonding rules and edits**，只保留按当前成键规则和手动编辑认定的键。统计摘要和 CSV 都使用筛选后的表格。

点击表格中的一行，可在画布上定位一对原子。此时窗口仍保留原选区。若要换一组选区，在源画布上重新选择并再次点击 **Use selected atoms**。点击 **Clear selection filter** 恢复按元素统计，距离范围和成键条件仍然生效。

- 只选一个原子时，按钮仅指定所在行的端点。另一个端点仍可使用整个元素或指定编号。将编号设回 0 即可恢复 **All of element**。
- 选中多个原子时，两端都必须来自选区。若选区缺少某个端点元素，结果为 0。选中周期副本时，以选中的实际副本计算相对晶格平移。相同的原子对和相对平移只计一次。
- 统计窗口使用打开时的结构快照。若已编辑结构并希望测量新坐标，请重新打开统计窗口。

### 可复现示例

打开 [Ni–O 筛选示例](../verification/v6.2.2/NiO_selection.xyz)。这是用于检查筛选的人工坐标。保留默认的 0–3 Å 范围，不勾选成键限制。选择 Ni 和 O 两种元素时，全结构有 8 条符合范围的距离。选中第 1 至 7 号原子，点击 **Use selected atoms**，结果为 6 条，平均值为 2.05000 Å。未选中的第 8 至 10 号原子不会进入统计。

![选区内的 6 条 Ni–O 距离及统计摘要](LELE_v6.2.2_NiO.png)
