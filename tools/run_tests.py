#!/usr/bin/env python3
"""Minicosm: builds and runs the DSP tests with the SDK's zig (native), from any folder. Exit code 0 = all pass.

    python tools/run_tests.py            every test
    python tools/run_tests.py engine     only tests/engine_test.cpp (fast)

  tests/engine_test.cpp   the engine on its own: every effect x variation, looper, hold, bypass, reset
  tests/bent_test.cpp     BENT: Bend Off bit-identical to the 1.0.0 engine (tests/stock/), bends bounded, every factory
                          program through the real plugin class, CPU on this computer

Both are compiled with the release flags of tools/build_all.py (-O3, -fno-math-errno), so the bit-identity check
holds for the code that ships. tools/build_all.py runs this first.
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
PROJ = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import build_all  # noqa: E402  (find_zig, includes, native_target, run: one place for the compiler setup)

TESTS = [("engine_test", "engine tests"), ("bent_test", "BENT tests")]


def main():
    only = sys.argv[1] if len(sys.argv) > 1 else None
    zig = build_all.find_zig()
    os.makedirs(os.path.join(build_all.BUILD, "tests"), exist_ok=True)
    for name, title in TESTS:
        if only and not name.startswith(only):
            continue
        build_all.log("== %s (tests/%s.cpp)" % (title, name))
        exe = os.path.join(build_all.BUILD, "tests", build_all.exe_name(name))
        build_all.run(zig + ["c++", "-std=c++17", "-O3", "-fno-math-errno", "-Wall", "-Wextra"] + build_all.includes()
                      + build_all.native_target() + ["-o", exe, os.path.join(PROJ, "tests", name + ".cpp")], show=True)
        code = subprocess.call([exe])
        if code != 0:
            sys.exit("FAILED: %s" % title)


if __name__ == "__main__":
    main()
