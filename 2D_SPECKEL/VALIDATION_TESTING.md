# Validation & Testing Guide: 2D Speckle Implementation

## Overview

This document provides procedures to validate and test the 2D speckle potential implementation, ensuring correctness, performance, and reproducibility.

## Test Categories

### 1. Unit Tests (Speckle Generation)

#### Test 1.1: 1D Generation Backward Compatibility
**Objective**: Verify 1D generation still matches original implementation

**Procedure**:
```bash
# A. Compile original 1D code
gcc -DCODEDIM=1 -DNX=112 -DNY=1 -o test_1d_old speckle_profile.h

# B. Compile new generalized code
gcc -DCODEDIM=1 -DNX=112 -DNY=1 -o test_1d_new speckle_profile.h

# C. Run with identical seed
./test_1d_old -seed 42
./test_1d_new -seed 42

# D. Compare output arrays
# Expected: Bit-exact match (or within machine epsilon)
```

**Success Criteria**:
- ✅ Output arrays identical (or differ only by < 1e-15)
- ✅ Mean value consistent
- ✅ Max value = 1.0 (normalized)
- ✅ Min value ≥ 0

#### Test 1.2: 2D Generation Validation
**Objective**: Verify 2D generation against Python reference

**Procedure**:

```bash
# A. Generate Python reference
python3 generate_harm_pot_with_disorder_2d.py \
  --seed 42 \
  --Mx 48 --My 112 \
  --pad_factor_x 5.4 --pad_factor_y 5.4 \
  --output python_speckle_42.h5

# B. Extract from HDF5
python3 -c "
import h5py
import numpy as np
with h5py.File('python_speckle_42.h5') as f:
    speckle = f['REAL'][()]
    np.save('python_speckle_42.npy', speckle)
    print('Shape:', speckle.shape)
    print('Mean:', np.mean(speckle))
    print('Min:', np.min(speckle))
    print('Max:', np.max(speckle))
"

# C. Compile C test with same parameters
gcc -DCODEDIM=2 -DNX=48 -DNY=112 -o test_2d -lfftw3 speckle_test.c

# D. Run C test
./test_2d -seed 42 -output c_speckle_42.bin

# E. Compare arrays
python3 -c "
import numpy as np
c_data = np.fromfile('c_speckle_42.bin', dtype=np.float64)
c_data = c_data.reshape((48, 112))
py_data = np.load('python_speckle_42.npy')

# Statistical comparison
print('Mean error:', np.mean(np.abs(c_data - py_data)))
print('Max error:', np.max(np.abs(c_data - py_data)))
print('RMS error:', np.sqrt(np.mean((c_data - py_data)**2)))

# Spatial correlation check
print('Corr coeff:', np.corrcoef(c_data.flatten(), py_data.flatten())[0,1])
"
```

**Success Criteria**:
- ✅ Mean error < 1e-10
- ✅ Max error < 1e-10 (bit-exact or close)
- ✅ Correlation coefficient > 0.999
- ✅ All values in [0, 1] range

#### Test 1.3: Seed Reproducibility
**Objective**: Verify same seed always produces identical output

**Procedure**:
```c
// test_reproducibility.c
#include "speckle_profile.h"
#include <stdio.h>
#include <string.h>

int main() {
    double output1[48*112];
    double output2[48*112];
    
    // Run 1: seed 42
    speckle_profile_2d(42, 48, 112, 5.4, 5.4, "max", output1);
    
    // Run 2: seed 42 again
    speckle_profile_2d(42, 48, 112, 5.4, 5.4, "max", output2);
    
    // Check byte-wise identity
    int diff = memcmp(output1, output2, 48*112*sizeof(double));
    
    if (diff == 0) {
        printf("✓ PASS: Identical output for same seed\n");
        return 0;
    } else {
        printf("✗ FAIL: Output differs for same seed\n");
        return 1;
    }
}
```

**Success Criteria**:
- ✅ Bit-exact reproduction for same seed
- ✅ Different seed produces different output

#### Test 1.4: Normalization Modes
**Objective**: Verify all normalization modes work correctly

