# LELE 6.1.0b1 分子分析测试指南

本版以 6.0.6 为基础。Windows 上安装 64 位 Python 3.11 或 3.12，解压整个程序包，双击 `start_windows.bat`。也可以在解压目录下运行 `python -m pip install -e .` 与 `python -m lele`。本次增加的计算使用 NumPy，运行 LELE 无需安装 PySCF、Gaussian、ORCA 或 Multiwfn。

## 一分钟查看示例

用 File → Open 打开配套示例包的 `LELE_molecules.lele`。项目初始显示对硝基苯胺 S2 的电子和空穴。绿色是电子，青蓝色是空穴。

1. 在 Data 选择 `Benzonitrile_WBI.out`，进入 Analysis → Molecular bond orders。选中 C7 和 N8，点 Use selection。先读 Wiberg (NAO)，再切到来自 FCHK 的 Mayer。Show all 会取消原子和阈值筛选。只想标出主要成键时，建议把 Min. |value| 设为 0.5，再勾选 Label filtered pairs on canvas。
2. 在 Data 选择 `pNA_TDA.log`，进入 Analysis → IR / Raman / UV-Vis spectra。勾选 Follow selection 后，点 284 nm 附近或选择第 2 行。橙色虚线标出选中态。切换波长、能量轴均可。每次点击选择横轴上最近的离散跃迁，重叠峰的归属需结合振子强度和表格判断。
3. 点 Transition details 查看打印的有符号系数。两个窗口的行选择会同步。选择 Signed NTO pair，设 Pair 1，点 Show on canvas 调出 S2 主导 NTO。返回 Electron + hole 可查看总密度。
4. 示例中嵌入 S1、S2、S3 的两种密度以及 S2 第一对 NTO。S4–S15 可查看跃迁表。需要新网格时，打开原始输出并提供配套文件。选择 Sources → Choose Molden + .cis 可指定不同名文件。对于已保存的项目，也可取消 Use fields saved in this project 后再指定输入。

## 分子键级

| 数据来源 | 可读取或计算的项目 | 核对方法 |
|---|---|---|
| Gaussian 输出 | NBO 的 Wiberg (NAO) 矩阵，含分栏续表 | 查找 Wiberg bond index matrix in the NAO basis |
| ORCA 输出 | Mayer、Wiberg (Löwdin)、Mulliken overlap | 分别核对 Mayer bond orders、LOEWDIN BOND ORDERS、MULLIKEN OVERLAP CHARGES |
| Gaussian FCHK 或 Molden | 利用闭壳层轨道重建 Mayer、Wiberg (Löwdin) 和 Mulliken overlap | 方法下拉框显示来源文件及 from occupied MOs |

单帧输出会尝试同目录同名的 .fchk、.fch 或 .molden、.molden.input。也可单独打开波函数文件，或用 Add FCHK / Molden 加入几何和原子顺序一致的文件。多帧输出按源行范围读取当前帧。手动加入的轨道须来自同一计算，几何一致不能证明电子态一致。

- 键级表按源结构从 1 编号。点击任意行在原结构上选中该原子对。Use selection 支持一个或两个原子。画布标签只在对应结构上生效，关闭分析窗口后清除。标签不修改成键判据。
- 原始打印值和重建结果分开列出。ORCA 的打印阈值可能省略弱相互作用，未输出的值保持缺失。Mulliken 重叠布居允许为负。按绝对值进行筛选，表格保留正负号。
- Export displayed pairs CSV 导出当前筛选和排序，包含几何距离、定义、来源、行号或重建标记、源文件编号。源编号一列采用打印表的编号，重建数据采用波函数文件的 1 起始原子顺序。
- NBO 的 NAO 与对称 Löwdin 正交化 AO 定义不同。比较不同化合物时应统一分析定义、方法和基组。此版本通过 FCHK 重建 Gaussian 的 Mayer，未实现对任意 Gaussian IOp 输出格式的直接解析。

### 重建公式与限制

设 C 的每一行是一个实分子轨道，S 为归一化 AO 的重叠矩阵。只接受完整、可逆、含虚轨道的方阵以及 2/0 占据。由 C S Cᵀ = I 得 S = C⁻¹ C⁻ᵀ，再按占据构造 P = Cᵀ diag(n) C。程序检查重叠矩阵对角线、条件和电子数。开放壳层、部分轨道、非原子中心或数值病态时，可使用程序已打印的表。相关波函数和自然轨道的真实占据可能不同，重建结果只代表这里使用的闭壳层行列式。

下式对 μ∈A、ν∈B 的 AO 对求和，A 和 B 为两个不同原子。

