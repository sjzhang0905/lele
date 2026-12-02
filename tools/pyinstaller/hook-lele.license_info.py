from PyInstaller.utils.hooks import copy_metadata, get_module_attribute

# Match what the license window can discover in an ordinary Python installation.
datas = []
for name in get_module_attribute('lele.license_info', 'DISTRIBUTION_NAMES'):
    datas.extend(copy_metadata(name, recursive=True))
datas = list(dict.fromkeys(datas))
