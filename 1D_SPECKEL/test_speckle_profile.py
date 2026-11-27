#!/usr/bin/env python3
"""Compare the C implementation with the original NumPy implementation."""

import importlib.util
import pathlib
import subprocess
import sys
import tempfile
import unittest

import numpy as np


HERE = pathlib.Path(__file__).resolve().parent
sys.dont_write_bytecode = True
spec = importlib.util.spec_from_file_location("reference", HERE.parent / "make_speckle.py")
reference = importlib.util.module_from_spec(spec)
spec.loader.exec_module(reference)


class SpeckleProfileTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tempdir = tempfile.TemporaryDirectory()
        directory = pathlib.Path(cls.tempdir.name)
        wrapper = directory / "wrapper.c"
        wrapper.write_text(
            '#include <stdio.h>\n'
            '#include <stdint.h>\n'
            '#undef UINT32_MAX\n#undef SIZE_MAX\n'
            '#include "speckle_profile.h"\n'
            'int main(int argc, char **argv) {\n'
            '    double out[1024];\n'
            '    int status, nx;\n'
            '    const char *mode;\n'
            '    double *ptr;\n'
            '    if (argc != 6) return 2;\n'
            '    nx = atoi(argv[2]);\n'
            '    if (nx > 1024) return 2;\n'
            '    mode = strcmp(argv[4], "NULL") ? argv[4] : NULL;\n'
            '    ptr = strcmp(argv[5], "NULL") ? out : NULL;\n'
            '    status = speckle_profile(strtoll(argv[1], NULL, 10), nx, '
            'strtod(argv[3], NULL), mode, ptr);\n'
            '    printf("%d\\n", status);\n'
            '    if (status == 0 && fwrite(out, sizeof(double), nx, stdout) '
            '!= (size_t)nx) return 2;\n'
            '    return 0;\n'
            '}\n'
        )
        cls.executable = directory / "speckle"
        subprocess.run(
            ["cc", "-std=c99", "-Wall", "-Wextra", "-Werror",
             "-I", str(HERE), str(wrapper), "-o", str(cls.executable),
             "-lfftw3", "-lm"],
            check=True,
        )
        subprocess.run(
            ["c++", "-std=c++03", "-Wall", "-Wextra", "-Werror", "-x", "c++",
             "-I", str(HERE), "-c", str(wrapper), "-o", str(directory / "wrapper.o")],
            check=True,
        )
        source = (HERE / "problem-definition.h").read_text()

        def extract(signature):
            start = source.index(signature)
            brace = source.index("{", start)
            depth = 1
            end = brace + 1
            while depth:
                depth += (source[end] == "{") - (source[end] == "}")
                end += 1
            return source[start:end]

        integration = directory / "integration.cpp"
        integration.write_text(
            '#include <stdio.h>\n#include <stdlib.h>\n#include <pthread.h>\n'
            '#include "speckle_profile.h"\n'
            '#define NX 112\n#define DX 1.0\n#define __device__\n'
            'static pthread_mutex_t speckle_profile_mutex = PTHREAD_MUTEX_INITIALIZER;\n'
            'struct Input { double akF; double sclgth; };\n'
            'static Input input_value = {0, 0};\nstatic Input *input = &input_value;\n'
            'static double dc_t0 = 0, dc_dt = 1;\n'
            'static double smooth_step(double, double, double, double, double, double) '
            '{ return 0.25; }\n'
            + "\n".join(extract(signature) for signature in (
                'extern "C" void process_params(',
                '__device__ double v_ext(',
                'extern "C" size_t get_extra_data_size(',
                'extern "C" int load_extra_data(',
            ))
            + '\nint main(int argc, char **argv) {\n'
            '    if (argc != 3) return 2;\n'
            '    double params[32] = {0}, kf = 2, output[NX], potential[NX];\n'
            '    params[0] = 4; params[20] = strtod(argv[1], NULL); '
            'params[21] = strtod(argv[2], NULL);\n'
            '    size_t size = get_extra_data_size(params);\n'
            '    if (size != sizeof(output)) return 3;\n'
            '    int status = load_extra_data(size, output, params);\n'
            '    printf("%d\\n", status);\n'
            '    if (status != 0) return 0;\n'
            '    process_params(params, &kf, NULL, size, output);\n'
            '    if (params[20] != strtod(argv[1], NULL) * 2.0 * kf / DX || '
            'params[21] != strtod(argv[2], NULL)) return 4;\n'
            '    for (int i = 0; i < NX; ++i) '
            'potential[i] = v_ext(i, 0, 0, 0, 0, params, size, output);\n'
            '    if (fwrite(potential, sizeof(double), NX, stdout) != NX) return 5;\n'
            '    return 0;\n}\n'
        )
        cls.integration = directory / "integration"
        subprocess.run(
            ["c++", "-std=c++03", "-Wall", "-Wextra", "-Wno-unused-parameter",
             "-I", str(HERE), str(integration), "-o", str(cls.integration),
             "-lfftw3", "-lm", "-pthread"],
            check=True,
        )

    @classmethod
    def tearDownClass(cls):
        cls.tempdir.cleanup()

    def profile(self, seed, nx, pad, mode, output=True):
        result = subprocess.run(
            [str(self.executable), str(seed), str(nx), str(pad),
             mode if mode is not None else "NULL", "output" if output else "NULL"],
            check=True, stdout=subprocess.PIPE,
        ).stdout
        status, data = result.split(b"\n", 1)
        return int(status), np.frombuffer(data, dtype=np.float64)

    def test_matches_numpy(self):
        for seed in (0, 7, 4294967295):
            for nx, pad in ((2, 5.4), (8, 5.4), (112, 5.4),
                            (113, 1.0), (641, 1.0), (8, 0.99),
                            (8, float("inf"))):
                for mode in ("max", "mean", "none"):
                    with self.subTest(seed=seed, nx=nx, pad=pad, mode=mode):
                        status, output = self.profile(seed, nx, pad, mode)
                        self.assertEqual(status, 0)
                        expected = reference.speckle_profile(seed, nx, pad, mode)
                        np.testing.assert_allclose(output, expected, rtol=2e-12, atol=2e-14)
                        if mode == "max":
                            self.assertAlmostEqual(output.max(), 1.0)
                        elif mode == "mean":
                            self.assertAlmostEqual(output.mean(), 1.0)
                        else:
                            self.assertAlmostEqual(output.sum(), 1.0)

    def test_invalid_inputs(self):
        for seed, nx, pad, mode, out in (
            (-1, 8, 5.4, "max", True),
            (4294967296, 8, 5.4, "max", True),
            (1, 1, 5.4, "max", True),
            (1, 8, 0, "max", True),
            (1, 8, float("nan"), "max", True),
            (1, 8, 0.5, "max", True),
            (1, 8, 5.4, "other", True),
            (1, 8, 5.4, None, True),
            (1, 8, 5.4, "max", False),
        ):
            with self.subTest(seed=seed, nx=nx, pad=pad, mode=mode, out=out):
                self.assertEqual(self.profile(seed, nx, pad, mode, out)[0], 1)

    def test_simulation_integration(self):
        for seed, pad in ((7, 5.4), (0, 1.0), (4294967295, 2.5)):
            with self.subTest(seed=seed, pad=pad):
                result = subprocess.run(
                    [str(self.integration), str(pad), str(seed)], check=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                status, data = result.stdout.split(b"\n", 1)
                self.assertEqual(int(status), 0)
                potential = np.frombuffer(data, dtype=np.float64)
                expected = 0.5 * reference.speckle_profile(seed, 112, pad)
                np.testing.assert_allclose(potential, expected, rtol=2e-12, atol=2e-14)

    def test_simulation_rejects_invalid_parameters(self):
        for seed, pad in ((-1, 5.4), (1.5, 5.4), (float("nan"), 5.4),
                          (4294967296, 5.4), (7, 0), (7, 0.5)):
            with self.subTest(seed=seed, pad=pad):
                result = subprocess.run(
                    [str(self.integration), str(pad), str(seed)], check=True,
                    stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                )
                self.assertNotEqual(int(result.stdout.split(b"\n", 1)[0]), 0)
                self.assertIn(b"speckle:", result.stderr)


if __name__ == "__main__":
    unittest.main()