**Procedure**:
```c
double output_max[48*112];
double output_mean[48*112];
double output_none[48*112];

speckle_profile_2d(42, 48, 112, 5.4, 5.4, "max", output_max);
speckle_profile_2d(42, 48, 112, 5.4, 5.4, "mean", output_mean);
speckle_profile_2d(42, 48, 112, 5.4, 5.4, "none", output_none);

// Check properties
printf("Max mode:  min=%.6f, max=%.6f\n", min(output_max), max(output_max));
printf("Mean mode: min=%.6f, mean=%.6f, max=%.6f\n", 
       min(output_mean), mean(output_mean), max(output_mean));
printf("None mode: min=%.6f, max=%.6f\n", min(output_none), max(output_none));
```

**Success Criteria**:
- ✅ "max": max value = 1.0
- ✅ "mean": mean value ≈ 1.0 (within statistical fluctuations)
- ✅ "none": normalized by FFT scale only

### 2. Integration Tests (Problem Definition)

#### Test 2.1: Memory Allocation Correctness
**Objective**: Verify correct size allocation for 1D and 2D

**Procedure**:
```c
double params_1d[30];
double params_2d[30];

// 1D case
#define CODEDIM 1
#define NX 112
#define NY 1
size_t size_1d = get_extra_data_size(params_1d);
printf("1D allocation: %zu bytes (expected %zu)\n", 
       size_1d, (size_t)NX * sizeof(double));
#undef CODEDIM
#undef NX
#undef NY

// 2D case
#define CODEDIM 2
#define NX 48
#define NY 112
size_t size_2d = get_extra_data_size(params_2d);
printf("2D allocation: %zu bytes (expected %zu)\n", 
       size_2d, (size_t)NX * NY * sizeof(double));
#undef CODEDIM
#undef NX
#undef NY
```

**Success Criteria**:
- ✅ 1D allocation = NX × 8 bytes
- ✅ 2D allocation = NX × NY × 8 bytes

#### Test 2.2: Index Calculation in v_ext
**Objective**: Verify correct speckle indexing in CUDA kernel

**Procedure**:
```cuda
// Host code to test indexing
double speckle_1d[112];
double speckle_2d[48*112];

// Fill test patterns
for (int i = 0; i < 112; i++) 
    speckle_1d[i] = i;  // Simple linear pattern

for (int i = 0; i < 48*112; i++)
    speckle_2d[i] = i;  // Simple linear pattern

// Test 1D: v_ext should return ix value
// At (ix=5, iy=0, iz=0):
int expected_1d = 5;
// Kernel should fetch speckle[5]

// Test 2D: v_ext should return ix*NY + iy value
// At (ix=2, iy=10, iz=0):
int expected_2d = 2 * 112 + 10;  // = 234
// Kernel should fetch speckle[234]
```

**Success Criteria**:
- ✅ 1D indexing matches ix only
- ✅ 2D indexing matches ix*NY + iy
- ✅ All array accesses within bounds

#### Test 2.3: Parameter Processing
**Objective**: Verify parameter scaling in load_extra_data

**Procedure**:
```c
double params[30];
double kF = 1.0;

// Set test parameters
params[0] = 2.0;        // Amplitude
params[20] = 5.4;       // Initial padding factor
params[22] = 42.0;      // Seed

// Call load_extra_data
int result = load_extra_data(size, buffer, params);

// Check parameter modification
printf("params[0] after: %.6f (expected ~%.6f)\n", 
       params[0], 2.0 * (kF*kF/2.0));
printf("params[20] after: %.6f (changed from 5.4)\n", 
       params[20]);
```

**Success Criteria**:
- ✅ params[0] scaled by Fermi energy
- ✅ params[20] transformed from correlation length to padding factor
- ✅ No parameters unexpectedly modified
- ✅ Function returns SPECKLE_OK (0)

### 3. Physical Tests

#### Test 3.1: Spatial Statistics
**Objective**: Verify speckle pattern has expected statistical properties

