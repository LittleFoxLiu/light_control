"""Shared audio-band convention and migration from the former six-band layout.

References (boundaries are conventions, not a formal standard):
https://audient.com/tutorial/frequency-ranges-explained/
https://www.basnaudio.com/blogs/basn-blog/the-audio-frequency-spectrum-explained
"""

BAND_EDGES = (20, 60, 250, 500, 2000, 4000, 6000, 20000)
BAND_NAMES = ("Sub bass", "Bass", "Low mids", "Mids", "Upper mids", "Presence", "Brilliance")
BAND_RANGES = ("20-60 Hz", "60-250 Hz", "250-500 Hz", "500 Hz-2 kHz", "2-4 kHz", "4-6 kHz", "6-20 kHz")
SHORT_RANGES = ("20-60", "60-250", "250-500", "500-2k", "2-4k", "4-6k", "6-20k")
GRAPH_NAMES = ("Sub", "Bass", "Low mid", "Mid", "Upper mid", "Presence", "Brilliance")
BAND_COUNT = len(BAND_NAMES)
DEFAULT_WEIGHTS = (1.8, 1.6, .8, .35, .45, .45, .7)


def migrate_legacy_bands(values):
    """Split old 2-6kHz settings equally by assigning the gain to both new bands.

    Gains are copied, not divided: disjoint band energies add in quadrature.
    The same correspondence keeps existing dead zones and smoothing times.
    """
    if isinstance(values, (list, tuple)) and len(values) == 6:
        return (*values[:5], values[4], values[5])
    return values


def band_metadata():
    return dict(count=BAND_COUNT, names=BAND_NAMES, ranges=BAND_RANGES,
                shortRanges=SHORT_RANGES, graphNames=GRAPH_NAMES, edges=BAND_EDGES,
                defaultWeights=DEFAULT_WEIGHTS)
