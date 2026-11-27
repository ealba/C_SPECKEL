# 2D Speckle Potential Generalization - Changes Summary

## Overview
This document describes the changes made to generalize the speckle potential implementation from 1D-only to support both 1D and 2D cases. The implementation follows the approach used in `generate_harm_pot_with_disorder_2d.py` and extends it to the C/CUDA code.

## Files Modified

### 1. `speckle_profile.h`
**Purpose**: Core speckle field generation using FFTW

#### Changes:
- **New Function**: `speckle_profile_2d()`
  - Generates 2D speckle patterns using 2D FFT
  - Parameters:
    - `seed`: Random number generator seed (compatible with NumPy)
    - `nx`, `ny`: Grid dimensions
    - `pad_factor_x`, `pad_factor_y`: Separate padding factors for each dimension (control correlation length)
    - `normalize`: Normalization mode ("max", "mean", or "none")
    - `output`: Output array (size nx × ny, row-major order: `output[ix * ny + iy]`)
  
  - Key implementation details:
    - Uses 2D FFT via FFTW (`fftw_plan_dft_2d`)
    - Generates random phases only in central region of padded array
    - Normalizes by maximum intensity (default "max" mode)
    - Thread-safe with FFTW planner locking
    - Returns error codes compatible with 1D version

- **Preserved**: Original `speckle_profile()` function for backward compatibility with 1D code

### 2. `problem-definition.h`
**Purpose**: CUDA kernel for external potential application

#### Changes:

##### A. `v_ext()` function (External Potential)
- **Old behavior**: Only indexed by `ix` (1D-only)
  ```cuda
  double V_ext = pref * speckle[ix];
  ```

- **New behavior**: Dimensionality-aware indexing
  ```cuda
  int index;
  #if CODEDIM == 1
      index = ix;
  #elif CODEDIM == 2
      index = ix * NY + iy;
  #else
      index = ix;  // fallback
  #endif
  double V_ext = pref * speckle[index];
  ```
  
- **Rationale**: 
  - For 1D: speckle array is 1D, indexed by ix only
  - For 2D: speckle array is 2D (flattened), indexed as `ix * NY + iy` (row-major order)
  - Compiler selects correct indexing scheme based on `CODEDIM` macro

##### B. `get_extra_data_size()` function
- **Old behavior**: Only allocated `NX * sizeof(double)` (1D)
  ```c
  return (size_t)NX * sizeof(double);
  ```

- **New behavior**: Dimensionality-aware allocation
  ```c
  #if CODEDIM == 1
      return (size_t)NX * sizeof(double);
  #elif CODEDIM == 2
      return (size_t)NX * NY * sizeof(double);
  #else
      return (size_t)NX * sizeof(double);
  #endif
  ```

- **Rationale**: 2D speckle requires `NX * NY` elements instead of just `NX`

##### C. `load_extra_data()` function
- **Old behavior**: Only supported 1D speckle generation
- **New behavior**: Branches on `CODEDIM` to handle both 1D and 2D

**For 1D (CODEDIM == 1)**:
  - Uses existing `speckle_profile()` function
  - Parameters unchanged:
    - `params[20]`: padding factor (x-direction)
    - `params[21]`: random seed

**For 2D (CODEDIM == 2)**:
  - Uses new `speckle_profile_2d()` function
  - Parameters expanded:
    - `params[20]`: padding factor (x-direction)
    - `params[21]`: padding factor (y-direction)
    - `params[22]`: random seed (shifted from original `params[21]`)
  
  - Calls:
    ```c
    int status = speckle_profile_2d((int64_t)params[22], NX, NY, 
                                    params[20], params[21], "max",
                                    (double *)extra_data);
    ```

- **Thread Safety**: Both branches use `pthread_mutex_lock` to serialize FFTW planner access

## Implementation Details

### Memory Layout
The 2D speckle array is flattened in row-major order:
```
output[ix * NY + iy]  <==> output(ix, iy)
```

This matches NumPy's default C-order (row-major) and the Python implementation.

### Random Number Generation
Both 1D and 2D use the same Mersenne Twister (MT19937) RNG as Python's `numpy.random.RandomState` for reproducibility across Python and C/CUDA code.

### Correlation Length
Controlled via padding factor:
- Higher padding factor → smaller correlation length
- In Python: `correlation_length = 0.5 * dx * pad_factor`
- Default: `pad_factor = 5.4`

### Normalization
Default: "max" normalization normalizes the speckle intensity to [0, 1] range (maximum = 1)

## Input Parameter Mapping

### For 1D (CODEDIM == 1):
| Parameter | Meaning |
|-----------|---------|
| `params[0]` | Speckle amplitude (pre-scaling) |
| `params[1-4]` | Smooth step function parameters |
| `params[20]` | Padding factor or correlation length |
| `params[21]` | Random seed |

### For 2D (CODEDIM == 2):
| Parameter | Meaning |
|-----------|---------|
| `params[0]` | Speckle amplitude (pre-scaling) |
| `params[1-4]` | Smooth step function parameters |
| `params[20]` | Padding factor (x-direction) |
| `params[21]` | Padding factor (y-direction) |
| `params[22]` | Random seed |

## Compilation Requirements

### Dependencies
- FFTW3 library (for `speckle_profile_2d`)
- CUDA/C compiler with C99 support
- Threading support (pthread)

### Compiler Macros
- `CODEDIM`: Must be defined (1 or 2) to select correct code path
- `NX`, `NY`: Grid dimensions
- `DX`, `DY`: Grid spacing (used in `load_extra_data` for scaling)

## Backward Compatibility

✅ **Fully backward compatible** with existing 1D code:
- Original `speckle_profile()` function preserved
- 1D code paths unchanged (compile with `CODEDIM=1`)
- Parameter mapping for 1D remains identical

## Testing Recommendations

### For 1D Mode (CODEDIM == 1):
- Verify speckle pattern generation matches Python `generate_harm_pot_with_disorder_1d.py`
- Compare with pre-existing results

### For 2D Mode (CODEDIM == 2):
- Compare generated speckle pattern with Python `generate_harm_pot_with_disorder_2d.py`
  - Use same seed, grid sizes, and padding factors
  - Verify bit-exact matching or statistical equivalence
- Test various padding factors to ensure correlation length scaling works correctly
- Verify memory allocation: should be `NX * NY * sizeof(double)`

### Cross-dimension Testing:
- Run same system in both 1D and 2D to verify physical consistency
- Ensure energy calculations are correct with new indexing

## Notes for Future Development

1. **3D Support**: Can extend to 3D by adding `speckle_profile_3d()` and updating `load_extra_data()` similarly

2. **Parameter Validation**: Consider adding more robust validation of `params` array bounds to prevent out-of-bounds reads

3. **Performance**: 2D FFT can be memory-intensive for large grids; monitor GPU memory usage

4. **Generalization**: Consider using a unified `speckle_profile_nd()` function that handles arbitrary dimensions, but this would require more complex indexing

## Example Usage in Input File

For 2D simulation with 48×112 grid, seed=42, padding factors 5.4 for both dimensions:
```
params[0]  = <amplitude>
params[1]  = <t_start>
params[2]  = <t_rise>
params[3]  = <t_sustain>
params[4]  = <t_fall>
params[20] = 5.4         # pad_factor_x
params[21] = 5.4         # pad_factor_y
params[22] = 42.0        # seed (must be floating point, will be cast to int)
```

## Author Notes

This generalization maintains the physics and numerical approach from Alexander Gunthamn's Python implementation while extending it to work efficiently on CUDA devices in both 1D and 2D configurations.