| 分析量 | 单个 AO 对的贡献 |
|---|---|
| Mayer | (PS)μν (PS)νμ |
| Wiberg (Löwdin) | [(S¹ᐟ² P S¹ᐟ²)μν]² |
| Mulliken overlap | 2 Pμν Sμν |

## 激发态空间分布

两处入口均可使用，分别是 Analysis → Excited-state transitions 和 UV-Vis 谱窗。Show on canvas 生成独立数据项，原始计算保留在 Data。重复选择相同态、相同网格和相同输入时可切回已生成的图。Follow selection 默认为关闭，避免浏览大型计算时自动生成网格。计算较长时可以取消。

### ORCA 自动生成

把同一计算的 .log 或 .out、.cis 和 orca_2mkl 导出的 .molden 或 .molden.input 放到一起。当前实现已用 ORCA 6.1.0 的实数闭壳层单重态 TDA 样例验证。对二进制向量检查文件长度、激发空间、根数、态号、归一化和能量，核对日志中的跃迁系数或权重，以及可用的轨道能量与占据。不同版本、开壳层、完整 TDDFT 的 X/Y、三重态、含 f 及更高角动量的基组或缺少可核对项的输出，建议使用外部 CUBE。程序不直接解码 ORCA 的 .sN.nto 文件。

对单个态的完整 TDA 系数矩阵 X 做奇异值分解 X = U diag(s) Vᵀ。空穴轨道取占据轨道与 U 的组合，电子轨道取虚轨道与 V 的组合，权重为 s²。电子和空穴密度各自对全部 NTO 对的加权平方求和。跃迁表中的打印截断不会截断该求和。Signed NTO pair 显示指定序号的有符号振幅，悬停在结果行查看权重。整体相位有任意性，简并子空间内的单个轨道可以旋转。

### Gaussian 等外部密度

加载带参考结构的激发态输出，选择目标计算和目标行，点 Sources → Link electron + hole CUBEs to this state。依次选电子密度、空穴密度，均为非负单通道标量场。两份文件应来自同一个态，分子方向、原子顺序、网格原点、体素和形状须一致。LELE 会检查已有的态和角色元数据。普通 CUBE 通常缺少这些信息，需由用户确认归属。无单位标记的 CUBE 按 e/Bohr³ 解释。

一个基态 FCHK 或只含部分跃迁的 Gaussian 日志无法提供完整的激发态密度。基态电子密度、跃迁密度、正负差分密度和有符号轨道振幅不适用于此入口。

### 定量指标与导出

- D 是电子与空穴质心间的欧氏距离，单位 Å。Sr 是两种非负密度的几何平均在空间的积分，除以两种密度积分乘积的平方根。两者使用网格坐标和体素体积。Sr 取值从 0 到 1，反映空间重叠。
- 默认间距 0.16 Å，边缘留空 3.5 Å。查看电子、空穴积分是否接近 1。定量使用前应细化网格并扩大边界，比较 D 和 Sr 的变化。Sr 对节点附近的采样较敏感。更改等值面阈值只影响绘图。
- Metrics CSV 导出这个输出中已查看的密度态，每个计算和态保留最近一次密度结果。表中包含两个质心、原始积分、D、Sr、网格、文件名以及可用的 NTO 权重。只查看有符号 NTO 不会生成密度指标。
- Field 面板可分别选择电子或空穴，再用 Export active field CUBE 导出。保存 .lele 项目时保留打开过的键级表、已生成且仍在 Data 中的双层网格和状态关联。需要保留关联时请同时保留源计算。重新打开项目后可用 Sources → Use fields saved in this project。项目未嵌入生成其余态所需的完整 .cis 和 Molden 文件。

## 验收与参考

运行 `python -m pytest tests/test_molecular_analysis_v610.py -q` 验证独立样例。把环境变量 `LELE_MOLECULAR_SAMPLES` 指向含 Benzonitrile_WBI.out、Benzonitrile_WBI.fchk、pNA_TDA.log、pNA_TDA.cis、pNA_TDA.molden 的目录，再运行 `python -m pytest tests/test_molecular_examples_v610.py -q` 可复测真实计算。源码包不含私人计算输出。

- [ORCA 6.1 手册中的布居分析](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/population.html)
- [ORCA 6.1 手册中的激发态和 NTO](https://www.faccts.de/docs/orca/6.1/manual/contents/spectroscopyproperties/tddft.html)
- [Multiwfn 手册中的空穴与电子分析](https://web.mit.edu/multiwfn_v3.5/Multiwfn_3.5.pdf#page=172)

上述手册用于说明方法与输入输出。数值验证采用本次样例、NumPy 和独立的 PySCF 积分。
