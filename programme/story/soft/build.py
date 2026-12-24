"""Builds the drawing libraries for all systems with one compiler (Zig: pip install ziglang). Call: python build.py"""
import subprocess
import sys
from pathlib import Path

D = Path(__file__).resolve().parent
# soft_ssse3: for processors without AVX2; since 0.1.23 it needs SSE4.2 (every processor since 2011, NumPy needs it too), the file name has stayed
TARGETS = (("soft_avx2.dll", "x86_64-windows-gnu", "x86_64_v3"), ("soft_ssse3.dll", "x86_64-windows-gnu", "x86_64_v2"), ("soft_arm64.dll", "aarch64-windows-gnu", "generic"),
           ("soft_avx2.so", "x86_64-linux-gnu.2.17", "x86_64_v3"), ("soft_ssse3.so", "x86_64-linux-gnu.2.17", "x86_64_v2"), ("soft_arm64.so", "aarch64-linux-gnu.2.17", "generic"))
for name, target, cpu in TARGETS:
    if len(sys.argv) > 1 and sys.argv[1] not in name: continue
    subprocess.run([sys.executable, "-m", "ziglang", "cc", "-target", target, "-mcpu=" + cpu, "-O3", "-fno-math-errno", "-shared", "-s", "-o", str(D / name), str(D / "soft.c")] + ([] if "windows" in target else ["-lpthread", "-lm"]), check=True)
    print(name, (D / name).stat().st_size)
for p in list(D.glob("*.lib")) + list(D.glob("*.pdb")): p.unlink()
