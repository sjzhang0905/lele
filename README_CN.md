# LELE

**Local Environment and Lattice Explorer（局域环境与晶格探索工具）** 是一款用于查看分子、晶体结构和计算化学结果的桌面软件。

[在线使用手册](https://sjzhang0905.dpdns.org/lele/manual/) · [v6.0.6 测量栏与晶胞框](docs/LELE_v6.0.6_CN.md) · [v6.0.5 帮助与底部消息区](CHANGELOG.md#605) · [v6.0.4 界面与常用链接](docs/LELE_v6.0.4_CN.md) · [v6.0.3 开始菜单图标和随机背景](docs/LELE_v6.0.3_CN.md) · [v6.0.2 布局、外观与操作](docs/LELE_v6.0.2_CN.md) · [v6.0.1 快捷键和渐变背景](docs/LELE_v6.0.1_CN.md) · [v6.0.0 性能实测与界面预览](docs/LELE_v6.0.0_CN.md) · [v5.7.0 操作与入口对照](docs/LELE_v5.7.0_CN.md) · [v5.6.1 SSNEB 选像与切帧](docs/LELE_v5.6.1_CN.md) · [ORCA 多组态与 SSNEB 图表](docs/LELE_v5.6.0_CN.md) · [v5.0 入口对照与验收](docs/LELE_v5.0.0_Review_CN.md) · [更新记录](CHANGELOG.md) · [English](README.md)

## Windows 启动

安装 64 位 CPython 3.12 或 3.11，完整解压源码包后双击 `start_windows.bat`。启动脚本会创建环境、安装依赖并打开 LELE。

如需生成 Windows 可执行程序，首次成功启动后运行 `build_windows.bat`。分发时保留完整的 `dist/LELE` 文件夹。

重新构建后请将新版 LELE.exe 固定到开始菜单。保留 EXE 同级的 LELE.VisualElementsManifest.xml 和 LELEAssets 目录，供支持自定义磁贴的系统使用。

## 从源码运行

```bash
python -m pip install -e ".[test]"
python -m lele
```

运行测试可使用 `python -m pytest tests -q`。

## 项目信息

[源码仓库](https://github.com/sjzhang0905/lele) · [开发与发布说明](docs/GITHUB_PREPARATION_CN.md) · [联系作者](mailto:sjzhang0905@hotmail.com)

[MIT 许可证](LICENSE) · [第三方声明](SOURCE_NOTICE.md)

点击欢迎页左下角的 ♫ 可播放 [波来岛PineNana《最好的朋友》](https://www.bilibili.com/video/BV1Bfht6sEQp/)。LELE 已获授权使用这份录音，仅限非商业用途。录音不适用源码的 MIT 许可证。