**Procedure**:
```python
import numpy as np

def analyze_speckle_2d(data, pad_factor_x, pad_factor_y, dx, dy):
    """Analyze spatial statistics of speckle pattern"""
    
    # 1. Mean and variance
    mean = np.mean(data)
    var = np.var(data)
    print(f"Mean: {mean:.4f}, Variance: {var:.4f}")
    
    # 2. 2D Autocorrelation
    from scipy.signal import correlate2d
    corr = correlate2d(data, data, mode='same')
    corr = corr / np.max(corr)
    
    # 3. Correlation length estimation
    # Find distance where correlation drops to 1/e
    center = np.array(corr.shape) // 2
    # (can estimate from FFT spacing)
    
    # 4. Power spectrum
    fft_2d = np.fft.rfft2(data)
    power = np.abs(fft_2d)**2
    
    # 5. Anisotropy check (if pad_factor_x != pad_factor_y)
    # Compare correlation decay in x vs y directions
    
    return {
        'mean': mean,
        'variance': var,
        'autocorr': corr,
        'power_spectrum': power
    }

# Test with generated pattern
data = load_speckle_from_binary('c_speckle_42.bin')
stats = analyze_speckle_2d(data, 5.4, 5.4, 1.0, 1.0)
```

**Success Criteria**:
- ✅ Mean in reasonable range (0.3-0.6)
- ✅ Variance consistent with uniform distribution
- ✅ Autocorrelation falls off at expected length scale
- ✅ Power spectrum monotonic in k² (Gaussian envelope)

#### Test 3.2: Thermalization Test
**Objective**: Verify system thermalizes correctly with speckle disorder

**Procedure**:
```bash
# Run actual simulation with speckle potential
# Monitor:
# 1. Energy evolution: should equilibrate
# 2. Density profile: should show disorder-induced structure
# 3. Momentum distribution: should approach Maxwell-Boltzmann

# Compare with/without disorder:
# - Without disorder: smooth thermal cloud
# - With disorder: density fluctuations correlating with speckle
```

**Success Criteria**:
- ✅ Energy converges smoothly
- ✅ No NaN or Inf values during simulation
- ✅ Density modulation visible in disorder regions
- ✅ Thermalization time scale reasonable

### 4. Regression Tests

#### Test 4.1: Reference Dataset Comparison
**Objective**: Compare against known-good simulation outputs

**Procedure**:
1. Run simulation with specific seed on reference hardware
2. Save density, energy, momentum distribution
3. Run same simulation on new code
4. Compare outputs

**Success Criteria**:
- ✅ Outputs match within machine epsilon for first few iterations
- ✅ Long-term statistics match within statistical fluctuations

#### Test 4.2: Cross-Platform Consistency
**Objective**: Verify results on different hardware/compilers

**Procedure**:
```bash
# Platform A (CPU)
gcc -O2 -DCODEDIM=2 -DNX=48 -DNY=112 -o sim_cpu
./sim_cpu -seed 42 > output_cpu.txt

# Platform B (Different CPU/compiler)
icc -O2 -DCODEDIM=2 -DNX=48 -DNY=112 -o sim_icc
./sim_icc -seed 42 > output_icc.txt

# Compare results
diff output_cpu.txt output_icc.txt
```

**Success Criteria**:
- ✅ Results identical up to floating-point rounding
- ✅ No platform-dependent behavior

## Automated Test Suite

### Example: CMake/CTest Configuration

```cmake
# CMakeLists.txt for speckle tests

cmake_minimum_required(VERSION 3.10)
project(speckle_tests)

enable_testing()

# Test 1: Backward compatibility
add_executable(test_1d_compat test_1d_compat.c)
target_compile_definitions(test_1d_compat PRIVATE CODEDIM=1 NX=112 NY=1)
target_link_libraries(test_1d_compat m fftw3)
add_test(NAME backward_compat COMMAND test_1d_compat)

# Test 2: 2D generation
add_executable(test_2d_gen test_2d_gen.c)
target_compile_definitions(test_2d_gen PRIVATE CODEDIM=2 NX=48 NY=112)
target_link_libraries(test_2d_gen m fftw3)
add_test(NAME generation_2d COMMAND test_2d_gen)

# Test 3: Reproducibility
add_executable(test_repro test_reproducibility.c)
target_compile_definitions(test_repro PRIVATE CODEDIM=2 NX=48 NY=112)
target_link_libraries(test_repro m fftw3)
add_test(NAME reproducibility COMMAND test_repro)

# Run all tests
add_custom_target(test_all COMMAND ${CMAKE_CTEST_COMMAND})
```

