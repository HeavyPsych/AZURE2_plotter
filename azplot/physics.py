"""Kinematics, Wigner limits and Coulomb penetrabilities.

Energy frames (non-relativistic, as AZURE2 itself converts lab -> c.m.):
    E_x   = E_cm + S_pair + e2_pair          (pair threshold in the compound nucleus)
    E_lab = E_cm * (m1 + m2) / m2            (beam = the pair's light particle m1)

Wigner limit (CODATA constants and an explicit mass unit):
    gamma_W^2 = 3 (hbar c)^2 / (2 mu c^2 a^2)
Observed limits:
    gamma_W,obs^2 = gamma_W^2 / (1 + gamma_W^2 dS_l/dE),   Gamma_W,obs = 2 P_l gamma_W,obs^2
"""
from __future__ import annotations

import functools
import math
import threading

import numpy as np

HBARC = 197.3269804          # MeV fm
AMU = 931.49410242           # MeV
ALPHA = 1.0 / 137.035999084

FRAMES = ("Ecm", "Ex", "Elab")
ANGLE = "angle"              # the bottom axis of a panel can also be the c.m. angle: no energy, so not one of FRAMES
FRAME_LABELS = {"Ecm": r"$E_\mathrm{c.m.}$ (MeV)", "Ex": r"$E_\mathrm{x}$ (MeV)",
                "Elab": r"$E_\mathrm{lab}$ (MeV)", ANGLE: r"$\theta_\mathrm{c.m.}$ (deg)"}


class Kinematics:
    """Affine maps between E_cm, E_x and E_lab for one entrance pair."""

    def __init__(self, m1, m2, threshold):
        self.m1, self.m2, self.threshold = float(m1), float(m2), float(threshold)
        self.lab_factor = (self.m1 + self.m2) / self.m2 if self.m2 else 1.0

    def from_ecm(self, frame, ecm):
        if frame == "Ecm":
            return ecm
        if frame == "Ex":
            return ecm + self.threshold
        if frame == "Elab":
            return ecm * self.lab_factor
        raise ValueError(frame)

    def to_ecm(self, frame, x):
        if frame == "Ecm":
            return x
        if frame == "Ex":
            return x - self.threshold
        if frame == "Elab":
            return x / self.lab_factor
        raise ValueError(frame)

    def convert(self, x, src, dst):
        return self.from_ecm(dst, self.to_ecm(src, x))

    def width_scale(self, frame):
        """Factor turning an energy interval in E_x (or E_cm) into the given frame."""
        return self.lab_factor if frame == "Elab" else 1.0


def reduced_mass(m1, m2):
    return m1 * m2 / (m1 + m2)


def wigner_limit(m1, m2, a, mass_unit=AMU):
    """Formal Wigner limit gamma_W^2 in MeV for masses in u and radius a in fm."""
    mu = reduced_mass(m1, m2) * mass_unit
    return 3.0 * HBARC ** 2 / (2.0 * mu * a * a)


_mpmath = threading.Lock()              # mpmath has one working precision for the whole process: one thread at a time


def coulomb_PS(l, E, m1, m2, z1z2, a, mass_unit=AMU):
    """Penetrability P_l and shift S_l at c.m. energy E > 0 (MeV)."""
    with _mpmath:
        return _coulomb_PS(l, E, m1, m2, z1z2, a, mass_unit)


@functools.lru_cache(maxsize=20000)
def _coulomb_PS(l, E, m1, m2, z1z2, a, mass_unit):
    import mpmath as mp
    muc2 = reduced_mass(m1, m2) * mass_unit
    k = mp.sqrt(2 * muc2 * E) / HBARC
    rho = k * a
    eta = z1z2 * ALPHA * mp.sqrt(muc2 / (2 * E))
    # F'_l from the upward recurrence (Abramowitz & Stegun 14.2.1),
    # G'_l from the Wronskian F'G - FG' = 1: one (slow) coulombg call instead of several.
    L1 = l + 1
    F = mp.coulombf(l, eta, rho)
    F1 = mp.coulombf(L1, eta, rho)
    G = mp.coulombg(l, eta, rho)
    Fp = ((L1 * L1 / rho + eta) * F - mp.sqrt(L1 * L1 + eta * eta) * F1) / L1
    Gp = (Fp * G - 1) / F
    d = F * F + G * G
    return float(rho / d), float(rho * (F * Fp + G * Gp) / d)


@functools.lru_cache(maxsize=20000)
def _whittaker(l, E, m1, m2, z1z2, a):
    """(W, S) of a closed channel at the energy E < 0: the Whittaker function at the channel radius, and S = a W'/W."""
    import mpmath as mp
    muc2 = reduced_mass(m1, m2) * AMU
    z = 2 * mp.sqrt(-2 * muc2 * E) / HBARC * a
    eta = z1z2 * ALPHA * mp.sqrt(-muc2 / (2 * E))
    W = mp.whitw(-eta, l + 0.5, z)
    return float(W), float(z / 2 + eta - mp.whitw(1 - eta, l + 0.5, z) / W)          # DLMF 13.15.26


