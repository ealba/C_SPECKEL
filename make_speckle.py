#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Generate one correlated speckle realization as a raw float64 BIN file.

This is the numerical core of Ernesto's generate_harm_pot_with_disorder_1d.py
(random unit phases in a narrow band -> FFT -> intensity |U|^2), written so that
it runs on DWARF's Python 2.6 + NumPy 1.4 and needs no PyTables / HDF5 step.
The BIN layout is the same as change_potential_fromh5_to_bin_ANYDIM.py writes:
little-endian float64, C order, no header.

For the same seed, NX and pad factor the profile is identical to what Ernesto's
generator produces after np.random.seed(seed) (legacy Mersenne-Twister stream).

Examples
  python make_speckle.py --seed 7 --nx 112 --out speckel_1D_seed_7.bin
  python make_speckle.py --seed 7 --nx 112 --normalize mean --out s.bin
  python make_speckle.py --check speckel_1D.bin
"""
from __future__ import division, print_function
import hashlib
import optparse
import sys

import numpy as np


def speckle_profile(seed, nx, pad_factor=5.4, normalize='max'):
    """Return the 1D speckle intensity, normalized as requested."""
    if nx < 2:
        raise ValueError('nx must be >= 2')
    if pad_factor <= 0:
        raise ValueError('pad factor must be positive')
    np.random.seed(int(seed))
    q0 = np.random.rand(max(1, int(nx / pad_factor)))
    lower = (nx - q0.shape[0]) // 2
    padded = np.zeros(nx, dtype=complex)
    padded[lower:lower + q0.shape[0]] = np.exp(2.0j * np.pi * q0)
    u1 = np.fft.fft(padded)
    u1 = u1 / np.sqrt(np.sum(np.abs(u1) ** 2))
    intensity = np.abs(u1) ** 2
    if normalize == 'max':        # Ernesto's convention: max(s) = 1
        s = intensity / intensity.max()
    elif normalize == 'mean':     # <s> = 1, so V0 is the mean disorder strength
        s = intensity / intensity.mean()
    elif normalize == 'none':
        s = intensity
    else:
        raise ValueError('normalize must be max, mean or none')
    if not np.all(np.isfinite(s)):
        raise ValueError('non-finite values produced')
    return np.asarray(s, dtype='<f8')


def describe(s):
    c = s - s.mean()
    acf = np.fft.ifft(np.abs(np.fft.fft(c)) ** 2).real
    acf = acf / acf[0] if acf[0] > 0 else acf
    half = int(np.argmax(acf < 0.5)) if np.any(acf < 0.5) else -1
    return ('points=%d min=%.6g max=%.6g mean=%.6g std=%.6g acf_half_width_cells=%d'
            % (s.size, s.min(), s.max(), s.mean(), s.std(), half))


def sha256(path):
    h = hashlib.sha256()
    f = open(path, 'rb')
    try:
        while True:
            b = f.read(1048576)
            if not b:
                break
            h.update(b)
    finally:
        f.close()
    return h.hexdigest()


def main(argv=None):
    p = optparse.OptionParser(usage=__doc__)
    p.add_option('--seed', type='int', help='realization seed (integer)')
    p.add_option('--nx', type='int', help='number of grid points (must equal NX of the build)')
    p.add_option('--pad-factor', type='float', default=5.4, help='Ernesto pad_factor_x (default 5.4)')
    p.add_option('--normalize', choices=['max', 'mean', 'none'], default='max')
    p.add_option('--out', help='output BIN path')
    p.add_option('--check', help='only print statistics of an existing BIN')
    opts, args = p.parse_args(argv)
    if opts.check:
        s = np.fromfile(opts.check, dtype='<f8')
        print(describe(s))
        print('sha256=%s' % sha256(opts.check))
        return 0
    if opts.seed is None or opts.nx is None or not opts.out:
        p.error('--seed, --nx and --out are required')
    s = speckle_profile(opts.seed, opts.nx, opts.pad_factor, opts.normalize)
    s.tofile(opts.out)
    print('seed=%d %s normalize=%s -> %s' % (opts.seed, describe(s), opts.normalize, opts.out))
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception:
        e = sys.exc_info()[1]
        print('ERROR: %s' % e, file=sys.stderr)
        sys.exit(2)
