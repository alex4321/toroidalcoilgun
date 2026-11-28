# B-H Curves for Amorphous Ribbon (Metglas)

David Meeker, 4 Oct 2026

<!-- p. 1 -->

## 1 Introduction

Amorphous iron-boron-silicon ribbon is the core material of the low-loss distribution transformer. It is cast directly from the melt as a strip about 25 µm thick, has no crystal anisotropy, and after a field anneal reaches permeabilities of several hundred thousand; Metglas puts its core loss at 35% of an M3-grade grain-oriented steel core [5]. Its saturation is lower than silicon steel's, 1.56 T for Metglas 2605SA1 and 1.63 T for 2605HB1M, and its resistivity, 1.2-1.3 µΩ·m, is two and a half times that of the library's M-19.

The data that exist do not look like the data behind the other pages [1, 2] (see [bhcurves.md](bhcurves.md), [nifecurves.md](nifecurves.md)). The steel and nickel-iron entries are built from normal magnetization curves that run to $10^3$-$10^5$ A/m. Metglas publishes, for these two alloys, hysteresis loops at peak fields of 8 and 80 A/m and nothing above [3]. There is no normal curve, and the highest field measured is two to four orders of magnitude below where the other entries end.

This page builds entries for 2605SA1 and 2605HB1M from those loops. The normal curve is taken from the two loop tips, which lie on it by definition, and from the shape of the 80 A/m loop between them. Above 80 A/m the curve is not measured. It is an assumed tail to the given saturation, and the page bounds how wrong it can be. The bound is narrow because these alloys are already 92-96% saturated at 80 A/m.

## 2 What Metglas Publishes

Metglas's document *Amorphous Alloys for Transformer Cores* [3] covers both alloys. Its first page gives the properties used here:

| | 2605SA1 | 2605HB1M |
|---|---|---|
| Saturation induction (T) | 1.56 | 1.63 |
| Electrical resistivity (µΩ·m) | 1.3 | 1.2 |
| Density (g/cm³) | 7.18 | 7.33 |
| Thickness (µm) | 25 ± 4 | 25 ± 4 |
| Lamination factor (%) | ≥ 84 | ≥ 84 |
| Anneal | 370 °C, 2 h | 340 °C, 2 h |

Both anneals are made with 2400 A/m applied along the ribbon, to relieve casting stress and induce an anisotropy along its length. The DC curves are measured on single straight strips, 25.4 mm wide and 200 mm long. Pages 5 (2605SA1) and 10 (2605HB1M) chart the upper half of two loops each,

<!-- p. 2 -->

$H_m = 8$ and 80 A/m, on a linear field axis from −10 to 80 A/m. The other charts are 60 Hz core loss, exciting power and exciting current against induction, saturation against temperature, and DC loops of finished transformer cores. The core loops include the lap joints, which add an air gap, so they describe a core, not the ribbon, and are not used.

The charts are vector graphics. Each loop is read from the path in the PDF, and the axes are placed by the chart's own gridlines, each matched to its tick label and fitted by least squares. The fit leaves residuals below 0.0012 T on the induction axis and 0.05 A/m on the field axis.

Metglas's bulletins for its other magnetic alloys, 2605S3A, 2714A and 2826MB, and the 2705M bulletin, chart their loops as raster images of about 300 by 230 pixels [4]. No entries are built from them.

## 3 The Normal Curve from Two Loops

The normal magnetization curve is the locus of the tips of symmetric hysteresis loops. Each chart therefore gives two points on it, the tips of the 8 and 80 A/m loops:

| | 8 A/m loop tip | 80 A/m loop tip |
|---|---|---|
| 2605SA1 | 7.97 A/m, 1.297 T | 79.6 A/m, 1.436 T |
| 2605HB1M | 7.94 A/m, 1.428 T | 80.0 A/m, 1.567 T |

