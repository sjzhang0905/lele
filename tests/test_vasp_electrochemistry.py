"""Electronic subiterations and incomplete MD frames in constant-potential OUTCARs."""
import pytest

from lele.formats import load_document
from lele.vasp_results import last_outcar_frame


def test_only_completed_ionic_steps_own_electronic_records(tmp_path):
    path = tmp_path / 'OUTCAR1'
    path.write_text(""" vasp.6.4.2
 LSOL = .TRUE.
 LCEP = .TRUE.
 TARGETMU = -4.25
 NESCHEME = 5
 NELECT = 7.0
 IBRION = 0
 TITEL = PAW_PBE O
 ions per type = 1
 direct lattice vectors
  5 0 0
  0 5 0
  0 0 5
 Iteration 1( 1)
 number of electron 7.125 magnetization
 Solvation Ediel_sol = 3.25
 E-fermi : -4.0123
 Fermi energy: -4.012345
 Fermi energy: -4.012345
 Iteration 1( 1)
 E-fermi : 0.25
 POSITION TOTAL-FORCE (eV/Angst)
 ----------------------------------
 0 0 0 0 0 0
 FREE ENERGIE OF THE ION-ELECTRON SYSTEM (eV)
 free  energy TOTEN = -12.1 eV
 energy without entropy= -12.0  energy(sigma->0) = -12.05
 kinetic energy EKIN = 0.25
 kin. lattice EKIN_LAT= 0.0 (temperature 300 K)
 total energy ETOTAL = -11.8
 Iteration 2( 1)
 number of electron 7.375 magnetization
 E-fermi : -4.4
 POSITION TOTAL-FORCE (eV/Angst)
 ----------------------------------
 0.5 0 0 0 0 0
 FREE ENERGIE OF THE ION-ELECTRON SYSTEM (eV)
 free energy TOTEN = -12.3 eV
 energy without entropy= -12.2  energy(sigma->0) = -12.25
 Iteration 3( 1)
 number of electron 9.0 magnetization
 E-fermi : 10.1
""")
    doc = load_document(path)
    first, last = doc.frames
    assert first.info['vasp_fermi_records_ev'] == [-4.012345, .25]
    assert first.info['vasp_ediel_sol_ev'] == 3.25
    assert first.info['vasp_md_temperature_k'] == 300
    assert first.info['vasp_nelect_initial'] == 7
    assert first.info['vasp_nelect'] == 7.125
    assert first.info['vasp_targetmu'] == -4.25
    assert first.info['vasp_lcep'] and first.info['vasp_lsol']
    assert 'vasp_ediel_sol_ev' not in last.info
    assert 'vasp_md_temperature_k' not in last.info
    assert last.info['vasp_fermi_records_ev'] == [-4.4]
    assert last.info['vasp_nelect'] == 7.375
    assert last.energy_ev == pytest.approx(-12.25)
    assert last_outcar_frame(path).info['vasp_nelect'] == 7.375