def level_factor(l, E, m1, m2, z1z2, a, h=1e-4):
    """(power, factor, dS/dE) of a particle channel at the energy E above its threshold, for `observed`: the partial width in eV is
    factor * g^2 / N, and for a closed channel (E < 0) the ANC in fm^-1/2 is its square root. None if it cannot be worked out."""
    h = min(h, 0.5 * abs(E))
    if not h:
        return None
    try:
        if E > 0:
            at = lambda e: coulomb_PS(l, e, m1, m2, z1z2, a)
            power, factor = 1.0, 2e6 * at(E)[0]
        else:
            with _mpmath:
                at = {e: _whittaker(l, e, m1, m2, z1z2, a) for e in (E, E + h, E - h)}.get
                power, factor = 0.5, 2 * reduced_mass(m1, m2) * AMU * a / (HBARC * at(E)[0]) ** 2
        slope = (at(E + h)[1] - at(E - h)[1]) / (2 * h)
    except (ArithmeticError, ValueError):               # mpmath did not converge, or W is 0
        return None
    return (power, factor, slope) if math.isfinite(factor) and math.isfinite(slope) else None


def observed(factors, g):
    """(widths and ANCs, their derivatives) of one level as AZURE2 makes them from the reduced-width amplitudes g (MeV^1/2), in
    CNuc::TransformOut with the boundary condition at the energy of the level: g^2 / N with N = 1 + sum of g^2 dS/dE over all its
    particle channels, open or closed. factors: level_factor of each channel, None for one without a value (a gamma channel): nan.
    Each has the sign of its amplitude. derivatives[c, d]: of value c with respect to g[d]."""
    n = len(g)
    out, slope = np.full(n, np.nan), np.zeros((n, n))
    N = 1 + sum(v * v * q[2] for v, q in zip(g, factors) if q)
    if N <= 0:
        return out, slope
    for c, q in enumerate(factors):
        if q:
            out[c] = math.copysign((q[1] * g[c] ** 2 / N) ** q[0], g[c])
            for d, r in enumerate(factors):
                if r and g[c]:
                    slope[c, d] = q[0] * out[c] * ((2 / g[c] if c == d else 0.0) - 2 * g[d] * r[2] / N)
    return out, slope


def observed_wigner(l, E, m1, m2, z1z2, a, mass_unit=AMU, h=1e-4):
    """dict(P, S, dSdE, gW2, gW2_obs, GammaW_obs) for an open channel (E > 0), else None."""
    if E is None or E <= 0:
        return None
    P, S = coulomb_PS(l, E, m1, m2, z1z2, a, mass_unit)
    hh = min(h, 0.5 * E)
    Sp = coulomb_PS(l, E + hh, m1, m2, z1z2, a, mass_unit)[1]
    Sm = coulomb_PS(l, E - hh, m1, m2, z1z2, a, mass_unit)[1]
    dSdE = (Sp - Sm) / (2 * hh)
    gW2 = wigner_limit(m1, m2, a, mass_unit)
    gW2_obs = gW2 / (1.0 + gW2 * dSdE)
    return dict(P=P, S=S, dSdE=dSdE, gW2=gW2, gW2_obs=gW2_obs, GammaW_obs=2.0 * P * gW2_obs)


# ---------------------------------------------------------------- labels
ELEMENTS = ("n H He Li Be B C N O F Ne Na Mg Al Si P S Cl Ar K Ca Sc Ti V Cr Mn Fe Co Ni Cu Zn "
            "Ga Ge As Se Br Kr Rb Sr Y Zr Nb Mo").split()
LIGHT = {(0, 1): ("n", r"\mathrm{n}"), (1, 1): ("p", r"\mathrm{p}"), (1, 2): ("d", r"\mathrm{d}"),
         (1, 3): ("t", r"\mathrm{t}"), (2, 3): ("h", r"{^{3}\mathrm{He}}"), (2, 4): ("a", r"\alpha")}


def nuclide_tex(z, a):
    sym = ELEMENTS[z] if 0 <= z < len(ELEMENTS) else f"Z{z}"
    if (z, a) == (0, 1):
        return r"\mathrm{n}"
    return rf"^{{{a}}}\mathrm{{{sym}}}"


def width_text(mev):
    """0.0395 -> '39.5 keV'"""
    if not mev:
        return "0"
    f, u = (1, "MeV") if mev >= 1 else (1e3, "keV") if mev >= 1e-3 else (1e6, "eV")
    v = mev * f
    return (f"{v:.0f}" if v >= 100 else f"{v:.3g}") + f" {u}"


def jpi_tex(J, pi):
    twoj = int(round(2 * J))
    j = f"{twoj // 2}" if twoj % 2 == 0 else f"{twoj}/2"
    return rf"${j}^{{{'+' if pi > 0 else '-'}}}$"
