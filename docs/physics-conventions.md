# Physics conventions

[Back to the README](../README.md)

What the numbers in the app mean, and how it reads AZURE2's files.

- **Cross sections and S-factors** are as AZURE2 writes them: c.m. frame, data multiplied by the segment norm.
- **What the columns hold** follows the segment's isDiff, as in AZURE2's `ESegment.cpp`:
  - data segments: 0 and 3 integrated, 1 and 4 differential (/sr), 2 phase shift, 7 analysing power A_y, 8 A_y·dσ/dΩ;
  - test (extrapolation) segments number them differently: 1 and 5 are differential;
  - an "advanced" segment can be a ratio of two cross sections (operation 1 at the end of its line). A ratio has no unit and no S-factor, and
    is left out of the views of a channel. A sum (operation 0) is an ordinary cross section;
  - phase shifts, A_y and ratios are plotted as they are, with no unit factor, also in a panel that shows S-factors, and the automatic y label names them.
- **χ²** is summed as AZURE2 does: ((fit − data)/error)², leaving out only points whose error is exactly 0. An error can carry the sign of
  the value, as in A_y data; bars and pulls use its size.
- **Output files:** a total-capture segment (isDiff 3) is written to `AZUREOut_aa=<entrance>_TOTAL_CAPTURE.out`
  whatever its exit key, as `EData::WriteOutputFiles` does; every other segment goes to `AZUREOut_aa=<entrance>_R=<exit>.out`.
- **Deck paths:** an old-format segment line (no energy-shift fields) takes the whole rest of the line as the
  data path, spaces included; the newer format takes one token, or a double-quoted path.
- **Energy frames:**
  - $E_x$ = $E_\mathrm{cm}$ + $S_\mathrm{entrance}$, where S_entrance is the separation energy plus the excitation energy of the entrance pair;
  - E_lab = E_cm (m1 + m2)/m2, with the light particle as the beam.
- **Angles:** θ_c.m. on an axis is the angle AZURE2 writes for each point, at its energy. An angle is called lab only if the deck gives it as one (isDiff 1).
  The energy in the name of an angular distribution is the mean E_lab of its points.
- **Formal Wigner limit:** γ_W² = 3ħ²c²/(2μc²a²), with μ in atomic mass units (931.494 MeV).
  - $θ^2 = \gamma^2_{int}/\gamma^2_{W}$.
- **Observed limit:**
  - Γ_W,obs = 2P_l γ_W² / (1 + γ_W² dS_l/dE), with P_l and S_l from Coulomb functions (mpmath) at E_x − threshold;
  - θ̃² = Γ/Γ_W,obs;
  - the results are cached in `~/.cache/azure2_plotter/`, keyed by the contents of `parameters.out`.
- **Γ_tot** is the sum of the particle and γ partial widths. Bound channels give an ANC and are not counted.
  The widths table always prints the level's full Γ_tot, even when the γ or zero-width rows are hidden.

## Samples of an MCMC run

- **Log likelihood** in `samples.mcmc` is −χ²/2, so χ² = −2 log L. The log probability adds the log prior.
- **Units of the widths:** with "use reduced widths" off, AZURE2 samples partial widths Γ in eV (an ANC for a bound channel). With it on, it
  samples amplitudes γ in MeV^½. The app sees which one it was by comparing the samples with the amplitudes in `param.mcmc`, not by the deck,
  which can have been edited since.
- **Norms of data sets** in a chain of widths in eV are sampled, but AZURE2 does not use them in the likelihood
  (`CalculateLogLikelihoodPhysical`). Their posteriors are then their priors, and χ² is that of the nominal norms. **Overview** says so.
  With "use reduced widths" on they are used. Energy shifts are used in both cases.
- **Signs:** a sampled width carries the sign of its amplitude. Turning round every width of one level changes no cross section, so the
  data do not fix that common sign. The signs of the channels relative to each other do matter.
  - The exception is a level in which external capture ends. The sign of its ANC is the sign of the direct capture, against that of the
    resonances. The app never turns such a level, but knows it only with the deck.
  - Checked with AZURE2 on a ⁷Li + ³He deck (889 points, 8 exit channels): with all 12 widths of one level turned round, all output
    files are the same byte for byte. With one width turned round, χ² changes.
  - Checked with AZURE2 on a ¹²C(p,γ)¹³N deck with external capture: with the ANC of the ground state turned round, χ² goes from 3.74 to
    2.07. With a resonance turned round, nothing changes.
- **Widths far above the Wigner limit:** AZURE2 divides by 1 − Σ t dS/dE (t = Γ/2P_l) to get the amplitudes. If that is below zero, it warns
  "Denominator less than zero" and goes on with its size. The model that it then calculates does not have the widths that are sampled.
  **Overview** names such a level.
- **Without the deck** nobody knows which channels are closed. The number of a closed channel is an ANC in fm^-½ and not a width, so the app
  then adds up nothing: no Γ_tot, no branching ratios, no θ̃².
- **Derived quantities** (Γ_tot, branching ratios, θ̃² and its sum over a level) are worked out for every sample, and then the median and
  the intervals are taken. The median of a sum is not the sum of the medians.
- **θ̃² of a sample** is |Γ|/Γ_W,obs, with Γ_W,obs as above at the energy of that level. If the energy is sampled too, its median is used.
- **68 % and 95 % intervals** leave equal tails, or are the shortest ones. A width is given as an upper limit (95 %) when the density of
  its size is higher at zero than at that limit.
- **Values of the normal fit** come from the amplitudes in `param.sav`: Γ = 2P_l γ² / (1 + Σ γ² dS/dE), as in AZURE2's
  `CNuc::TransformOut`. The sum runs over all particle channels of the level, closed ones too, and for those the same formula gives the ANC,
  C² = 2μa γ² / (ħ² W² (1 + Σ γ² dS/dE)). `parameters.out` is not used, because the sampler writes over it. The errors are those of `covariance.dat`,
  carried over to Γ to first order. They are shown only if this formula gives the printed widths of that level to 0.1 %.
- **Scores,** with k free parameters (without the norms, if AZURE2 did not use them) and N data points: AIC = χ²_min + 2k, BIC = χ²_min + k ln N, DIC = mean χ² + p_V, where
  p_V is half the variance of χ² over the samples. χ²_min is that of the best sample of the whole chain. All three suppose a posterior close to a Gaussian.
