# LELE

**Local Environment and Lattice Explorer** is a desktop application for viewing molecular and crystal structures and exploring computational chemistry results.

[Online manual](https://sjzhang0905.dpdns.org/lele/manual/) · [6.0.6 measurements and unit cells (Chinese)](docs/LELE_v6.0.6_CN.md) · [6.0.5 help and status messages (Chinese)](CHANGELOG.md#605) · [6.0.4 interface and Help links (Chinese)](docs/LELE_v6.0.4_CN.md) · [6.0.3 Start icons and random backgrounds (Chinese)](docs/LELE_v6.0.3_CN.md) · [6.0.2 layout and navigation (Chinese)](docs/LELE_v6.0.2_CN.md) · [6.0.1 shortcuts and gradients (Chinese)](docs/LELE_v6.0.1_CN.md) · [6.0.0 performance and interface (Chinese)](docs/LELE_v6.0.0_CN.md) · [5.7.0 controls and shortcuts (Chinese)](docs/LELE_v5.7.0_CN.md) · [SSNEB image selection and frame navigation (Chinese)](docs/LELE_v5.6.1_CN.md) · [ORCA multireference and SSNEB plots (Chinese)](docs/LELE_v5.6.0_CN.md) · [Release notes](CHANGELOG.md) · [中文说明](README_CN.md)

## Run on Windows

Use 64-bit CPython 3.12 or 3.11. Extract the complete source archive and double-click `start_windows.bat`. The launcher creates the environment, installs dependencies and starts LELE.

To build a Windows executable after the first successful launch, run `build_windows.bat`. Distribute the complete `dist/LELE` folder.

After rebuilding, pin the new LELE.exe to Start. Keep LELE.VisualElementsManifest.xml and LELEAssets next to the executable for systems supporting custom tiles.

## Run from source

```bash
python -m pip install -e ".[test]"
python -m lele
```

Run the tests with `python -m pytest tests -q`.

## Project

[Repository](https://github.com/sjzhang0905/lele) · [Development and releases](docs/GITHUB_PREPARATION_CN.md) · [Contact](mailto:sjzhang0905@hotmail.com)

[MIT License](LICENSE) · [Third-party notices](SOURCE_NOTICE.md)

The welcome screen plays [波来岛PineNana《最好的朋友》](https://www.bilibili.com/video/BV1Bfht6sEQp/) on request. LELE uses this recording with permission for non-commercial use only. The MIT license does not cover the recording.
