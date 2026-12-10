# FEMM 5 documentation index

Index of every PDF under `femm/femm5/` (extracted by `femm/setup-wine.sh`, not tracked). Descriptions come from the **first 3 pages** of each
file (the first 6 for `bin/manual.pdf`, to include its table of contents), so later sections
may not be reflected here. Authors are D. Meeker unless noted.

**Full Markdown conversions of all these PDFs are in [`femm/docs/`](../femm/docs/README.md).**

## Core manuals & scripting

| File | Pages | What it describes |
|---|---|---|
| `bin/manual.pdf` | 187 | **FEMM 5.0 User's Manual.** PDEs and boundary conditions for magnetostatic, time-harmonic magnetic, electrostatic, heat-flow and current-flow problems. Ch.1 Intro / command line · Ch.2 Interactive shell (DXF import/export, pre- and postprocessors for each problem type) · Ch.3 **Python scripting** (common commands plus `mi_*/mo_*`, `ei_*/eo_*`, `hi_*/ho_*`, `ci_*/co_*`) · Ch.4 matplotlib plotting · Ch.5 Mathematica · Ch.6 TCP/IP interface · Ch.7 Numerical methods · App. A: permanent magnets, bulk laminations, open boundaries (Kelvin transform), nonlinear time-harmonic. |
| `luafemm/femm-lua.pdf` | 6 | **femm-lua launcher** (`femm-lua.sh`/`.bat`). Starts the bundled Lua 4 interpreter, loads `femm.lua` and connects to `femm-qt` over TCP (default port 48015), in GUI or headless (`-h`) mode. Usage: `femm-lua [-h] [-p PORT] [script.lua [args...]]`. `FEMM_DIR` is not needed. |
| `octavefemm.pdf` | 70 | **OctaveFEMM manual.** A Matlab/Octave toolbox that mirrors the Lua/Python API (`mi_*`, `mo_*`, and so on). Covers installation (`mfiles` on the path, needs Java), `openfemm(1)` for headless runs, syntax differences from Lua, and the common command set. |

## File formats

| File | Pages | What it describes |
|---|---|---|
| `docs/formats/magnetics-file-formats.pdf` | 9 | `.fem` input (global params including Frequency/ACSolver/PrevType; point, boundary types 0–7 and block properties: Mu, Hc, J, Sigma, lamination, hysteresis) and `.ans` solution (a copy of the `.fem` plus a `[Solution]` section with mesh and field values). Solver: `fkn`. |
| `docs/formats/electrostatics-file-formats.pdf` | 6 | `.fee` input (point, boundary, block/permittivity and conductor properties) and `.res` solution (mesh and voltages). Solver: `belasolv`. |
| `docs/formats/heatflow-file-formats.pdf` | 7 | `.feh` input (transient dT/PrevSoln, convection/radiation boundaries, conductivity and heat capacity) and `.anh` solution (mesh and temperatures). Solver: `hsolv`. |
| `docs/formats/currentflow-file-formats.pdf` | 7 | `.fec` input (AC complex-phasor voltage problem) and `.anc` solution (mesh and complex voltages). Solver: `csolv`. |

## Soft magnetic materials (B-H curves)

| File | Pages | What it describes |
|---|---|---|
| `docs/materials/bhcurves.pdf` | 25 | **Low-carbon steels.** A model that generates B-H curves from composition and heat treatment, from pure iron to 1040 steel, up to hard saturation. Replaces the older low-carbon library curves, whose source was unknown. |
| `docs/materials/ironcurves.pdf` | 7 | **Commercially pure iron.** ARMCO Pure Iron and Telar 57 (AK Steel curves, anneal-specific), extended to about 2.15 T. |
| `docs/materials/sicurves.pdf` | 14 | **Nonoriented silicon steels.** M-grades (e.g. M-19), plus US Steel Stator B, Q-Core and Type 2-S laminations, regressed from 14 DC curves in a 1978 US Steel catalog. |
| `docs/materials/cofecurves.pdf` | 7 | **Cobalt-iron.** 49Co-49Fe-2V (Hiperco 50 type) in magnetic-anneal, rotor-strength and high-strength conditions, plus a 27% Co alloy. Discusses whether saturation is about 2.3 or 2.4 T. |
| `docs/materials/nifecurves.pdf` | 8 | **Nickel-iron.** 48% Ni (hydrogen-annealed and as-received) and 80% Ni with 4% or 5% Mo (HyMu 80/800, mu-metal type), from Carpenter's DC curves. |
| `docs/materials/sscurves.pdf` | 12 | **Stainless steels.** 17 entries: ferritic and martensitic grades (430F, 430FR, 410, …) and PH grades (17-4, 15-5, 13-8 Mo) by aging condition. |
| `docs/materials/metglascurves.pdf` | 6 | **Amorphous ribbon (Metglas).** 2605SA1 (Bsat 1.56 T) and 2605HB1M (1.63 T), built from loop-tip data at 8 and 80 A/m. |

## Permanent magnets

| File | Pages | What it describes |
|---|---|---|
| `docs/materials/SinteredNdFeBProperties.pdf` | 2 | Sintered NdFeB N30–N55: mu_r 1.05, σ 0.667 MS/m, straight-line demagnetization curve, knees modeled for N48 and up. |
| `docs/materials/BondedNdFeB.pdf` | 2 | Bonded NdFeB BN1–BN10, representative grades: σ about 0.01 MS/m, mu_r = 1.06 + 0.02·BHmax. |
| `docs/materials/SmCoProperties.pdf` | 1 | SmCo 1:5 (SmCo18–24) and 2:17 (SmCo24–32): Br, HcB, σ and mu_r. |
| `docs/materials/AlnicoProperties.pdf` | 3 | Alnico LNG/LNGT cast grades and FLNG sintered grades: demagnetization curves (IMI), conductivity 1.5–2.1 MS/m, and how the grade naming conventions map to each other. |
| `docs/materials/ceramiccurves.pdf` | 8 | Hard ferrite (ceramic): 5 MMPA "Ceramic" grades (digitized) and 15 Chinese "Y" grades (typical values). |

## Non-magnetic material library provenance

| File | Pages | What it describes |
|---|---|---|
| `docs/materials/condlib_provenance.pdf` | 10 | Current-flow library `condlib_catalog.dat` (258 entries): conductivity, permittivity and loss tangent, with a source for each entry. |
| `docs/materials/statlib_provenance.pdf` | 5 | Electrostatic library `statlib_catalog.dat` (94 entries): relative permittivity, cross-checked against the CRC Handbook. Warns that values for polar liquids are high-frequency only. |
| `docs/materials/heatlib_provenance.pdf` | 8 | Heat-flow library `heatlib_fixed.dat` (136 entries): k(T) mostly from F. M. White, heat capacity from the FEMM wiki. |

## Most relevant to this project

- Core and armature iron: `bhcurves.pdf`, `ironcurves.pdf`, `sicurves.pdf` (laminations), `cofecurves.pdf` (high saturation).
- Model setup and parsing results: `magnetics-file-formats.pdf` (`.fem`/`.ans`).
- Scripting: `femm-lua.pdf`, plus the command reference in Ch.3 of `manual.pdf`.
