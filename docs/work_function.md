# 功函数图

打开 **Analysis → Work function…**。无需先载入结构。如果画布上已经打开 LOCPOT，分析窗口直接使用内存中的网格。

| 输入 | 可选来源 |
| --- | --- |
| 电势曲线 | 选择 **LOCPOT…**，或选择 **PLANAR_AVERAGE.dat…** 读取前两列，分别为距离（Å）和电势（eV） |
| 费米能级 | 自动查找电势文件旁的 `OUTCAR`，或点击 **OUTCAR…** 另选文件，也可直接在框内输入 eV |

请使用**同一次计算**的费米能级。LELE 取 OUTCAR 最后一个 `E-fermi`，允许手动覆盖。使用 LOCPOT 时，若 OUTCAR 中包含结构信息，会核对原子、晶胞及末帧坐标。DAT 和输出节选可能缺少这些信息。几何一致也不能保证计算设置相同。

输入齐全后，图中标出真空参考、费米能级和 **Φ = E_vac − E_F**。缺少费米能级时仅显示电势预览，**Save work function…** 不可用。数值 0 是有效的手动输入。更换电势源后需要重新提供或读取费米能级。

## 检查真空层

1. LOCPOT 默认对每个 ab 平面的全部网格点取平均，横坐标为从第一个平面起算的法向距离。晶胞倾斜时使用垂直层距。电势单位为 eV，周期末端不重复第一层。两个自旋通道默认用第一个，也可选第二个或两者均值。非共线计算只取标量电势。
2. 查看橙色色带所在的位置。**Automatic interval** 使用与 `plot_wf.py` 相同的方法，在平滑后的曲线上找电势较高且变化较小的区域。若表面两侧不等价，请取消勾选，分别输入两侧的真空区间，得到各自的功函数。
3. **Smoothing** 默认 21 点，设为 1 关闭平滑。真空能级取该区间内平滑值的均值。**Show smoothed curve** 只改变曲线显示。
4. 检查区间内原始数据的极差和线性拟合斜率。极差大于 0.05 eV、斜率绝对值大于 0.01 eV/Å、区间短于 1 Å 或少于 3 个点时，窗口会提示检查。平滑前后均值差超过 0.05 eV 时也会提示。这些是 LELE 的提示阈值，不能证明该区域是真空。真空势持续倾斜时，检查真空层、表面偶极及计算设置。

## 导出与试用

**Export planar data…** 可输出脚本能直接读取的两列 DAT 或包含平滑值和取样标记的 CSV。**Save work function…** 支持 SVG、PDF 和 PNG 等格式。可调整标题、字号和 Y 轴范围。DPI 适用于位图。

源码包内 `examples/synthetic_work_function/PLANAR_AVERAGE.dat` 和相邻的 `OUTCAR` 是人工生成的界面测试数据，默认结果为 **4.250 eV**。

## Work function

Use **Analysis → Work function…** to combine a planar potential with the last Fermi energy in an OUTCAR or a manual value in eV. The current LOCPOT can be reused without reloading. A standalone LOCPOT or VASPKIT table can be selected directly. Changing files resets the energy and vacuum interval. Check that the inputs belong to the same run.

Automatic selection applies an odd, edge-padded moving average. It takes the longest contiguous interval in the upper 15% of potentials and lower 35% of absolute gradients. Ties go to the rightmost interval. If none qualifies, LELE uses the top 5% of values, marks the individual samples and displays a warning. Use separate manual intervals for inequivalent faces. Check that the chosen vacuum region is free of charge and electric field. Smoothing cannot remove a physical field.

The synthetic pair in `examples/synthetic_work_function/` gives a 5.000 eV reference and a 0.750 eV Fermi energy. These numbers are for testing only.

Further reading · [VASP LOCPOT](https://vasp.at/wiki/LOCPOT) · [VASP work functions](https://vasp.at/wiki/Computing_the_Workfunction)