Between and below the tips the usual stand-in for a normal curve is the centre line of the loop, the average of its two branches at each induction. For these alloys it is the wrong choice. The 8 A/m tips lie at the ascending branch of the 80 A/m loop, not on its centre line: for 2605HB1M within 0.02 A/m of it, and for 2605SA1 0.16 A/m beyond it, about three times the chart's calibration in field. Symmetric loops of one specimen in one run should nest, so the 2605SA1 offset most likely means the two loops are separate measurement runs. At 1.3 T the centre line needs 5.66 A/m for 2605SA1 and 2.83 A/m for 2605HB1M, while a curve through the tips needs 8.33 and 4.03 A/m. A centre-line entry would understate the field at the inductions these cores are designed for by about 30%.

So the entry is placed between the centre line $H_c(B)$ and the ascending branch $H_a(B)$ of the 80 A/m loop,

$$H(B) = H_c(B) + f(B)\,\bigl(H_a(B) - H_c(B)\bigr), \qquad f(B) = f_8 \min\!\left(1, \frac{B}{B_8}\right), \tag{1}$$

where $B_8$ is the induction at the 8 A/m tip and $f_8$ is the weight that puts the curve through that tip: 1.07 for 2605SA1 and 1.01 for 2605HB1M; a weight above 1 places the curve just outside the 80 A/m loop near the 8 A/m tip, by the offset above. The two branches meet at the 80 A/m tip, so the curve passes through that tip for any $f$. The weight falls to zero at zero induction because the ascending branch there sits at the coercive field, 1-2 A/m, and a normal curve starts at the origin.

Below 0.2 T the centre line lies at 0.05-0.3 A/m. That is no larger than the field-axis calibration error, so the entry starts at 0.2 T and runs below it as a straight line from the origin. There the relative permeability is about $2\times10^5$ (2605SA1) and $4\times10^5$ (2605HB1M), and a FEMM model is insensitive to its exact value.

<!-- p. 3 -->

## 4 Above 80 A/m

Nothing is measured above 80 A/m, so the curve from there to saturation has to be assumed. What makes the assumption tolerable is how little is left. At its 80 A/m tip 2605SA1 is at $J = 1.436$ T against $J_s = 1.56$ T, and 2605HB1M at 1.567 T against 1.63 T, short by 0.125 T and 0.063 T. Above the tip $J$ cannot fall, and it cannot pass $J_s$. So the entry is bounded below by $J$ held at its 80 A/m value and above by $J_s$, and $B$ by those plus $\mu_0 H$. The bounds are 0.125 and 0.063 T apart, at every field above the tip. An M-19 curve that stopped at 80 A/m would leave its whole knee unknown.

The tail chosen within the bounds follows the law of approach for amorphous alloys as Pietrusiewicz et al. give it after Kronmüller [6],

$$M(H) = M_s\left[1 - \frac{a_{1/2}}{(\mu_0 H)^{1/2}} - \frac{a_1}{\mu_0 H} - \frac{a_2}{(\mu_0 H)^2}\right] + b\,(\mu_0 H)^{1/2}. \tag{2}$$

There the $H^{-1/2}$ term arises from rotation of the magnetization near point defects (free volume), the $1/H$ and $1/H^2$ terms from quasi-dislocation dipoles, and the last from the Holstein-Primakoff paraprocess. In their annealed Fe₆₁Co₁₀Y₈Ni₁B₂₀ ribbon the $H^{-1/2}$ term alone describes the approach from 0.005 to 0.39 T, 4 to 310 kA/m. The entry keeps the first two terms,

$$J(H) = J_s - a\left(\frac{H_e}{H}\right)^{1/2} - c\,\frac{H_e}{H}, \qquad H > H_e, \tag{3}$$

from the 80 A/m tip ($H_e$, $J_e$), with $a + c = J_s - J_e$ and $a/2 + c$ equal to the curve's own slope $dJ/d\ln H$ over its last 0.3 decade, so $J$ and $dJ/dH$ are continuous at the join. For 2605SA1, $a = 0.172$ T and $c = -0.047$ T; for 2605HB1M, 0.061 and 0.003 T. These coefficients are set by the join, not fitted to high-field data, and a negative $c$ has no meaning as a defect density. The tail borrows the law's form, not its physics. The paraprocess term, which carries $M$ above $M_s$ at high field, is left out, so the entry tends to $J_s$ and no higher.

