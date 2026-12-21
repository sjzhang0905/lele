# LELE 开发与发布

源码仓库：[sjzhang0905/lele](https://github.com/sjzhang0905/lele)。

## 本地开发

使用 64 位 Python 3.12（或 3.11）和已获授权的仓库访问方式：

```text
git clone https://github.com/sjzhang0905/lele.git
cd lele
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[test]"
.venv\Scripts\python.exe -m lele
.venv\Scripts\python.exe -m pytest tests -q
```

也可在源码目录直接运行 `start_windows.bat`。修改完成并验证后，用本机已有的 Git 作者配置提交和推送：

```text
git add .
git commit -m "Describe the change"
git push origin main
```

`.gitignore` 已排除虚拟环境、缓存和构建产物。不要将凭据或运行数据提交到源码仓库。

## 测试与 Windows 构建

推送或 PR 会触发 Tests 工作流；实际运行状态在 Actions 页面查看。

在 **Actions → Windows executable → Run workflow** 手动启动 Windows 构建。成功后下载 `LELE-windows-x64` 产物，其中应包含 `LELE.exe`、`VERSION.txt` 和 `_internal`。

本地和 GitHub Windows 构建均使用站立鹦鹉图标。文件图标可能受 Windows 缓存影响；可用改名副本确认图标是否已更新。

该工作流只保存构建产物，不自动创建 Release。分发时保留完整程序目录，先完成 Windows 原生界面和导出功能验收。

## 在 Zenodo 归档重要版本

LELE 的 Concept DOI 为 [10.5281/zenodo.25386997](https://doi.org/10.5281/zenodo.25386997)。请在 README 徽章、`CITATION.cff`、欢迎页和 Help 菜单中统一使用这个长期链接。首次归档日期为 2026-12-18。论文需要复现时，请另行记录所用版本和对应的版本 DOI。

1. 确定需要归档的版本，核对 GitHub 标签、提交、程序版本和测试结果。按首次归档的做法，从源码包中移除单独授权的 `lele/assets/best_friend.mp3`，保留相关说明。区分 Zenodo 源码包和带录音的日常分发包。
2. 登录 Zenodo，打开上述项目 DOI 指向的最新软件记录，点击 **New version**。沿用原有的软件记录，不另建上传记录。论文复现数据有独立记录。
3. 上传新版本的源码包。如果导入了旧版文件，先移除被替换的文件。更新版本号、发布日期、说明和 GitHub 提交链接，核对作者与许可。在预览中确认文件后发布。
4. 对照 **Versions** 栏核实新版本有独立 DOI，**Cite all versions** 仍是 `10.5281/zenodo.25386997`。记录新版本 DOI，检查项目链接能打开这个版本。

具体操作见 [Zenodo 版本管理说明](https://help.zenodo.org/docs/deposit/manage-versions/)。

## 源码与可执行文件

从 1.0.1 起，本仓库的 LELE 原创源码、文档、素材和作者分发的可执行程序采用根目录 `LICENSE` 中的 MIT 协议。分发时保留所需版权和许可声明；第三方组件和依赖继续适用其各自许可。

旧 binary-only 协议保留在 `docs/history/BINARY_ONLY_LICENSE_pre_v1.0.1.txt`，仅供历史参考，不适用于 1.0.1 及以后版本。原来的 `standalone_Windows_executable` 仓库可继续用于可执行文件发布。
