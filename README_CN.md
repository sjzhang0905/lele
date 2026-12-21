# LELE

[![LELE Concept DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25386997.svg)](https://doi.org/10.5281/zenodo.25386997)

**Local Environment and Lattice Explorer（局域环境与晶格探索工具）** 是一款用于查看分子、晶体结构和计算化学结果的桌面软件。

[在线使用手册](https://sjzhang0905.dpdns.org/lele/manual/) · [更新记录](CHANGELOG_CN.md) · [English](README.md)

<!-- 各版本的中文更新记录和专题链接统一放在 CHANGELOG_CN.md 中。 -->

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
