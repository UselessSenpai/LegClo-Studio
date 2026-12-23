"""The reverb of the game's mixer ("CRIWARE/Reverb" on BUS2, settings in sound/native/alter.acf): the same network as in libcri_ware_unity.so, computed in the frequency range (it is linear, so the result is the same).

Evidence (vtable 0x21e330): Create 0x12e544, SetParameters 0x12e8b8, Process 0x12eff8. (left + right) x 0.078889 -> delay (at least 10 ms) -> 5 all-passes in a row (0x133750, gain 0.618) -> 9 combs side by side (0x133c20) with a band-pass
(edges by bilinear transform, 0x104854) in the feedback -> left/right with fixed gains. Only the reverb comes out, the direct sound goes over MasterOut. Delays of the combs are prime numbers (0x100320), feedback = 0.001^(delay / reverb time).
Checked against the original code (emulated): largest difference 2e-6 of the peak.
"""
import math

_COMB = (1.024107, 0.644142, 0.70035, 0.783537, 0.91394, 1.165751, 1.397327, 1.278166, 1.09268)
_BAND = (0.752852, 1.026616, 0.855513, 1.368821, 0.992395, 1.129278, 0.923954, 0.787072, 1.163498)
_LEFT = (1.6, -1.3, 1.0, -1 / 1.3, 0.625, 1.4, 1 / 1.4, 1.8, 1 / 1.8)
_RIGHT = (0.625, 1 / 1.3, 1.0, 1.3, 1.6, 1 / 1.4, 1.4, 1 / 1.8, 1.8)
_ALLPASS_MS = (7.8, 1.31, 6.53, 9.52, 3.75)


def _prime(n):
    if n < 3: return 2
    n |= 1
    while any(n % k == 0 for k in range(3, int(n ** 0.5) + 1, 2)): n += 2
    return n


def reverb(x, params, rate):
    """x: (samples, 2) float32; params: (reverb time ms, room m, delay ms, low edge Hz, high edge Hz) -> reverb of the same length."""
    import numpy as np
    rt, room, pre, lo, hi = params; rt = min(max(rt, 0.0), 20000.0); n = len(x); N = 1
    if rt <= 0 or room >= 100 or not 0 < lo < hi < rate / 2 / max(_BAND): raise ValueError("reverb settings outside the range that is known")
    while N < n + int(rate * (rt / 1000.0 * 2.5 + 1)): N *= 2      # behind the sound 2.5 reverb times (150 dB) so that nothing wraps around
    w = np.arange(N // 2 + 1) * (2 * math.pi / N); z = lambda d: np.exp(-1j * ((w * d) % (2 * math.pi)))
    H = 0.078889 * z(max(int(rate * min(max(pre, 10.0), 1000.0) / 1000.0), 16)); g = 0.618
    for ms in _ALLPASS_MS:
        d = z(int(rate * ms / 1000.0)); H = H * (d * (1 - g * g) / (1 - g * d) - g)
    L = 0; R = 0; z1 = z(1); z2 = z(2)
    for k in range(9):
        D = _prime(int(max(room, 1.0) / 334.0 * 1000.0 * _COMB[k] * rate / 1000.0)); fb = 0.001 ** (D / rate * 1000.0 / rt)
        a, b = math.tan(math.pi * lo * _BAND[k] / rate), math.tan(math.pi * hi * _BAND[k] / rate); d_, p = b - a, a * b; q = 1 + d_ + p
        B = d_ / q * (1 - z2) / (1 + 2 * (p - 1) / q * z1 + (1 - d_ + p) / q * z2); d = z(D); o = d / (1 - fb * B * d)
        L = L + o * _LEFT[k]; R = R + o * _RIGHT[k]
    X = np.fft.rfft(np.asarray(x, np.float64).sum(1), N) * H
    return np.stack([np.fft.irfft(X * L, N)[:n], np.fft.irfft(X * R, N)[:n]], 1).astype(np.float32)
