"""Verified state-specific fields and real-space electron–hole diagnostics."""
from dataclasses import dataclass
from pathlib import Path
import csv

import numpy as np
from ase.units import Bohr

from .core import Document, Volume
from .field_mapping import suggested_isovalue, validate_field_geometry
from .field_pair import read_pair_source, ELECTRON_COLOR, HOLE_COLOR
from .grid_memory import scalar_limit
from .output_text import check_load_cancelled
from .render_options import DEFAULT_SURFACE_OPACITY


@dataclass
class StateMap:
    document: Document
    layers: list
    label: str
    metrics: dict
    weights: tuple


def metrics(fields):
    """Integrate on the original affine grid. Normalize only for centroids and Sr."""
    electron,hole = fields
    if (electron.data.shape != hole.data.shape
            or not np.allclose(electron.origin,hole.origin,atol=1.e-6,rtol=0)
            or not np.allclose(electron.voxel_vectors,hole.voxel_vectors,atol=1.e-6,rtol=0)):
        raise ValueError("Both densities need the same grid dimensions, origin and voxel vectors.")
    volume = abs(np.linalg.det(electron.voxel_vectors))
    if not np.isfinite(volume) or volume < 1.e-15 or not np.isfinite(electron.origin).all():
        raise ValueError("Invalid CUBE grid.")
    result = {}
    densities = []
    centers = []
    for f, role in zip(fields,("electron","hole")):
        check_load_cancelled()
        if f.unit not in ("e/Å³","e/Bohr³"):
            raise ValueError("Supply electron and hole densities in e/Bohr³ or e/Å³.")
        if not np.isfinite(f.data).all() or np.min(f.data) < -1.e-8 or np.max(f.data) <= 0:
            raise ValueError("Use non-negative electron and hole densities, not signed orbitals or difference fields.")
        data = np.maximum(f.data,0)
        total = data.sum(dtype=float)
        integral = total*volume / (Bohr**3 if f.unit == "e/Bohr³" else 1.)
        result[role+"_integral"] = float(integral)
        idx = []
        for axis,n in enumerate(data.shape):
            marginal = data.sum(axis=tuple(k for k in range(3) if k != axis),dtype=float)
            idx.append(np.dot(marginal,np.arange(n))/total)
        center = f.origin + np.array(idx) @ f.voxel_vectors
        centers.append(center)
        for a,x in zip("xyz",center):
            result[role+"_"+a+"_A"] = float(x)
        densities.append((data,total))
    result["D_A"] = float(np.linalg.norm(centers[0]-centers[1]))
    (e,te),(h,th) = densities
    # Accumulate in slabs so external large CUBEs do not require full double copies.
    overlap = 0.
    for k in range(e.shape[0]):
        check_load_cancelled()
        overlap += np.sqrt(np.multiply(e[k],h[k],dtype=float)).sum()
    result["Sr"] = float(overlap/np.sqrt(te*th))
    return result


def read_external(paths,spectrum,transition,calculation=None):
    if spectrum.reference is None:
        raise ValueError("No excitation geometry is available for checking the CUBE atom order.")
    if len(paths) != 2 or Path(paths[0]).resolve() == Path(paths[1]).resolve():
        raise ValueError("Choose two distinct CUBE files, electron first and hole second.")
    fields = []
    for role,path in zip(("Electron","Hole"),paths):
        source = read_pair_source(path,role)
        if len(source.volumes) != 1:
            raise ValueError("Use single-dataset electron and hole density CUBEs.")
        validate_field_geometry(spectrum.reference,source.frames[0],np.eye(3),np.zeros(3),periodic=False)
        f = source.volume
        provenance = dict(f.provenance)
        if (provenance.get("state_number",transition.number) != transition.number
                or provenance.get("state_label",state_label(transition)) != state_label(transition)
                or provenance.get("pair_role",role) != role
                or (calculation is not None and provenance.get("calculation",calculation+1) != calculation+1)
                or ("excitation_ev" in provenance and
                    abs(float(provenance["excitation_ev"])-transition.energy_ev) > .001)):
            raise ValueError("CUBE metadata conflicts with the selected state, calculation or density role.")
        if f.unit in ("e/Å³","e/Bohr³"):
            unit = f.unit
        elif f.unit in ("", "a.u.", "unknown", "unknown source units", "a.u. (CUBE)", "source units"):
            unit = "e/Bohr³"
        else:
            raise ValueError(f"Unsupported density unit {f.unit}. Choose a density CUBE.")
        provenance.update(pair_role=role,source_file=source.path.name,source_unit=f.unit)
        fields.append(Volume(f.data,f.origin,f.voxel_vectors,role,unit,provenance=provenance))
        if sum(v.data.size for v in fields)*3 > scalar_limit():
            raise ValueError("Insufficient memory for this pair of CUBEs.")
    return fields


