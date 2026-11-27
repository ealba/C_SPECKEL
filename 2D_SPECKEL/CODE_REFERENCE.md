# Technical Code Reference: 2D Speckle Implementation

## Quick Reference: Key Code Changes

### 1. External Potential Indexing (problem-definition.h)

**Before (1D only):**
```cuda
const double *speckle = (const double *)extra_data;
double V_ext = pref * speckle[ix];
```

**After (1D and 2D):**
```cuda
const double *speckle = (const double *)extra_data;

// Generalized indexing for 1D and 2D cases
// For 1D: index = ix
// For 2D: index = ix * NY + iy
int index;
#if CODEDIM == 1
    index = ix;
#elif CODEDIM == 2
    index = ix * NY + iy;
#else
    index = ix;  // fallback for other dimensions
#endif

double V_ext = pref * speckle[index];
```

### 2. Memory Allocation (problem-definition.h)

**Before:**
```c
extern "C" size_t get_extra_data_size(double *params)
{
    return (size_t)NX * sizeof(double);
}
```

**After:**
```c
extern "C" size_t get_extra_data_size(double *params)
{
    // For 1D: NX elements
    // For 2D: NX * NY elements
#if CODEDIM == 1
    return (size_t)NX * sizeof(double);
#elif CODEDIM == 2
    return (size_t)NX * NY * sizeof(double);
#else
    return (size_t)NX * sizeof(double);
#endif
}
```

### 3. Data Loading with Dimension Detection (problem-definition.h)

**Key Branch Structure:**
```c
extern "C" int load_extra_data(size_t extra_data_size, void *extra_data, double *params)
{
    double kF = 1.0;
    double eF = kF*kF/2.0;
    params[0] = params[0]*eF;
    
#if CODEDIM == 1
    // --- 1D BRANCH ---
    params[20] = 2.0*params[20]/(kF*DX);
    
    // Validation for 1D
    if (extra_data_size != (size_t)NX * sizeof(double)) {
        return SPECKLE_INVALID_ARGUMENT;
    }
    
    // Call 1D speckle generation
    int status = speckle_profile((int64_t)params[21], NX, params[20], "max",
                                 (double *)extra_data);
    return status;

#elif CODEDIM == 2
    // --- 2D BRANCH ---
    params[20] = 2.0*params[20]/(kF*DX);  // pad_factor_x
    
    // Validation for 2D
    if (extra_data_size != (size_t)NX * NY * sizeof(double)) {
        return SPECKLE_INVALID_ARGUMENT;
    }
    
    // Call 2D speckle generation
    int status = speckle_profile_2d((int64_t)params[22], NX, NY, 
                                    params[20], params[21], "max",
                                    (double *)extra_data);
    return status;

#else
    return SPECKLE_INVALID_ARGUMENT;
#endif
}
```

## New Function Signature

### speckle_profile_2d() - Full Implementation

```c
/*
 * Fill output[0..(nx*ny)-1] with 2D speckle profile values using 2D FFT.
 * The output is organized as output[ix * ny + iy].
 * Uses pad_factor_x and pad_factor_y to control correlation lengths in each direction.
 * seed must be in [0, 2^32-1], as for NumPy's legacy RandomState.
 */
static int speckle_profile_2d(int64_t seed, int nx, int ny, 
                              double pad_factor_x, double pad_factor_y,
                              const char *normalize, double *output)
{
    // === Input Validation ===
    if (seed < 0 || seed > 0xffffffffU || nx < 2 || ny < 2 || 
        !(pad_factor_x > 0.0) || !(pad_factor_y > 0.0) ||
        normalize == NULL || output == NULL ||
        (strcmp(normalize, "max") != 0 && strcmp(normalize, "mean") != 0 &&
         strcmp(normalize, "none") != 0))
        return SPECKLE_INVALID_ARGUMENT;

    // === Calculate random phase field size ===
    int count_x = (int)((double)nx / pad_factor_x);
    int count_y = (int)((double)ny / pad_factor_y);
    if (count_x < 1) count_x = 1;
    if (count_y < 1) count_y = 1;
    
    int lower_x = (nx - count_x) / 2;  // center alignment
    int lower_y = (ny - count_y) / 2;

    // === Allocate FFT workspace ===
    fftw_complex *field = (fftw_complex *)fftw_malloc((size_t)nx * ny * sizeof(*field));
    if (field == NULL)
        return SPECKLE_ALLOCATION_FAILED;
    
    // === Create 2D FFT plan ===
    fftw_plan plan = fftw_plan_dft_2d(nx, ny, field, field, FFTW_FORWARD, FFTW_ESTIMATE);
    if (plan == NULL) {
        fftw_free(field);
        return SPECKLE_FFT_FAILED;
    }

    // === Initialize field to zero ===
    for (int i = 0; i < nx * ny; ++i) {
        field[i][0] = 0.0;
        field[i][1] = 0.0;
    }

    // === Fill central region with random phases ===
    struct speckle_mt19937 rng;
    speckle_mt_seed(&rng, (uint32_t)seed);
    const double two_pi = 6.283185307179586476925286766559;
    
    for (int i = 0; i < count_x; ++i) {
        for (int j = 0; j < count_y; ++j) {
            uint32_t a = speckle_mt_next(&rng) >> 5;
            uint32_t b = speckle_mt_next(&rng) >> 6;
            double phase = two_pi * ((a * 67108864.0 + b) / 9007199254740992.0);
            
            int idx = (lower_x + i) * ny + (lower_y + j);  // Row-major indexing
            field[idx][0] = cos(phase);
            field[idx][1] = sin(phase);
        }
    }

    // === Execute FFT ===
    fftw_execute(plan);

    // === Compute normalization scale ===
    double sum = 0.0;
    for (int i = 0; i < nx * ny; ++i)
        sum += field[i][0] * field[i][0] + field[i][1] * field[i][1];
    double scale = sqrt(sum);

    // === Compute intensity and find maximum ===
    double maximum = 0.0;
    sum = 0.0;
    int status = SPECKLE_OK;
    
    for (int i = 0; i < nx * ny; ++i) {
        double re = field[i][0] / scale;
        double im = field[i][1] / scale;
        output[i] = re * re + im * im;  // Intensity
        sum += output[i];
        if (output[i] > maximum)
            maximum = output[i];
    }

    // === Apply normalization ===
    if (strcmp(normalize, "max") == 0)
        scale = maximum;
    else if (strcmp(normalize, "mean") == 0)
        scale = sum / (nx * ny);
    else
        scale = 1.0;

    for (int i = 0; i < nx * ny; ++i) {
        output[i] /= scale;
        if (!isfinite(output[i]))
            status = SPECKLE_NONFINITE_RESULT;
    }

    // === Cleanup ===
    fftw_destroy_plan(plan);
    fftw_free(field);
    return status;
}
```