### Running Tests

```bash
mkdir build && cd build
cmake ..
cmake --build .
ctest --output-on-failure
```

## Performance Benchmarking

### Benchmark 1.1: FFT Performance

```c
#include <time.h>

void benchmark_speckle_2d(int nx, int ny, int iterations) {
    double *output = malloc(nx * ny * sizeof(double));
    clock_t start = clock();
    
    for (int i = 0; i < iterations; i++) {
        speckle_profile_2d(i, nx, ny, 5.4, 5.4, "max", output);
    }
    
    clock_t end = clock();
    double elapsed = (double)(end - start) / CLOCKS_PER_SEC;
    
    printf("%dx%d FFT: %.3f ms per call (avg over %d iterations)\n",
           nx, ny, 1000.0 * elapsed / iterations, iterations);
    
    free(output);
}

// Run benchmarks
benchmark_speckle_2d(48, 112, 100);     // Current size
benchmark_speckle_2d(128, 256, 100);    // Medium
benchmark_speckle_2d(512, 512, 10);     // Large
```

**Expected Results**:
- 48×112: < 1 ms
- 128×256: < 5 ms
- 512×512: < 50 ms

## Memory Profiling

### Benchmark 2.1: Memory Leak Detection

```bash
# Using valgrind
valgrind --leak-check=full ./test_2d_gen

# Using sanitizers (gcc/clang)
gcc -fsanitize=address,leak -DCODEDIM=2 -DNX=48 -DNY=112 \
    -o test_sanitized test_2d_gen.c -lm -lfftw3
./test_sanitized
```

**Success Criteria**:
- ✅ No memory leaks reported
- ✅ All allocated memory properly freed

## Documentation of Test Results

### Test Report Template

```
Test Run: 2024-01-15 v1.0
Compiler: gcc 11.2.0
Platform: Linux x86_64
Hardware: Intel i7-9700K

Test Results:
├─ Unit Tests (Speckle)
│  ├─ 1.1 Backward Compatibility ............. ✓ PASS
│  ├─ 1.2 2D Generation Validation ........... ✓ PASS (err < 1e-10)
│  ├─ 1.3 Seed Reproducibility .............. ✓ PASS
│  └─ 1.4 Normalization Modes ............... ✓ PASS
├─ Integration Tests (Problem Definition)
│  ├─ 2.1 Memory Allocation ................. ✓ PASS
│  ├─ 2.2 Index Calculation ................. ✓ PASS
│  └─ 2.3 Parameter Processing .............. ✓ PASS
├─ Physical Tests
│  ├─ 3.1 Spatial Statistics ................ ✓ PASS
│  └─ 3.2 Thermalization .................... ✓ PASS
└─ Performance
   ├─ 48×112 FFT ........................... 0.4 ms
   ├─ 128×256 FFT .......................... 2.1 ms
   └─ 512×512 FFT .......................... 42.8 ms

Overall: ✓ ALL TESTS PASSED
```

## Continuous Integration Setup

### GitHub Actions Example

```yaml
name: Speckle Tests

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v2
      
      - name: Install dependencies
        run: sudo apt-get install -y libfftw3-dev
      
      - name: Build tests
        run: |
          mkdir build
          cd build
          cmake ..
          cmake --build .
      
      - name: Run tests
        run: |
          cd build
          ctest --output-on-failure
```

## Conclusion

Comprehensive testing at multiple levels (unit, integration, physical, regression) ensures correctness and reliability of the 2D speckle implementation. Regular execution of these tests during development and before release guarantees quality maintenance.
