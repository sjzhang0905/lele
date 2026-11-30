"""Batch-export one component for selected bands of a single k-point."""
import shutil
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from .output_text import check_load_cancelled, load_progress
from .field_export import export_active_cube

def export_bands(wave, frame, directory, spin, kpoint, bands, kind):
    if not wave.reconstruction_supported:raise ValueError(wave.reconstruction_reason)
    if kind not in ('density','real','imag'):raise ValueError('Unknown band field.')
    directory = Path(directory)
    bands = list(dict.fromkeys(bands))
    if not bands or not 0 <= spin < wave.spins or not 0 <= kpoint < wave.nkpoints or any(
            b < 0 or b >= wave.nbands for b in bands):
        raise ValueError('Choose bands from one spin and k-point.')
    paths = [directory/f'WAVECAR_s{spin+1}_k{kpoint+1:03d}_b{b+1:04d}_{kind}.cube' for b in bands]
    for path in paths:
        if path.exists():raise FileExistsError(f'{path.name} already exists. Choose another directory.')
    report = load_progress('Exporting selected bands',len(bands))
    with TemporaryDirectory(prefix='.lele-bands-',dir=directory) as stage:
        for i,(b,path) in enumerate(zip(bands,paths)):
            check_load_cancelled()
            field = SimpleNamespace(volume=wave.volume(spin=spin,kpoint=kpoint,band=b,kind=kind))
            export_active_cube(Path(stage)/path.name,field,frame)
            del field
            report(i+1)
        check_load_cancelled()
        published = []
        try:
            for path in paths:
                # Open exclusively so even a simultaneous export cannot overwrite a file.
                with (Path(stage)/path.name).open('rb') as src, path.open('xb') as dst:
                    published.append(path)
                    shutil.copyfileobj(src,dst,1024*1024)
                check_load_cancelled()
        except BaseException:
            for path in published:path.unlink(missing_ok=True)
            raise
    return paths
