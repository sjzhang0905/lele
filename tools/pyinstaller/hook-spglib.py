from PyInstaller.utils.hooks import collect_dynamic_libs, collect_delvewheel_libs_directory

binaries = collect_dynamic_libs('spglib')
datas, binaries = collect_delvewheel_libs_directory('spglib', binaries=binaries)
