# SETTING UP CALCULATIONS AND COMPILATION 
(see also: http://git2.if.pw.edu.pl/gabrielw/cold-atoms/wikis/setting-up-calculations-and-compilation)

The steps below assume that you have set system variable `WSLDA`.  
You can check if it is set by executing
```bash
echo $WSLDA
```

## STEP 1: Creating your project folder

```bash
cp -r /home2/archive/wslda/st-project-template/ name-of-your-project
cd name-of-your-project
```

## STEP 2: Set up compilation environment

```bash
source env.sh

make 1d 
# or 
make 2d 
# or 
make 3d
# or
make
# to make all codes
```

## STEP 3: Set up your problem

You need to modify:
```
    predefines.h
    problem-definition.h
    logger.h (optionally)
    input.txt
```        
NOTE: You MUST recompile code after each modification of `*.h` files

## Generating a speckle profile in C

`speckle_profile.h` provides a host-side `speckle_profile` function matching
`../make_speckle.py`, including NumPy's legacy seeded random sequence. For
example:

```c
double profile[NX];
int status = speckle_profile(7, NX, 5.4, "max", profile);
if (status != SPECKLE_OK) {
    fprintf(stderr, "speckle_profile failed (status %d)\n", status);
    /* Handle the error before using profile. */
}
```

The normalization can be `"max"`, `"mean"`, or `"none"`. The caller
supplies space for `NX` doubles; seed values must be in `[0, 2^32-1]`.
Results agree with NumPy to floating-point tolerance, not necessarily
byte-for-byte. The RNG is local and does not change any global random state.
The function uses FFTW, already linked by the Makefile; FFTW plan creation
and destruction must be serialized if it is called concurrently by threads.

The simulation generates a max-normalized profile once in `load_extra_data`.
The framework transfers this profile to the GPU for `v_ext`, which evaluates
`params[0] * smooth_step(...) * profile[ix]` for both spins. Set `params[20]`
to the dimensionless pad factor (default 5.4) and `params[21]` to the integer
seed. `params[20]` is no longer a correlation length in units of `1/kF`.
The input file's `params[0]` and the existing time-ramp parameters remain in
use. Concurrent calls through `load_extra_data` serialize FFTW planning;
other code that creates or destroys FFTW plans concurrently must use the same
serialization.

Run the comparison tests with `python3 test_speckle_profile.py` (requires
NumPy, C/C++ compilers and FFTW development files).
        
## STEP 4: Prepare job submission script & submit

This part strongly depends on the target system. Please, refer to your (super)computer documentation.
