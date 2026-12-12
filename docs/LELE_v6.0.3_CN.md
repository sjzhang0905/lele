# LELE v6.0.3

## Windows 开始菜单

![应用图标](../lele/assets/lele_icon.png)

本包提供源代码、Python wheel 和 Windows 构建脚本。更新已固定的图标时，请使用新版可执行文件。

1. 安装 64 位 Python 3.12 或 3.11。在新目录完整解压，运行 `start_windows.bat`。首次启动完成后退出 LELE。
2. 运行 `build_windows.bat`。构建脚本会检查嵌入的图标尺寸并写入磁贴资源。将整个 `dist/LELE` 文件夹放在最终使用的位置。
3. 先从开始菜单取消固定旧条目，再右击新文件夹里的 `LELE.exe`，选择“固定到开始屏幕”或“固定到开始菜单”。如果仍显示旧图标，请检查快捷方式是否仍指向旧版本。无需更改注册表或清理系统缓存。

**Windows 11** 按显示缩放比例决定固定项的图标尺寸。例如，100% 缩放使用 32 像素，125% 使用 40 像素，150% 使用 48 像素。LELE 可以减少图标内部留白，不能单独扩大系统给每个固定项分配的区域。256 像素图标中乐乐主体由 208 × 225 像素扩大到 247 × 246 像素，按不透明度至少 50% 的外接矩形计。16、20、24 像素使用头像，其他尺寸使用全身造型。

**支持自定义磁贴的开始菜单** 可以使用 70 和 150 像素的专用图案。磁贴关闭叠加名称，给乐乐留出完整空间。如果系统提供调整大小选项，可以选择中等磁贴。保留以下相对路径，系统不读取磁贴配置时仍可使用 EXE 内的图标。

- `LELE.exe`
- `LELE.VisualElementsManifest.xml`
- `LELEAssets/Square70x70Logo.png`
- `LELEAssets/Square150x150Logo.png`

构建时会自动安装这些资源。仅需恢复丢失的磁贴配置时，可把 `tools/pyinstaller/start_menu` 里的 XML 和整个 LELEAssets 目录一同复制到 EXE 旁边。复制磁贴文件不会更新 EXE 内的图标或应用程序。

微软参考资料见 [Windows 图标尺寸与缩放](https://learn.microsoft.com/en-us/windows/apps/design/iconography/app-icon-construction) 和 [Win32 应用的 Visual Elements 清单示例](https://learn.microsoft.com/en-us/windows/mixed-reality/distribute/implementing-3d-app-launchers-win32#sample-visual-elements-manifest)。

## 菜单与配色

基准色 `#C3C0DA` 取自欢迎页乐乐的羽毛。标题栏、菜单、选中标签、按钮和坐标表使用较浅的灰紫色。菜单靠左紧凑排列，菜单边框圆角为 2 像素，标签顶角为 3 像素。元素颜色、场配色和默认纯白背景保持原样。

![欢迎页](LELE_v6.0.3_welcome.png)

普通文件成功加载后，底部不再重复提示文件名、帧数和原子数。标题栏保留路径，Data 保留帧数，Coordinates 下方仍有原子数、组成、电子奇偶性和 Short contacts。加载过程、异常和其他操作提示仍可显示。

## Scene 随机背景

打开结构后按 **Alt+N** 进入 Scene。默认背景为纯白。

| 操作 | 效果 |
|---|---|
| 点击 Random | 保留当前模式。纯色更换一种颜色，渐变更换两端颜色 |
| 点击右侧小箭头，再选 Random solid | 切换为随机纯色 |
| 点击右侧小箭头，再选 Random gradient | 从 Vertical、Horizontal、Radial 和 Glow 中随机选择一种，生成一对相近色调的颜色 |
| 点击色块或交换键 | 微调颜色或对调渐变两端 |
| 选择 Solid 并把第一个色块设为 `#FFFFFF` | 返回纯白背景 |

单次点击只更新当前结构的背景和色标对比度，复用现有几何与等值面。每次仅绘制一次，不会在播放或切帧时重复抽取颜色。保存为 LELE 项目时记录实际颜色值，重新打开保持原样。导出 PNG 或 GIF 时，如需保留画布背景，请取消勾选 **White background**。

下图使用随包提供的 `SrTiO3_polyhedra.POSCAR`，展示一次随机生成的 Glow 渐变，中心为 `#CFE4E8`，外侧为 `#918DC8`。

![Scene、随机背景控件及底部信息栏](LELE_v6.0.3_scene.png)

## 验证与维护

界面截图和交互测试采用 Linux 离屏 Qt 与 VTK EGL。Windows 图标经静态资源测试，未运行 Windows 原生桌面或实际固定操作。[验证记录](../verification/v6.0.3/summary.json) 包含测试计数、平台、安装检查和图标资源核验。

图标的 SVG 源文件位于 `tools/icons`。维护者改动造型后，可安装 Inkscape，再执行 `python tools/icons/build_resources.py` 重新生成应用图标、窗口按钮和磁贴。日常启动和 Windows 打包使用随包提供的资源，不需要安装 Inkscape。
