#ifndef SPECKLE_PROFILE_H
#define SPECKLE_PROFILE_H

#include <fftw3.h>
#include <math.h>
#include <stdint.h>
#include <stdlib.h>
#include <string.h>

enum speckle_status {
    SPECKLE_OK = 0,
    SPECKLE_INVALID_ARGUMENT,
    SPECKLE_ALLOCATION_FAILED,
    SPECKLE_FFT_FAILED,
    SPECKLE_NONFINITE_RESULT
};

struct speckle_mt19937 {
    uint32_t state[624];
    int index;
};

static void speckle_mt_seed(struct speckle_mt19937 *rng, uint32_t seed)
{
    int i;
    rng->state[0] = seed;
    for (i = 1; i < 624; ++i)
        rng->state[i] = 1812433253U * (rng->state[i - 1] ^
                                      (rng->state[i - 1] >> 30)) + (uint32_t)i;
    rng->index = 624;
}

static uint32_t speckle_mt_next(struct speckle_mt19937 *rng)
{
    uint32_t y;
    int i;
    if (rng->index == 624) {
        for (i = 0; i < 624; ++i) {
            y = (rng->state[i] & 0x80000000U) |
                (rng->state[(i + 1) % 624] & 0x7fffffffU);
            rng->state[i] = rng->state[(i + 397) % 624] ^ (y >> 1) ^
                            ((y & 1U) ? 0x9908b0dfU : 0U);
        }
        rng->index = 0;
    }
    y = rng->state[rng->index++];
    y ^= y >> 11;
    y ^= (y << 7) & 0x9d2c5680U;
    y ^= (y << 15) & 0xefc60000U;
    y ^= y >> 18;
    return y;
}

/*
 * Fill output[0..nx-1] with the Python speckle_profile values, up to FFT
 * roundoff. Use pad_factor=5.4 and normalize="max" for Python's defaults.
 * seed must be in [0, 2^32-1], as for NumPy's legacy RandomState.
 * The caller owns output; its contents are unspecified on failure.
 *
 * This uses a local RNG, not NumPy's global RNG. FFTW plan creation and
 * destruction must be serialized if this function is called from threads.
 */
static int speckle_profile(int64_t seed, int nx, double pad_factor,
                           const char *normalize, double *output)
{
    const double two_pi = 6.283185307179586476925286766559;
    struct speckle_mt19937 rng;
    fftw_complex *field;
    fftw_plan plan;
    double count_value, sum, scale, maximum;
    int count, lower, i, status;

    if (seed < 0 || seed > 0xffffffffU || nx < 2 || !(pad_factor > 0.0) ||
        normalize == NULL || output == NULL ||
        (strcmp(normalize, "max") != 0 && strcmp(normalize, "mean") != 0 &&
         strcmp(normalize, "none") != 0))
        return SPECKLE_INVALID_ARGUMENT;

    count_value = (double)nx / pad_factor;
    if (!isfinite(count_value) || count_value >= (double)nx + 1.0 ||
        (size_t)nx > (size_t)-1 / sizeof(fftw_complex))
        return SPECKLE_INVALID_ARGUMENT;
    count = (int)count_value;
    if (count < 1)
        count = 1;
    lower = (nx - count) / 2;

    field = (fftw_complex *)fftw_malloc((size_t)nx * sizeof(*field));
    if (field == NULL)
        return SPECKLE_ALLOCATION_FAILED;
    plan = fftw_plan_dft_1d(nx, field, field, FFTW_FORWARD, FFTW_ESTIMATE);
    if (plan == NULL) {
        fftw_free(field);
        return SPECKLE_FFT_FAILED;
    }
    for (i = 0; i < nx; ++i) {
        field[i][0] = 0.0;
        field[i][1] = 0.0;
    }
    speckle_mt_seed(&rng, (uint32_t)seed);
    for (i = 0; i < count; ++i) {
        uint32_t a = speckle_mt_next(&rng) >> 5;
        uint32_t b = speckle_mt_next(&rng) >> 6;
        double phase = two_pi * ((a * 67108864.0 + b) / 9007199254740992.0);
        field[lower + i][0] = cos(phase);
        field[lower + i][1] = sin(phase);
    }
    fftw_execute(plan);

    sum = 0.0;
    for (i = 0; i < nx; ++i)
        sum += field[i][0] * field[i][0] + field[i][1] * field[i][1];
    scale = sqrt(sum);
    maximum = 0.0;
    sum = 0.0;
    status = SPECKLE_OK;
    for (i = 0; i < nx; ++i) {
        double re = field[i][0] / scale;
        double im = field[i][1] / scale;
        output[i] = re * re + im * im;
        sum += output[i];
        if (output[i] > maximum)
            maximum = output[i];
    }
    if (strcmp(normalize, "max") == 0)
        scale = maximum;
    else if (strcmp(normalize, "mean") == 0)
        scale = sum / nx;
    else
        scale = 1.0;
    for (i = 0; i < nx; ++i) {
        output[i] /= scale;
        if (!isfinite(output[i]))
            status = SPECKLE_NONFINITE_RESULT;
    }
    fftw_destroy_plan(plan);
    fftw_free(field);
    return status;
}

#endif
