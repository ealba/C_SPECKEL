# User Guide: 1D/2D Speckle Potential Implementation

## Quick Start

### For 1D Simulations (CODEDIM=1)

The code works exactly as before. No changes needed to your input parameters:

```
# Example input file for 1D speckle
params[0]  = 1.0         # Speckle amplitude (scaling factor)
params[1]  = 0.0         # Smooth step: t_start
params[2]  = 1.0         # Smooth step: t_rise
params[3]  = 10.0        # Smooth step: t_sustain
params[4]  = 1.0         # Smooth step: t_fall
params[20] = 5.4         # Padding factor (controls correlation length)
params[21] = 42          # Random seed
```

**Compilation:**
```bash
compile_script -DCODEDIM=1 -DNX=112 -DNY=1
```

### For 2D Simulations (CODEDIM=2)

**Compilation:**
```bash
compile_script -DCODEDIM=2 -DNX=48 -DNY=112
```

**Input Parameters:**
```
# Example input file for 2D speckle
params[0]  = 1.0         # Speckle amplitude (scaling factor)
params[1]  = 0.0         # Smooth step: t_start
params[2]  = 1.0         # Smooth step: t_rise
params[3]  = 10.0        # Smooth step: t_sustain
params[4]  = 1.0         # Smooth step: t_fall
params[20] = 5.4         # Padding factor (x-direction)
params[21] = 5.4         # Padding factor (y-direction) [NEW]
params[22] = 42          # Random seed [SHIFTED from params[21]]
```

**Key Differences from 1D:**
- `params[21]` now holds padding factor for y-direction (instead of seed)
- `params[22]` holds the random seed (shifted from `params[21]`)
- Must compile with both `NX` and `NY` defined

## Understanding Padding Factor

The padding factor controls the **correlation length** of the speckle pattern:

```
correlation_length = 0.5 * grid_spacing * pad_factor
```

### Physical Interpretation
- **Smaller pad_factor** → Shorter correlation length → Finer speckle pattern
- **Larger pad_factor** → Longer correlation length → Coarser speckle pattern
- **Default**: 5.4 (empirically chosen balance)

### For Anisotropic Systems
In 2D, you can use different padding factors for each direction to create anisotropic disorder:

```
# Example: finer features in x, coarser in y
params[20] = 3.0         # pad_factor_x (finer features)
params[21] = 7.0         # pad_factor_y (coarser features)
```

## Random Seed for Reproducibility

Both 1D and 2D use the **Mersenne Twister (MT19937)** RNG, compatible with NumPy's legacy `RandomState`.

### Generating Multiple Realizations

**For 1D:**
```
Realization 1: params[21] = 42
Realization 2: params[21] = 43
Realization 3: params[21] = 44
# ...
```

**For 2D:**
```
Realization 1: params[22] = 42
Realization 2: params[22] = 43
Realization 3: params[22] = 44
# ...
```

Each seed produces a unique, reproducible speckle pattern.

## Smooth Step Time Evolution

The speckle potential is multiplied by a smooth step function:

```
V_speckle(x, y, t) = Amplitude × A(t) × S(x, y)
```

Where:
- `S(x, y)` is the static speckle field
- `A(t)` is the smooth step function controlled by `params[1-4]`

The smooth step function:
- Starts at 0 for t < params[1]
- Rises from 0 to 1 during params[1] to params[1]+params[2]
- Sustains at 1 for duration params[3]
- Falls from 1 to 0 during params[1]+params[2]+params[3] to ...+params[4]
- Ends at 0 for t > ...

**Visual Timeline:**
```
A(t)
  1 |      ___________
    |     /           \
  0 |____/             \____
         |< trise >|< ts >|< tfall >
         t_start
```

## Verification: Matching Python and C/CUDA

### Python Generation (generate_harm_pot_with_disorder_2d.py)

```python
# Generate and save to HDF5
python3 generate_harm_pot_with_disorder_2d.py
# Output: speckel_2D.h5

# Verify statistics
import h5py
import numpy as np
with h5py.File('speckel_2D.h5', 'r') as f:
    speckle_pot = f['REAL'][()]
    print(f"Mean: {np.mean(speckle_pot)}")
    print(f"Min:  {np.min(speckle_pot)}")
    print(f"Max:  {np.max(speckle_pot)}")
    print(f"Shape: {speckle_pot.shape}")
```

