"""Identify a loaded OUTCAR's provenance and its optional VTST image number."""
from pathlib import PurePosixPath
import re


def output_origin(document):
    return str(document.project_original_path or document.path)


def image_number(origin):
    # Saved projects can move between Windows and POSIX systems.
    path = PurePosixPath(str(origin).replace('\\', '/'))
    match = re.fullmatch(r'OUTCAR[._-]?([0-9]+)', path.name, re.I)
    if match:
        return int(match[1])
    if path.name.upper() == 'OUTCAR' and re.fullmatch('[0-9]+', path.parent.name):
        return int(path.parent.name)
    return None

