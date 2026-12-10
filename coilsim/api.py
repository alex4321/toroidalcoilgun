"""One call for a whole shot: config in → FEMM tables → simulation → logs and plots out."""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field

from . import config as config_mod
from .femm_tables import DEFAULT_CACHE, get_eddy_table, get_pair_table, get_table
from .logs import format_event, format_record, write_pulses_log, write_records_csv
from .ring import ball_offset, coil_fit, common_pitch
from .simulator import Simulator
from .table import CoilTable
from .winding import wheeler_inductance, winding


@dataclass
class ShotResult:
    summary: dict
    records: list
    events: list
    lines: list = field(default_factory=list)      # the merged, human-readable log
    pulses: list = field(default_factory=list)     # every coil pulse: times, positions, speeds
    files: dict = field(default_factory=dict)      # what was written to out_dir


def simulate(cfg, out_dir: str | None = None, *, visualize: bool = True,
             tables: dict[str, CoilTable] | None = None, pair_tables=None, eddy_tables=None,
             cache_dir: str = DEFAULT_CACHE,
             frames_dir: str | None = None, verbose: bool = True) -> ShotResult:
    """Run one shot.

    cfg        Config, dict, or path to a JSON config (see configs/).
    out_dir    if given: log.txt, records.csv, summary.json, summary.png, shot_constant.gif
               and shot_variable.gif go here.
    tables     coil-type name → CoilTable; built with FEMM (or read from cache) when omitted.
    frames_dir also write every animation frame as a PNG (into constant/ and variable/).
    """
    cfg = config_mod.load(cfg)
    say = print if verbose else (lambda *a: None)
    setup = []
    if tables is None:
        tables = {}
        for name, ct in cfg.coil_types.items():
            if any(c.type == name for c in cfg.coils):
                tables[name] = get_table(cfg, ct, cache_dir, log=say)
    for name, tab in tables.items():
        ct = cfg.coil_types[name]
        w = winding(ct)
        line = (f"coil type {name!r}: N={w.turns}, R={w.resistance:.3f} Ω, "
                f"L(ball far)={tab.inductance(tab.x0, tab.i_top) * 1e3:.3f} mH "
                f"(Wheeler {wheeler_inductance(ct, w) * 1e3:.3f} mH), "
                f"L(ball centred)={tab.inductance(0.0, tab.i_top) * 1e3:.3f} mH, "
                f"peak force at {tab.i_top:.2f} A: "
                f"{max(abs(tab.eval(x, tab.i_top)[0]) for x in tab.x):.3f} N, "
                f"reach ±{tab.x_reach * 1000:.0f} mm")
        oc = ct.outer_core
        L = (max(ct.length_mm, oc.length_mm) if oc and oc.cap_mm > 0 else ct.length_mm) / 1000
        fit = coil_fit(cfg.ring.radius_m, cfg.tube.outer_radius_mm / 1000, L)
        p = cfg.projectile
        line += (f"; fit over the curved tube: bore r_in={ct.r_in_mm} mm ≥ "
                 f"{fit.min_bore_radius * 1000:.3f} mm needed, coil axis "
                 f"{fit.axis_offset * 1000:.2f} mm inside the tube centreline")
        if p.is_sphere:
            off = ball_offset(cfg.ring.radius_m, cfg.tube.inner_radius_mm / 1000,
                              p.radius_mm / 1000, L, fit)
            line += f", ball up to {off * 1000:.2f} mm off the coil axis (FEMM assumes 0)"
        else:
            line += (f"; projectile: rod Ø{2 * p.radius_mm:g} × {p.length_mm:g} mm, corner "
                     f"{p.corner_radius_mm:g} mm, {p.mass_kg * 1000:.2f} g, sliding (μ "
                     f"{cfg.tube.mu_slide:g})")
        setup.append(line)
        say(line)

    if pair_tables is None and cfg.table.coupling == "pair":
        pitch = common_pitch(cfg)
        pair_tables = {}
        if pitch is not None:
            for name in {c.type for c in cfg.coils}:
                pair_tables[name] = get_pair_table(cfg, cfg.coil_types[name], pitch * 1000,
                                                   cache_dir, log=say)
                line = (f"pair table {name!r}: pitch {pitch * 1000:.2f} mm, mutual inductance "
                        f"(chain far) {pair_tables[name].eval(pair_tables[name].x0, 10, 10)[3][0][1] * 1e3:.3f} mH")
                setup.append(line)
                say(line)
    if eddy_tables is None and cfg.projectile.eddy_currents:
        eddy_tables = {name: get_eddy_table(cfg, cfg.coil_types[name], cache_dir, log=say)
                       for name in {c.type for c in cfg.coils}}
    res = Simulator(cfg, tables, pair_tables, eddy_tables).run()
    s = res.summary
    say(f"{cfg.name}: {s['outcome']} after {s['t_end_s']:.3f} s, {s['laps']} laps, "
        f"v_end={s['v_end']:.3f} m/s, efficiency={100 * (s['efficiency'] or 0):.2f} %, "
        f"a coil on {100 * s['coil_on_fraction']:.0f} % of the time, "
        + (f"pair-modelled {100 * s['pair_time_s'] / s['t_end_s']:.0f} %, "
           if s["t_end_s"] and pair_tables else "")
        + f"uncovered coupling {100 * s['flag_time_s'] / s['t_end_s'] if s['t_end_s'] else 0:.0f} %, "
        f"ledger error ≤ {100 * s['ledger_error_max']:.3f} % (pair-model switches booked: "
        f"{s['energy_J']['model_switch']:.3g} J), {s['steps']} steps")
    pk = s["peaks"]
    stress = (f"{cfg.name} peaks: coil {pk['coil_current_a']:.2f} A, "
              f"source {pk['source_current_a']:.2f} A out / {pk['source_sink_a']:.2f} A back, "
              f"bus {pk['bus_voltage_min_v']:.2f}–{pk['bus_voltage_v']:.2f} V, "
              f"switch {pk['switch_voltage_v']:.2f} V, coil {pk['coil_temp_c']:.1f} °C"
              + (f", clamp {pk['clamp_power_w']:.0f} W" if pk["clamp_power_w"] else "")
              + (f", {s['pwm_chops']} PWM chops" if s["pwm_chops"] else "")
              + ("; RATINGS EXCEEDED: " + ", ".join(f"{k} (rating {v})" for k, v in
                                                    s["ratings_exceeded"].items())
                 if s["ratings_exceeded"] else ""))
    setup.append(stress)
    say(stress)
    checks = []
    ct = s["contact"]
    if ct:
        checks.append(f"wall load {ct['load_per_ball_N']:.1f} N per ball at v_max → peak "
                      f"pressure {ct['p_max_mpa']:.0f} MPa (wall strength "
                      f"{ct['wall_strength_mpa']:g} MPa{', EXCEEDED' if ct['over_strength'] else ''}),"
                      f" {ct['ball_passes']} ball passes")
    sk = s["skid"]
    if cfg.projectile.rolling:
        checks.append(f"rolling grip needed up to μ {sk['grip_needed_max']:.3g} (available "
                      f"{sk['mu_grip']:g}; skidding {sk['skid_time_s'] * 1000:.1f} ms), skid loss "
                      f"≤ {sk['impulse_bound_J']:.3g} J")
    if s["table_range"]["exceeded_at_s"] is not None:
        checks.append(f"TABLE RANGE EXCEEDED at {s['table_range']['exceeded_at_s']:.4f} s "
                      f"(table top {s['table_range']['i_top_a']:.2f} A)")
    if s["envelope_warnings"]:
        checks.append("OUTSIDE THE DESIGN ENVELOPE: " + "; ".join(s["envelope_warnings"]))
    if checks:
        line = f"{cfg.name} checks: " + "; ".join(checks)
        setup.append(line)
        say(line)

    # merged log: records and events in time order
    n = cfg.ring.exit_after_laps
    items = [(r["t"], 1, format_record(r, n)) for r in res.records]
    items += [(e.t, 0, format_event(e)) for e in res.events]
    lines = setup + [l for _, _, l in sorted(items, key=lambda x: (x[0], x[1]))]
    result = ShotResult(s, res.records, res.events, lines, pulses=res.pulses)

    if out_dir:
        os.makedirs(out_dir, exist_ok=True)
        f = result.files
        f["log"] = os.path.join(out_dir, "log.txt")
        with open(f["log"], "w") as fh:
            fh.write("\n".join(lines) + "\n")
        f["records"] = os.path.join(out_dir, "records.csv")
        write_records_csv(res.records, f["records"])
        f["pulses"] = os.path.join(out_dir, "pulses.csv")
        write_pulses_log(res.pulses, f["pulses"])
        f["summary"] = os.path.join(out_dir, "summary.json")
        with open(f["summary"], "w") as fh:
            json.dump(s | {"config": cfg.to_dict()}, fh, indent=1, default=str)
        if visualize:
            from .animation import animate
            from .viz import summary_plot
            f["summary_plot"] = os.path.join(out_dir, "summary.png")
            summary_plot(res.records, res.events, cfg, f["summary_plot"])
            counts = []
            for mode in ("constant", "variable"):
                f[f"animation_{mode}"] = os.path.join(out_dir, f"shot_{mode}.gif")
                counts.append(animate(res.records, cfg, f[f"animation_{mode}"], mode,
                                      os.path.join(frames_dir, mode) if frames_dir else None))
            say(f"wrote {out_dir}/ (log, records, summary, animations: {counts[0]} frames "
                f"constant-time, {counts[1]} frames variable-time)")
    return result