## Memory Layout Diagram

### 1D Case
```
Grid:    |-------- NX --------|
Data:    [0][1][2]...[NX-1]
Index:   ix
```

### 2D Case
```
Grid:    
         iy
         |-------- NY --------|
    ix   +--------+--------+---+
    0    | 0      | 1      | ..| (row 0)
    1    | NY     | NY+1   | ..| (row 1)
    .    | ...    | ...    | ..| (row ...)
    NX-1 | (NX-1)*NY | ...  | ..| (row NX-1)

Data Layout (Row-Major):
[0, 1, 2, ..., NY-1, NY, NY+1, ..., 2*NY-1, ..., (NX-1)*NY, ...]

Index Calculation:
index = ix * NY + iy
```

## Enum: Return Status Codes

```c
enum speckle_status {
    SPECKLE_OK = 0,                    // Success
    SPECKLE_INVALID_ARGUMENT,          // Invalid input parameters
    SPECKLE_ALLOCATION_FAILED,         // Memory allocation failed
    SPECKLE_FFT_FAILED,                // FFT plan creation failed
    SPECKLE_NONFINITE_RESULT           // NaN or Inf in output
};
```

## Comparison: Python vs. C/CUDA Implementation

### Python 2D Generation (from generate_harm_pot_with_disorder_2d.py)
```python
# Create random phase pattern
Q0 = np.random.rand(
    max(1, int(Mx / pad_factor_x)),
    max(1, int(My / pad_factor_y)),
)

# Center it
phase_arr = np.exp(2.0j * np.pi * Q0)
phase_arr_padded = np.full((Mx, My), 0.0 + 0.0j)
phase_arr_padded[lower_x:upper_x, lower_y:upper_y] = phase_arr

# 2D FFT
U1 = np.fft.fftn(phase_arr_padded, axes=(0, 1))
U1 = U1 / np.sqrt(np.sum(np.abs(U1) ** 2))

# Intensity
U1_abs = np.abs(U1) ** 2
speckle_pot = speckle_amplitude * U1_abs
speckle_pot = speckle_pot / np.max(speckle_pot)
```

### C/CUDA 2D Generation (speckle_profile_2d)
```c
// Equivalent logic implemented in C using FFTW
// Key differences:
// 1. Uses MT19937 RNG instead of NumPy's random state
// 2. Uses FFTW instead of NumPy FFT
// 3. Flattened 2D array (row-major indexing)
// 4. Manual normalization loop instead of NumPy broadcasting
```

## Potential Issues and Solutions

### Issue 1: Array Indexing Error
**Problem**: Using `speckle[ix]` for 2D data would only access first row
**Solution**: Use conditional compilation to select correct indexing

### Issue 2: Memory Allocation Mismatch
**Problem**: Allocating `NX` elements for 2D (requires `NX*NY`)
**Solution**: Size calculation in `get_extra_data_size()` based on `CODEDIM`

### Issue 3: FFTW Thread Safety
**Problem**: Multiple threads calling FFTW plan creation causes races
**Solution**: Use `pthread_mutex_lock()` to serialize planner access (already in original code)

### Issue 4: Parameter Array Bounds
**Problem**: For 2D, params[21] and params[22] must be defined
**Solution**: Document parameter layout and validate in `load_extra_data()`

## Compilation Example

```bash
# 1D Compilation
nvcc -DCODEDIM=1 -DNX=112 -DNY=1 -c problem-definition.h

# 2D Compilation
nvcc -DCODEDIM=2 -DNX=48 -DNY=112 -c problem-definition.h
```

## Validation Checklist

- [ ] speckle_profile_2d() generates non-negative values in [0, 1]
- [ ] Output dimensions match NX × NY
- [ ] Mean speckle value is reasonable (~0.5 for uniform distribution)
- [ ] Spatial correlation length matches padding factor
- [ ] Seed reproducibility: same seed → identical output
- [ ] FFTW cleanup prevents memory leaks
- [ ] Thread safety with concurrent calls
- [ ] Grid spacing (DX, DY) properly accounted for in padding factor
