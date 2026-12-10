# 人工构造的 VASP 能带示例

这组数值用于测试交互和绘图，没有材料学含义。

1. 打开本目录的 POSCAR，在 Data 里右键选择 **Associate band structure…**。
2. 确认同目录的 KPOINTS 和 PROCAR，输入 **5.0 eV**。也可以选择本目录的 OUTCAR.example 测试读取最后一条 E-fermi。
3. 价带顶位于 Γ，导带底位于 X，路径间接带隙为 2 eV。X 和 Y 共用横坐标，能带在这里断开。
4. 点击 **Inspect CBM**。X 点第 2 条带主要来自 C2，第 3 条带主要来自 Si1。两者相差 0.2 meV。开启 **Combine bands within**，设为 1 meV，两个原子同时被选中。
5. 在画布上选 C2，切到 **Projections**，清空后只勾选 pz，检查加粗曲线。

OUTCAR.example 是手工写入的简短片段，无法验证 k 网格。
