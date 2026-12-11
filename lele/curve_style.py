"""Display-only controls shared by sampled one-dimensional plots."""
import numpy as np


def gaussian_samples(values, sigma):
    """Smooth each contiguous run independently, preserving gaps and sample indices."""
    values = np.asarray(values, dtype=float)
    if sigma <= 0 or len(values) < 2:
        return values
    from scipy.ndimage import gaussian_filter1d
    finite = np.isfinite(values)
    if finite.all():
        return gaussian_filter1d(values, sigma, mode='nearest')
    result = values.copy()
    edges = np.flatnonzero(np.diff(np.r_[False, finite, False]))
    for start, stop in edges.reshape(-1, 2):
        result[start:stop] = gaussian_filter1d(values[start:stop], sigma, mode='nearest')
    return result


class CurveControls:
    def __init__(self, layout, refresh, width=1.5, *, energy_sigma=False):
        from PySide6.QtWidgets import QDoubleSpinBox, QHBoxLayout, QLabel
        row = QHBoxLayout()
        self.width = QDoubleSpinBox()
        self.sigma = QDoubleSpinBox()
        for spin, title, minimum, maximum, value, step in (
                (self.width, 'Line width (pt)', .1, 15., width, .1),
                (self.sigma, 'Gaussian σ (eV)' if energy_sigma else 'Gaussian σ (points)', 0., 100., 0., .01 if energy_sigma else .25)):
            spin.setRange(minimum, maximum)
            spin.setDecimals(2)
            spin.setSingleStep(step)
            spin.setValue(value)
            spin.setKeyboardTracking(False)
            spin.setAccessibleName(title)
            row.addWidget(QLabel(title))
            row.addWidget(spin)
            spin.valueChanged.connect(lambda _value: refresh())
        self.sigma.setToolTip('Gaussian width in eV. Zero shows the original sticks.' if energy_sigma else 'Gaussian standard deviation in samples. Zero shows the original curve.')
        row.addStretch()
        layout.addLayout(row)

    def values(self, y):
        return gaussian_samples(y, self.sigma.value())

    def plot(self, ax, x, y, *args, **kwargs):
        if self.sigma.value() and not np.isfinite(x).all():
            y = np.where(np.isfinite(x), y, np.nan)
        return ax.plot(x, self.values(y), *args, linewidth=self.width.value(), **kwargs)
