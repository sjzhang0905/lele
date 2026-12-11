# LELE 5.6.0 使用说明

## 打开 ORCA 多组态计算

本次 NiN₄ 样例由一个 XYZ 结构、两份 ORCA 主输入、两个计算日志、一份 property.txt 和一份配体场模型输入组成。

1. 将这些文件放在同一目录，用 **File → Open…** 打开 **NiN4_aligned.xyz**。在 **Data** 中右键结构，点击 **Associate file…**，一次选中其余六个文件。带坐标的文件会逐一检查与当前结构的匹配关系。
2. 在 **ORCA multireference analysis…** 窗口用 **Source** 选择文件，用 **View** 选择结果。各来源单独显示。也可以直接打开某个日志、输入、property.txt 或 .lft.inp，再从 **Data** 打开对应的分析项。
3. **Calculation settings and status** 显示实际读到的活性空间、根数、参考轨道和终止信息。普通 .inp 中相对路径引用的 XYZ 从输入文件所在目录查找。坐标缺失时仍可查看输入设置。.lft.inp 的模型中心占位坐标仅用于模型定义，文件可独立打开。
4. 在任一视图下点击 **Export displayed table to CSV…** 导出当前数据。图形工具栏可保存 SVG、PDF 和 PNG。关联过的 ORCA 数据可随 .lele 项目保存。

| 要回答的问题 | 视图与读法 |
| --- | --- |
| 哪个自旋态最低，能差多大？ | **State energies** 按计算方法和多重度 M 展示。每种方法用自身全部已打印态中的最低能量作零点，表内保留总能量（Eh）、块编号、根编号、相对能量（eV）和已打印的组态权重。 |
| 二阶修正怎样改变态的排序？ | **CASSCF → NEVPT2 by root** 按块编号、多重度和根编号配对。两侧都保留各自的能量零点，同时给出每根的总能量差。连线表示输出中的根索引对应关系。 |
| 哪些轨道进了活性空间？ | **Active-space occupations / AVAS** 显示 ORCA 的 MO 编号、AVAS 投影本征值与入选标记、态平均占据数。**CASSCF iterations** 显示宏迭代的能量及表中的梯度范数。初始 CI 单列一页。 |
| 五个 d 能级由哪些轨道构成？ | **Ligand-field levels** 将单电子分裂和五个 d 分量的系数平方并排显示，表中保留带符号系数。**Angular d orbital (3D)** 可选能级并拖动旋转。两色表示正负相位，半径表示归一化角向振幅。 |
| 配体场拟合能再现哪些态？ | **Ligand-field matrix** 显示文件给出的矩阵和单位。**Fit parameters** 列出 Slater–Condon、Racah 等已打印参数和总 RMS。**Ab initio and fitted states** 可查逐态能量偏差与重叠。 |
| 有哪些光学跃迁？ | 输出中有相应数据时可查看各方法的吸收与 ECD 棒谱，并导出跃迁能、波数、波长和强度。 |