### C/CUDA Generation

The same speckle pattern should be generated during simulation if you:
1. Use the same `NX`, `NY` values
2. Use the same `pad_factor_x`, `pad_factor_y`
3. Use the same seed
4. Same grid spacing `DX`, `DY` (affects correlation length calculation)

### Expected Statistics
For uniform distribution with "max" normalization:
- Min: ~0.0
- Max: 1.0 (by definition)
- Mean: typically 0.4-0.6 (depends on seed)

## Troubleshooting

### Problem: "speckle_2d: invalid extra_data buffer"

**Cause**: Memory allocation mismatch
- **Solution**: Ensure compilation flags match:
  - `CODEDIM=2` and both `NX` and `NY` are defined
  - Input file has proper grid dimensions

### Problem: "speckle_2d: params[22] must be an integer seed"

**Cause**: Random seed parameter is non-finite or out of range
- **Solution**: Check input file:
  ```
  params[22] must be a floating-point number in [0, 4294967295]
  representing the integer seed
  ```

### Problem: Speckle pattern doesn't match Python

**Causes**:
1. Different seeds → Use same seed in both
2. Different grid sizes → Ensure `NX`, `NY` match
3. Different padding factors → Set `params[20]` and `params[21]` to match Python values
4. Different normalization → Code uses "max" normalization by default

**Verification Script:**
```bash
# 1. Generate Python speckle with known seed
python3 generate_harm_pot_with_disorder_2d.py

# 2. Set C/CUDA input parameters to match Python settings:
#    - Same seed (params[22])
#    - Same grid (NX, NY)
#    - Same padding factors (params[20], params[21])
#    - Same grid spacing (compile-time DX, DY)

# 3. Run C/CUDA simulation and check output
# 4. Compare speckle statistics in output vs HDF5 file
```

## Common Parameter Sets

### Small System (Testing/Debugging)
```
# 1D: 112 points
NX=112, NY=1
pad_factor = 5.4
seed = 123

# 2D: 48×112 (matches Alex Gunthamn's setup)
NX=48, NY=112
pad_factor_x = 5.4
pad_factor_y = 5.4
seed = 123
```

### Medium System
```
# 1D: 256 points
NX=256, NY=1
pad_factor = 5.4
seed = 42

# 2D: 128×256
NX=128, NY=256
pad_factor_x = 5.4
pad_factor_y = 5.4
seed = 42
```

### Large System (Production)
```
# 2D: 512×512
NX=512, NY=512
pad_factor_x = 5.4
pad_factor_y = 5.4
seed = 42
# Expect significant memory usage for speckle generation
```

## Memory Requirements

### Allocation Size
- **1D**: `NX × sizeof(double)` = NX × 8 bytes
- **2D**: `NX × NY × sizeof(double)` = NX × NY × 8 bytes

### Examples
- 1D (NX=112): ~1 KB
- 2D (48×112): ~43 KB
- 2D (512×512): ~2 MB

This is typically negligible compared to density arrays and other simulation data.

## Performance Considerations

### Computation Time
- **1D FFT**: O(NX log NX) - very fast (~ms for typical sizes)
- **2D FFT**: O(NX × NY × log(NX × NY)) - still fast (~ms even for 512×512)
- Performed only once during initialization (`load_extra_data()`)

### GPU Memory
If running on GPU, speckle array resides in device memory alongside density arrays.

### Thread Safety
Both 1D and 2D use `pthread_mutex_lock()` to serialize FFTW planner access. Safe for multi-threaded applications.

## Advanced: Anisotropic Disorder

Create disorder with different spatial scales in different directions:

```
# Example: 2D system with weak disorder in x, strong in y
params[20] = 10.0        # pad_factor_x (long correlation length)
params[21] = 2.0         # pad_factor_y (short correlation length)
params[22] = 42          # seed
```

This creates speckle that varies slowly in x but rapidly in y—useful for modeling 1D optical lattices or striped disorder.

## Citation

If you use this implementation, cite:
- Alexander Gunthamn's Python implementation (original method)
- This CUDA/C generalization

## References

- FFTW Documentation: https://www.fftw.org/fftw3_doc/
- NumPy Random State: https://numpy.org/doc/stable/reference/random/legacy.html
- Mersenne Twister: http://www.math.sci.hiroshima-u.ac.jp/m-mat/MT/mt19937ar.c
