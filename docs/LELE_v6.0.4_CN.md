# LELE v6.0.4

## 访问常用网页

打开 **Help → Link**，选择下表中的一项。欢迎页和结构窗口都能使用这些链接。按 `Alt+H` 也能打开 Help，移到 Link 后按右方向键进入子菜单，按回车打开网页。

![Help 菜单和 Link 子菜单](LELE_v6.0.4_links.png)

| 菜单项 | 打开的网页 |
| --- | --- |
| Periodic Table | [元素周期表](https://sjzhang0905.dpdns.org/tools/periodic-table/) |
| Unit Converter | [单位转换](https://sjzhang0905.dpdns.org/tools/unit-converter/) |
| GitHub Repo | [LELE GitHub 仓库](https://github.com/sjzhang0905/lele) |
| Manual | [LELE 在线使用手册](https://sjzhang0905.dpdns.org/lele/manual/) |
| Scientific Computing Services | [科学计算代算业务](https://www.shiyanjia.com/simulate.html) |

仓库和手册与欢迎页共用网址。选择链接时，LELE 只将网址交给默认浏览器，不会上传打开的结构或计算文件。如果系统无法启动浏览器，弹窗会显示网址。

## 界面

菜单和标签名称恢复 v6.0.1 的字号、间距、悬停底色与选中下划线。原有快捷键和标签顺序保留，Appearance 仍在 View 右侧。Data 页移除了文件列表上方的标题，第一行直接显示文件。列表为空时仍可点击 Open files… 或拖入文件和文件夹。

标题栏、侧栏、底部控件和欢迎页快捷键卡片增加了浅紫色与白色的半透明叠层。高光在窗口内绘制，无需实时模糊桌面。三维画布和导出图片不叠加这些效果。

![欢迎页与快捷键](LELE_v6.0.4_welcome.png)

下图使用包内的 `examples/SrTiO3_polyhedra.POSCAR`，沿三个方向各重复两次，背景选用 **Scene → Gradient preset → Glacier**。默认画布仍为白色。

![结构窗口与底部控制区](LELE_v6.0.4_workspace.png)

## 在 Windows 中运行

1. 准备 64 位 CPython 3.12 或 3.11，将 ZIP 完整解压到新目录。
2. 双击 `start_windows.bat`。首次运行会创建环境并安装依赖。
3. 如需生成 `LELE.exe`，首次启动成功后退出软件，再运行 `build_windows.bat`。保留完整的 `dist/LELE` 文件夹。

包内另附 `dist/lele_explorer-6.0.4-py3-none-any.whl`。自动化验证结果见[验证摘要](../verification/v6.0.4/summary.json)。