The steeper laws of the other pages would reach saturation sooner. A tail falling as $1/H$ from the same point, joined in value only, puts 2605SA1 at 1.551 T at 1 kA/m and a $1/H^2$ tail at 1.560 T, against the entry's 1.516 T; for 2605HB1M, 1.626 and 1.631 T against 1.614 T. By 10 kA/m all three are within 0.015 T of one another. The entry's slower approach is what the charts end on. Both curves are still climbing at 80 A/m at 0.03-0.04 T per unit of $\ln H$, and the steeper laws joined there directly would put a second hump in the differential permeability. The nickel-iron and stainless pages meet the same situation with a shared rule [2]: a curve ending at an exponent below 1 has it raised smoothly to 1 and then approaches as $1/H$. These curves end at 0.31 (2605SA1) and 0.52 (2605HB1M), so that rule would give both a $1/H$ tail. This page uses the $H^{-1/2}$ form instead, deliberately: those pages describe crystalline material, for which Bozorth's two-term law has no term slower than $1/H$, and amorphous ribbon is the case where the law of approach has one.

## 5 Construction

The curve of Eq. (1), carried by Eq. (3) to 400 kA/m, is smoothed in $\ln J$ against $\log H$ with the narrowest Gaussian that lets it pass the gates of the other pages: 0.05 decade for 2605SA1 and 0.10

<!-- p. 4 -->

decade for 2605HB1M. It is then sampled on their grid, 91 points from 0.05 A/m to 400 kA/m. After smoothing, the entries pass within 0.004 T of all four tips.

Conductivity is the inverse of Metglas's resistivity: 0.769 MS/m for 2605SA1 and 0.833 MS/m for 2605HB1M. The lamination thickness is the ribbon's, 0.025 mm. The curve itself is solid metal: the single-strip measurement identifies the alloy at 100% fill. The fill factor rides on top of it, the library's convention for laminated material, as in the silicon-steel entries: Metglas's lamination factor for these two alloys, at least 84% [3], entered at the bound, 0.84, as a suggested starting value, so that a model of a stacked or wound core cannot reach inductions the core cannot. Generic stacking-factor tables give less for laminations 0.001 in thick, 0.75-0.80 on the FEMM wiki's stacking-factor page [7], and Metglas's other bulletins say more than 75%. A designer who knows the core's own factor should enter it, and one who accounts for stacking elsewhere in the model should set it to 1.

## 6 Results

| B (T) at H (A/m) | 1 | 4 | 10 | 40 | 80 | 800 | 8000 |
|---|---|---|---|---|---|---|---|
| Metglas 2605SA1, field annealed | 0.346 | 1.161 | 1.319 | 1.408 | 1.435 | 1.511 | 1.553 |
| Metglas 2605HB1M, field annealed | 0.616 | 1.298 | 1.450 | 1.541 | 1.566 | 1.611 | 1.634 |

Values up to 80 A/m are measurement; values above are the tail. The maximum relative permeabilities are 298,000 at 2.1 A/m (0.80 T) for 2605SA1 and 490,000 at 1.0 A/m (0.64 T) for 2605HB1M. Both tables pass the gates: $B$ strictly increasing, $dB/dH$ not less than $\mu_0$, and a single maximum of the differential permeability, counted from the origin.

![Figure 1: Loops, loop tips and entries for 2605SA1 and 2605HB1M](../img/metglascurves/p4-1.png)

*Figure 1: Left and centre: the 8 and 80 A/m loops (gray), the centre line of the 80 A/m loop (dashed), the measured loop tips (circles) and the entry (black). Right: above 80 A/m, the entries, their bounds (shaded), and tails falling as 1/H (dotted) and 1/H² (dash-dot) from the same point.*

## 7 Limitations

Above 80 A/m both entries are an assumption, not measurement: $J$ between its 80 A/m value and $J_s$, placed in that band by Eq. (3). Given Metglas's saturations, the most it can be wrong by is 0.125 T for 2605SA1 and 0.063 T for 2605HB1M. Those saturations are Metglas's stated values,

<!-- p. 5 -->

