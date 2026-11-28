# FEMM 5 documentation (Markdown)

Full Markdown conversions of every PDF shipped with FEMM 5 in [`../femm5/`](../femm5/).
Each file marks where each PDF page starts with `<!-- p. N -->` comments, so a passage can be
traced back to its source page. Equations are LaTeX (`$…$` / `$$…$$`). Figures are under
[`img/<doc>/`](img/). Where one document mentions another in this set, the mention links to it.

The PDFs are the authoritative source; if something looks off here, check the cited page.

## Core manuals & scripting

| Doc | Source PDF | What it covers |
|---|---|---|
| [manual.md](manual.md) | `bin/manual.pdf` (187 pp) | **FEMM 5.0 User's Manual.** Ch.1 PDEs and boundary conditions · Ch.2 interactive shell (pre- and postprocessors for magnetics, electrostatics, heat flow and current flow) · Ch.3 **Python scripting** command sets (`mi_*`/`mo_*`, `ei_*`/`eo_*`, `hi_*`/`ho_*`, `ci_*`/`co_*`) · Ch.4 matplotlib · Ch.5 Mathematica · Ch.6 TCP/IP · Ch.7 numerical methods · App. A: magnets, laminations, open boundaries |
| [femm-lua.md](femm-lua.md) | `luafemm/femm-lua.pdf` | `femm-lua` launcher: a Lua 4 client that drives `femm-qt` over TCP (GUI or headless) |
| [octavefemm.md](octavefemm.md) | `octavefemm.pdf` (70 pp) | OctaveFEMM: a Matlab/Octave toolbox that mirrors the scripting API |

## File formats

| Doc | Files | Solver |
|---|---|---|
| [formats/magnetics-file-formats.md](formats/magnetics-file-formats.md) | `.fem` input / `.ans` solution | `fkn` |
| [formats/electrostatics-file-formats.md](formats/electrostatics-file-formats.md) | `.fee` / `.res` | `belasolv` |
| [formats/heatflow-file-formats.md](formats/heatflow-file-formats.md) | `.feh` / `.anh` | `hsolv` |
| [formats/currentflow-file-formats.md](formats/currentflow-file-formats.md) | `.fec` / `.anc` | `csolv` |

## Soft magnetic materials (B-H curves)

| Doc | Material family |
|---|---|
| [materials/bhcurves.md](materials/bhcurves.md) | Low-carbon steels: B-H model driven by composition and heat treatment (pure iron to 1040) |
| [materials/ironcurves.md](materials/ironcurves.md) | Commercially pure iron (ARMCO Pure Iron, Telar 57) |
| [materials/sicurves.md](materials/sicurves.md) | Nonoriented silicon steels (M-grades, US Steel laminations) |
| [materials/cofecurves.md](materials/cofecurves.md) | Cobalt-iron (49Co-49Fe-2V / Hiperco 50 type, 27% Co) |
| [materials/nifecurves.md](materials/nifecurves.md) | Nickel-iron (48% Ni, 80% Ni mu-metal type) |
| [materials/sscurves.md](materials/sscurves.md) | Stainless steels (ferritic, martensitic, PH grades) |
| [materials/metglascurves.md](materials/metglascurves.md) | Amorphous ribbon (Metglas 2605SA1, 2605HB1M) |

## Permanent magnets

| Doc | Material |
|---|---|
| [materials/SinteredNdFeBProperties.md](materials/SinteredNdFeBProperties.md) | Sintered NdFeB N30–N55 |
| [materials/BondedNdFeB.md](materials/BondedNdFeB.md) | Bonded NdFeB BN1–BN10 |
| [materials/SmCoProperties.md](materials/SmCoProperties.md) | SmCo 1:5 and 2:17 |
| [materials/AlnicoProperties.md](materials/AlnicoProperties.md) | Alnico (cast LNG/LNGT, sintered FLNG) |
| [materials/ceramiccurves.md](materials/ceramiccurves.md) | Hard ferrite (MMPA Ceramic grades, Chinese Y grades) |

## Material library provenance (non-magnetic problems)

| Doc | Library |
|---|---|
| [materials/condlib_provenance.md](materials/condlib_provenance.md) | Current flow: `condlib_catalog.dat` (258 entries) |
| [materials/statlib_provenance.md](materials/statlib_provenance.md) | Electrostatics: `statlib_catalog.dat` (94 entries) |
| [materials/heatlib_provenance.md](materials/heatlib_provenance.md) | Heat flow: `heatlib_fixed.dat` (136 entries) |

## Most relevant to this coilgun project

- **Scripting the models:** [manual.md](manual.md) Ch.3 (the command reference, which is the
  same for Python and Lua) plus [femm-lua.md](femm-lua.md) for running Lua scripts.
- **Reading and writing models directly:** [formats/magnetics-file-formats.md](formats/magnetics-file-formats.md).
- **Core and armature iron:** [bhcurves.md](materials/bhcurves.md), [ironcurves.md](materials/ironcurves.md),
  [sicurves.md](materials/sicurves.md) (laminations), [cofecurves.md](materials/cofecurves.md) (high B_sat).
- **Laminations and open boundaries:** [manual.md](manual.md), Appendix A.
