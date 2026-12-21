# LELE development and releases

The source code is available at [sjzhang0905/lele](https://github.com/sjzhang0905/lele). See the [release notes](../CHANGELOG.md) for changes in each version.

## Local development

Use 64-bit CPython 3.12 or 3.11. On Windows, run these commands in Command Prompt to clone the repository, create a virtual environment and start LELE.

```bat
git clone https://github.com/sjzhang0905/lele.git
cd lele
python -m venv .venv
.venv\Scripts\python.exe -m pip install -e ".[test]"
.venv\Scripts\python.exe -m lele
```

You can also run `start_windows.bat` from the repository root. To run the test suite in the environment you created above, close LELE and run the following command.

```bat
.venv\Scripts\python.exe -m pytest tests -q
```

Use your existing Git author settings and an account with write access to push changes. The repository’s `.gitignore` excludes virtual environments, caches and build products. Review the staged changes to make sure they contain no credentials or local calculation data.

```bash
git add .
git diff --cached
git commit -m "Describe the change"
git push origin main
```

## Tests and Windows builds

Pushes and pull requests trigger the **Tests** workflow. Check the results in [GitHub Actions](https://github.com/sjzhang0905/lele/actions).

To build the Windows application on GitHub, open [Windows executable](https://github.com/sjzhang0905/lele/actions/workflows/windows-build.yml) and select **Run workflow**. After a successful run, download the `LELE-windows-x64` artifact. It contains `LELE.exe`, `VERSION.txt` and the `_internal` directory.

Local and GitHub builds both use the standing parrot icon. If Windows still shows an older icon, rename a copy of the executable to check whether the icon cache is responsible.

The workflow uploads the build as an artifact. Publishing a GitHub Release is a separate step. Before distributing the complete application directory, test the interface and export functions on Windows.

## Archive a release on Zenodo

LELE’s [Concept DOI](https://doi.org/10.5281/zenodo.25386997) identifies the project across archived versions. Keep this DOI in both README badges, [CITATION.cff](../CITATION.cff), the welcome page and **Help → Citation**. The first archive was published on December 18, 2026. For reproducible research, record the exact version used and its version-specific DOI.

1. Select the release to archive. Check the GitHub tag, commit, application version and test results. Prepare a source archive that omits the separately licensed recording `lele/assets/best_friend.mp3` but retains the attribution and license notice. Keep this archive separate from the distribution that includes the recording.
2. Sign in to Zenodo and follow the [Concept DOI](https://doi.org/10.5281/zenodo.25386997) to the latest LELE software record. Select **New version** on that record. The data used to reproduce the paper have a separate record.
3. If you imported files from the previous version, remove the files you are replacing. Upload the new source archive. Update the version, publication date, description and GitHub commit link. Check the authors, license and file list in the preview before publishing.
4. In **Versions**, verify that the new release has its own DOI and that **Cite all versions** still shows `10.5281/zenodo.25386997`. Record the new version DOI and confirm that the Concept DOI opens the new release.

See [Zenodo’s versioning guide](https://help.zenodo.org/docs/deposit/manage-versions/) for details.

## Source code and executables

Since version 1.0.1, the [MIT License](../LICENSE) covers LELE’s original source code, documentation, assets and binaries distributed by the author. Retain the required copyright and permission notices when redistributing LELE. Third-party components and dependencies retain their own licenses. See the [source and distribution notice](../SOURCE_NOTICE.md) for attribution and the separate terms for the welcome music.

The [archived binary-only license](history/BINARY_ONLY_LICENSE_pre_v1.0.1.txt) applies only to versions before 1.0.1. The original `standalone_Windows_executable` repository remains available for distributing executables.