not computed from composition, and an error in them moves the upper bound by as much. Tails following the other laws of approach differ from it by up to 0.044 and 0.017 T at 1 kA/m and by 0.015 T or less at 10 kA/m, but that spread measures the choice of law, not the error. A single magnetization measurement of either alloy to a few kA/m would replace the assumption with data.

Between the tips the entry depends on a construction. Equation (1) is pinned at two measured points and follows the 80 A/m loop's shape, but the normal curve between 8 and 80 A/m, and below 8 A/m, is inferred from one loop, not measured. Below 0.2 T it is a straight line.

The curves are for single strips after Metglas's field anneal. A wound or stacked core adds joints, stress and its own stacking factor, as Metglas's transformer-core loops show, and an unannealed or differently annealed ribbon has a different loop.

As for the other entries, FEMM's harmonic solver gives no core loss beyond a hysteresis lag angle and the lamination's eddy currents, and neither is fitted to Metglas's 60 Hz loss curves.

## 8 Implementation

`dig_metglas.py` reads the four loops from the PDF paths into `out/metglas_loops.csv`. `metglas_build.py` builds the two entries and writes their tables (`femm_metglas_*.csv`) and the staging library `metglas_fit.dat`, in the folder "Amorphous Ribbon (Metglas data)". `emit_metglas_fem.py` writes the geometry-free problem file `metglas_fit_materials.fem`, which round-trips through FEMM unchanged. `make_metglasfig.py` draws the figure.

## 9 Conclusions

Metglas's two loops are enough for an entry, but not by the route the other pages take. Their tips fix two points of the normal curve, and those points rule out the usual centre-line shortcut, which would be 30% low in field at 1.3 T. The 80 A/m loop supplies the shape between them.

What the data cannot supply is anything above 80 A/m, and the page does not pretend otherwise. The tail is an assumption with a stated form and stated bounds. The bounds are narrow because the alloys are within 4-8% of Metglas's stated saturation where the measurement stops: 0.125 T for 2605SA1 and 0.063 T for 2605HB1M, against a whole knee for a steel curve cut off at the same field. A model that runs these cores at their design inductions of 1.3-1.4 T stays within the measured range. A model that drives corners and gap edges far into saturation inherits the bound, and now knows its size.

## 10 References

1. "Generating B-H Curves for Low-Carbon Steels," companion page ([bhcurves.md](bhcurves.md)). The law of approach and the gates.
2. "B-H Curves for Nickel-Iron Alloys," companion page ([nifecurves.md](nifecurves.md)). Entries built from a maker's dense curves, carried past the chart to a given saturation.
3. Metglas, Inc., *Amorphous Alloys for Transformer Cores*, 29 April 2011, 25 pp., <https://metglas.com/wp-content/uploads/2021/06/2605SA1-Magnetic-Alloy-Updated.pdf>. Specification and properties of 2605SA1 and 2605HB1M (p. 1); DC hysteresis curves, single strip (pp. 5, 10); saturation against temperature (pp. 6, 11); transformer-core DC loops (pp. 18, 25).

<!-- p. 6 -->

4. Metglas, Inc., technical bulletins for Magnetic Alloys 2605S3A, 2714A and 2826MB (2016 and 2021 versions) and 2705M (2014), <https://metglas.com/brochures/>.
5. Metglas, Inc., *Metglas Power* brochure, 12 pp., <https://metglas.com/wp-content/uploads/2021/06/Metglas-Power-Brochure-Updated.pdf>. Core loss "35% of M3-Grade GOES core" (p. 8).
6. P. Pietrusiewicz, M. Nabiałek, M. Szota, M. Dośpiał, K. Błoch, J. Gondro and K. Gruszka, "Influence of Annealing on the Microstructure and Magnetic Properties in Amorphous Alloys," *Archives of Metallurgy and Materials*, 59(2):663-666, 2014. Eq. (1), the law of approach after Kronmüller, and Fig. 3.
7. FEMM wiki, "Stacking Factor," saved 2 October 2026. Stacking factors against lamination thickness after Tarter, Constantinides, Nasar and Magnetics Inc.

Copyright 2026 David Meeker. This document is licensed under the Creative Commons Attribution 4.0 International License (CC BY 4.0).