def state_label(t):
    if t.state.lower().startswith("singlet"):
        return f"S{t.number}"
    if t.state.lower().startswith("triplet"):
        return f"T{t.number}"
    return f"State {t.number}"


def build_map(doc,calculation,row,*,external=None,molden=None,cis=None,spacing=.16,padding=3.5,pair=None):
    spectrum = doc.electronic_spectra[calculation]
    t = spectrum.transitions[row]
    state = state_label(t)
    context = f"Calc {calculation+1} · {state} · {t.energy_ev:.5f} eV"
    if external:
        if pair is not None:
            raise ValueError("Linked density grids cannot provide signed NTO amplitudes.")
        fields = read_external(external,spectrum,t,calculation)
        weights = ()
        frame = spectrum.reference
        method = "Linked CUBEs"
    else:
        from .orca_tda import load_state, evaluate
        if not molden or not cis:
            raise ValueError("Choose matching orca_2mkl Molden and .cis files or link two density CUBEs.")
        src = load_state(doc,calculation,row,molden,cis)
        fields,weights = evaluate(src,spacing,padding,pair)
        weights = tuple(float(n) for n in weights)
        frame = src.frame
        method = "ORCA TDA"
    layers = []
    stats = {}
    if pair is None:
        name = "Electron + hole"
        stats = metrics(fields)
    else:
        name = f"NTO {pair+1} · {weights[pair]*100:.3f}%"
    for i,field in enumerate(fields):
        role = ("Electron","Hole")[i]
        field.label = f"{state} · {role}" + ("" if pair is None else f" NTO {pair+1}")
        field.provenance.update(state_number=int(t.number),state_label=state,state_row=int(row),
                excitation_ev=float(t.energy_ev),calculation=calculation+1,source_output=doc.path.name,
                method=method,metrics=stats,printed_line=t.source_line,nto_weights=list(weights))
        if pair is None:
            nominal = .002/(Bohr**3 if field.unit == "e/Å³" else 1.)
            levels = [(suggested_isovalue(field.data,nominal),(ELECTRON_COLOR,HOLE_COLOR)[i])]
        else:
            colors = (("#409750","#DBC13A"),("#277DD5","#D65A86"))[i]
            levels = [(sign*min(.04,.42*float(np.max(sign*field.data))),color)
                      for sign,color in zip((1,-1),colors) if np.max(sign*field.data) > 1.e-6]
        for level,color in levels:
            if not np.min(field.data) < level < np.max(field.data):
                raise ValueError(f"{role} has no usable isosurface.")
            layers.append(dict(dataset=i,value=level,visible=True,style="Surface",
                               color=color,opacity=DEFAULT_SURFACE_OPACITY))
    label = f"{doc.path.stem} · {context} · {name}"
    note = f"{method} · {context}\n{name}"
    if stats:
        note += (f'\nD = {stats["D_A"]:.5f} Å    Sr = {stats["Sr"]:.6f}'
                 f'\nElectron integral {stats["electron_integral"]:.6f}    Hole integral {stats["hole_integral"]:.6f}')
        if max(abs(stats[k+"_integral"]-1) for k in ("electron","hole")) > .02:
            note += "\nCheck units, padding and spacing. At least one density integral differs from 1 by more than 2%."
    if weights:
        note += f"\nLeading NTO weight {weights[0]*100:.5f}%"
    if pair is not None:
        note += "\nElectron + green / − gold. Hole + blue / − rose. The overall phase is arbitrary."
    result = Document(doc.path,name,[frame.clone()],fields[0],note,volumes=fields)
    return StateMap(result,layers,label,stats,weights)


def export_metrics(path,records):
    """One record per calculation, state and grid. Preserve units and file identity."""
    with Path(path).open("w",encoding="utf-8-sig",newline="") as output:
        writer = csv.writer(output)
        writer.writerow(["output","calculation","state","energy_eV","wavelength_nm","oscillator_strength",
                         "method","grid_shape","voxel_volume_A3","electron_integral","hole_integral",
                         "electron_x_A","electron_y_A","electron_z_A","hole_x_A","hole_y_A","hole_z_A",
                         "D_A","Sr","NTO_weights","source_files"])
        for record in records:
            writer.writerow(record)


def metric_row(result,t):
    e,h = result.document.volumes
    meta = e.provenance
    keys = ("electron_integral","hole_integral","electron_x_A","electron_y_A","electron_z_A",
            "hole_x_A","hole_y_A","hole_z_A","D_A","Sr")
    return [meta["source_output"],meta["calculation"],meta["state_label"],t.energy_ev,t.wavelength_nm,
            t.oscillator_strength,meta["method"]," × ".join(map(str,e.data.shape)),abs(np.linalg.det(e.voxel_vectors)),
            *(result.metrics[k] for k in keys)," ".join(f"{n:.10g}" for n in result.weights),
            " | ".join([e.provenance.get("source_file",""),h.provenance.get("source_file","")]
                        if meta["method"]=="Linked CUBEs" else meta["source_files"])]
