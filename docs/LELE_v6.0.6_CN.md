# LELE v6.0.6

## 测量与标签

选中两个原子后，右下角会显示键长和单位。选中三个或四个原子时，同一行会显示键角或二面角。输入框出现或消失时，底栏、坐标表和画布都保持原来的高度。

窗口较窄时，测量栏会优先显示原子编号、数值和单位。将鼠标停在缩短的文字上，可以查看完整的测量名称和原子编号。对可编辑的测量值，输入新数值后按回车或点击 **Set** 即可应用。

左侧、底部控制区、坐标区和选中原子区的标签名称均增大 1.5 磅。菜单和标签页内的内容保持原字号。

## 晶胞框

勾选 **Scene → Show unit cell** 后，晶胞边框显示为纯黑线。更改灯光方向、强度、表面材质或高光时，晶胞框颜色保持不变。Boundary 扩展晶胞、跨胞片段的外框和 NEB 轨迹叠加图中的晶胞线沿用相同的设置。使用深色背景时，可在 Scene 中换成浅色背景来提高对比度。

下图打开了 `examples/Si_POSCAR`，选中 Si2 和 Si5 后，右下角显示 **2.3517 Å**。示例将 Bond search 设为 Covalent radii，Bond cutoff × 设为 1.15，背景选用 Glacier。

![硅晶胞的黑色边框和右下角的单行键长编辑器](LELE_v6.0.6_workspace.png)

## 偶极矩

打开 **Analysis** 菜单，在 **Electronic structure** 分组中选择 **Dipole…**。它位于轨道能级和激发态跃迁之间。

![Analysis 菜单中的 Dipole](LELE_v6.0.6_analysis.png)

## 在 Windows 中运行

1. 准备 64 位 CPython 3.12 或 3.11，将 ZIP 完整解压到新目录。
2. 双击 `start_windows.bat`。首次运行会创建环境并安装依赖。
3. 如需生成 `LELE.exe`，首次启动成功后退出软件，再运行 `build_windows.bat`。保留完整的 `dist/LELE` 文件夹。

包内另附 `dist/lele_explorer-6.0.6-py3-none-any.whl`。自动化测试结果见[验证摘要](../verification/v6.0.6/summary.json)。