三维 d 形状由 AILFT 本征向量和 ORCA 实 d 角函数重建，可查看相位、方向和混合。实际分子轨道的径向分布与配体上的振幅需要相应的空间轨道数据。[ORCA 6.1 手册，球谐基函数约定](https://www.faccts.de/docs/orca/6.1/manual/contents/utilitiesvisualization/orca_2json.html)

### NiN₄ 样例结果

正常结束的 SC-NEVPT2 作业在每种方法下均有 10 个三重态和 15 个单重态。按块、多重度、根号核对 .log 与 property.txt，50 个总能量的最大差异小于 5 × 10⁻¹¹ Eh。

| 量 | CASSCF | SC-NEVPT2 |
| --- | ---: | ---: |
| E（最低单重态）− E（最低三重态），eV | +0.567652 | −0.555459 |
| 五个单电子配体场能级，相对最低值，eV | 0.000 / 0.015 / 0.164 / 0.262 / 2.462 | 0.000 / 0.013 / 0.167 / 0.224 / 3.084 |
| AILFT 拟合 RMS，eV | 0.040 | 0.313 |
| F2dd / F4dd，eV | 11.422 / 7.148 | 10.656 / 5.675 |

AVAS 检查日志选中 MO 140–144，打印的五个态平均占据数均为 1.600。该日志先报告 CAS-SCF 梯度收敛，最后给出 **ORCA finished by error termination in CASSCF**。可以检查已经打印的轨道和初始 CI 数据。表中的最终态能量取自后续正常结束的作业。

.casscf.lft.inp 按其内部数值矩阵独立对角化。此附件得到的最高分裂为 3.083560 eV，与上述 SC-NEVPT2 一栏在日志输出精度下吻合。LELE 将其标为 **LFT input model** 并保留来源文件名。

## 查看变胞 SSNEB 路径

**从 v5.6.1 起**，先加载独立 OUTCAR，再在 Analysis 中选择文件构建路径。以下第一步为 v5.6.0 的旧入口。[当前版本的选像操作](LELE_v5.6.1_CN.md)

1. 用 **File → Open…** 打开 **neb.zip**，或将 ZIP 拖入主窗口。展开 **Data** 中的路径，选择 **Solid-state NEB energy and lattice…**。也可在已解压的目录里用 **Analysis → VASP solid-state NEB (SSNEB)…** 选择任意一个编号 OUTCAR，支持 OUTCAR0、OUTCAR1 等平铺布局和 00/OUTCAR、01/OUTCAR 等子目录布局。
2. 用 **Ionic step** 切换中间像共有的离子步。用 **Energy** 在 TOTEN 与 E0（energy(sigma→0)）之间选择。相对能量的零点是当前路径编号最小的可用像，表内同时列出原始总能量、路径步和该像的原始 OUTCAR 步号。
3. **Energy and volume** 上下对齐显示能量和晶胞体积。**Lattice lengths and angles** 显示 a、b、c 和 α、β、γ。横轴默认是像号；连续相邻段具有一致的 VTST NEBCELL 距离时，可切换 **Cumulative NEBCELL distance** 查看程序打印的广义路径距离。SSNEB 同时包含晶胞和原子自由度。[Sheppard 等，广义固态 NEB 方法](https://theory.cm.utexas.edu/henkelman/pubs/sheppard12_074103.pdf)
4. **Perpendicular force history** 显示各中间像打印的 NEBCELL 垂直力随离子步的变化。点击能量、晶胞或力曲线上的点，或双击表中某像，可在主画布查看对应步的原子位置和晶胞。选定步的路径可用 **Data** 中的帧播放控件逐像播放。
5. **Unit-cell overlay (3D)** 以共同原点叠加参考像和所选像的晶胞，原子按所选像的分数坐标折回本胞。用 **Compare with image** 换像或拖动旋转。**Export this step to CSV…** 导出像号、源步、能量、广义距离、体积、六个晶胞参数和可用的力。路径和各像的历史可随 .lele 项目保存。

### In₆Se₉ 样例的完整性

输入声明 IMAGES = 7，完整路径应有像 0–8。附件实际包含 OUTCAR0–7。像 1–7 都有第 1–77 离子步，像 0 是独立弛豫端点，各路径步均采用其最后一个完整记录，即源步 24。所有 563 条源记录的原子坐标、晶胞以及两种能量均已逐条核对。

第 77 步中，像 0 的体积为 **417.677 Å³**，像 7 为 **397.164 Å³**，中间体积存在回升。此步像 7 相对像 0 的 TOTEN 为 **−4.32944 eV**。终态像 8 缺失，窗口标出缺口并保留现有曲线。补齐完整路径后可得到离散采样像的正、反向势垒。当前数据不足以报告全路径势垒或反应能。

![随附样例的态能、配体场系数、路径能量和晶胞体积](LELE_v5.6.0_samples.png)

## 桌面代码解耦评估

- 超胞、坐标重定向和真空层操作归入现有晶体操作模块。Data 文档树的选中逻辑移入文档管理模块。科学文件右键关联菜单独立组装。
- ORCA 结果、扫描和新窗口共用表格、画图工具栏和 CSV 导出。ORCA 与 SSNEB 的数值读取和模型可分别独立调用，也可由桌面窗口打开。
- 与 v5.5.0 相比，app.py 从 1261 行减少到 1145 行，LELEWindow 直接定义的方法从 92 个减到 85 个。下一处有实际收益的边界是 change_frame 和 refresh_scene 之间的状态传递，尤其是跨文档切帧时对选区、相机和渲染的同步。建议在下一项涉及切帧或渲染的功能中提取可独立测试的状态更新，Qt 的窗口生命周期和信号协调继续放在主窗口。

