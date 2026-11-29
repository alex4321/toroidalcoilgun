# coil_table.py — single-coil force / flux-linkage table (FEMM 5 embedded MicroPython).
#
#   ./run-py.py coil_table.py job.json
#
# job.json (lengths in mm, currents in A) is written by the native wrapper
# (coilsim/femm_tables.py):
#   coil:  r_in, r_out, length, turns, wire_d          (wire_d = bare copper diameter)
#   core:  null, or {material, r_in, r_out, length, cap}  outer core: shell + optional end caps
#   ball:  radius, length, corner, material             projectile: a rounded rod (sphere when
#                                                       length = 2·radius = 2·corner); material
#                                                       from FEMM's library
#          count, gap, spacer                           optional: a chain of `count` such balls
#                                                       in a row, `gap` mm apart, with a smaller
#                                                       ball of radius `spacer` between each pair
#   x:     projectile positions relative to the coil centre (axial, +x = travel direction)
#   i:     coil currents
#   group: optional {count K, pitch p, currents [[i1 … iK], …]}: K identical coils in a row,
#          coil k centred at x = k·p (each its own circuit), solved for every current vector
#          instead of `i`; x is then relative to coil 1
#   out:   CSV path; rows x_mm, i_A, force_N, flux_Wb (+ f1_N … fn_N per ball of a chain,
#          front ball first); with `group`: x_mm, i1_A … iK_A, force_N, flux1_Wb … fluxK_Wb, …
#
# Axisymmetric: r horizontal, z = tube axis. The ball stays at z = 0 on the axis and the coil
# (with its outer core) is moved instead: the ball's nodes sit on the r = 0 axis, the coil's do
# not, so moving the coil never tears the axis boundary. Ball at local x  <=>  coil centre at
# z = -x.
import sys, json, time

job = json.load(open(sys.argv[-1]))  # argv: [exe?, script, job.json]
coil, core, ball = job["coil"], job.get("core"), job["ball"]
xs = job["x"]
grp = job.get("group")
K = grp["count"] if grp else 1
pitch = grp["pitch"] if grp else 0.0
circuits = ["c%d" % (k + 1) for k in range(K)] if grp else ["coil"]
cur = grp["currents"] if grp else [[i] for i in job["i"]]

COIL_GROUP, BALL_GROUP = 1, 2          # balls of a chain: groups 2, 3, … (front first)
travel = max(max(abs(-x + k * pitch) for k in range(K)) for x in xs)
half = max(coil["length"], core["length"] if core else 0) / 2
r_max = core["r_out"] if core else coil["r_out"]
R_dom = travel + half + 4 * r_max            # ABC radius: everything stays well inside

newdocument(0)
mi_probdef(0, "millimeters", "axi", 1e-8, 0, 30)
mi_addmaterial("Air", 1, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0)
mi_addmaterial("Winding", 1, 1, 0, 0, 58, 0, 0, 1, 3, 0, 0, 1, coil["wire_d"])
mi_getmaterial(ball["material"])
if core:
    mi_getmaterial(core["material"])
for name in circuits:
    mi_addcircprop(name, 0, 1)


def block(r, z, material, mesh, circuit="<None>", group=0, turns=0):
    mi_addblocklabel(r, z)
    mi_selectlabel(r, z)
    mi_setblockprop(material, 0 if mesh else 1, mesh, circuit, 0, group, turns)
    mi_clearselected()


def draw_coil(z0, circuit):
    """Winding (and outer core) centred at z0, in the coil group (they all move together)."""
    L2 = coil["length"] / 2
    mi_drawrectangle(coil["r_in"], z0 - L2, coil["r_out"], z0 + L2)
    mi_selectrectangle(coil["r_in"] - 1e-3, z0 - L2 - 1e-3, coil["r_out"] + 1e-3, z0 + L2 + 1e-3, 4)
    mi_setgroup(COIL_GROUP)
    mi_clearselected()
    block((coil["r_in"] + coil["r_out"]) / 2, z0, "Winding", 0, circuit, COIL_GROUP, coil["turns"])
    if not core:
        return
    # outer core: shell around the winding, optional end caps reaching down to the coil bore
    c2 = core["length"] / 2
    if core.get("cap"):
        r_bore = coil["r_in"]
        pts = [(core["r_out"], -c2), (core["r_out"], c2), (r_bore, c2), (r_bore, c2 - core["cap"]),
               (core["r_in"], c2 - core["cap"]), (core["r_in"], -c2 + core["cap"]),
               (r_bore, -c2 + core["cap"]), (r_bore, -c2)]
    else:
        pts = [(core["r_out"], -c2), (core["r_out"], c2), (core["r_in"], c2), (core["r_in"], -c2)]
    pts = [(r, z0 + z) for r, z in pts]
    for k in range(len(pts)):
        mi_addnode(*pts[k])
    for k in range(len(pts)):
        mi_addsegment(*pts[k], *pts[(k + 1) % len(pts)])
    mi_selectrectangle(min(p[0] for p in pts) - 1e-3, z0 - c2 - 1e-3, core["r_out"] + 1e-3,
                       z0 + c2 + 1e-3, 4)
    mi_setgroup(COIL_GROUP)
    mi_clearselected()
    block((core["r_in"] + core["r_out"]) / 2, z0, core["material"], 0, group=COIL_GROUP)


# coils centred at z = k·pitch for now (coil 1 at 0); the whole group moves with x below
for k, name in enumerate(circuits):
    draw_coil(k * pitch, name)

# projectile: half of a rounded rod on the axis (radius rb, half-length hl, corner radius c;
# a sphere when hl = c = rb). A chain is n of them, centred as a whole at z = 0, the front one
# (towards +z, the direction of travel) first.
rb = ball["radius"]
hl = ball.get("length", 2 * rb) / 2
c = ball.get("corner", rb)
n_main = ball.get("count", 1)
gap = ball.get("gap", 0.0)
r_sp = ball.get("spacer")
EPS = 1e-9
# chain elements front to back: (radius, half-length, corner); spacers are spheres
elements = []
for k in range(n_main):
    if k and r_sp:
        elements.append((r_sp, r_sp, r_sp))
    elements.append((rb, hl, c))
n_balls = len(elements)


def edge(p, q, arc):
    if abs(p[0] - q[0]) + abs(p[1] - q[1]) < EPS:
        return                                   # zero-length piece (sphere / sharp corner)
    if arc:
        mi_addarc(p[0], p[1], q[0], q[1], 90, 2)  # counter-clockwise quarter circle
    else:
        mi_addsegment(p[0], p[1], q[0], q[1])


def rod(zc, group, rb, hl, c):
    pts = [(0, zc - hl), (rb - c, zc - hl), (rb, zc - hl + c), (rb, zc + hl - c),
           (rb - c, zc + hl), (0, zc + hl)]
    for p in pts:
        mi_addnode(*p)
    edge(pts[0], pts[1], False)
    edge(pts[1], pts[2], c > EPS)
    edge(pts[2], pts[3], False)
    edge(pts[3], pts[4], c > EPS)
    edge(pts[4], pts[5], False)
    mi_addsegment(0, zc - hl, 0, zc + hl)        # along the axis
    block(rb / 2, zc, ball["material"], min(rb, hl) / 10, group=group)


total = sum(2 * e[1] for e in elements) + (n_balls - 1) * gap
z = total / 2                                    # front end of the chain
for k, (r_e, h_e, c_e) in enumerate(elements):
    rod(z - h_e, BALL_GROUP + k, r_e, h_e, c_e)
    z -= 2 * h_e + gap

mi_makeABC(7, R_dom, 0, 0, 0)
block(r_max + 2, R_dom / 2, "Air", 0)
mi_saveas(job["out"][:-4] + ".fem")

t0 = time.time()
z_coil = 0.0
rows = []
for x in xs:
    mi_selectgroup(COIL_GROUP)
    mi_movetranslate(0, -x - z_coil)
    mi_clearselected()
    z_coil = -x
    for iv in cur:
        nb = n_balls if n_balls > 1 else 0
        if not any(iv):
            rows.append((x,) + tuple(float(v) for v in iv) + (0.0,) * (1 + K + nb))
            continue
        for name, i in zip(circuits, iv):
            mi_modifycircprop(name, 1, i)
        mi_analyze(1)
        mi_loadsolution()
        per_ball = []
        for k in range(n_balls):
            mo_groupselectblock(BALL_GROUP + k)
            per_ball.append(mo_blockintegral(19))
            mo_clearblock()
        fluxes = tuple(mo_getcircuitproperties(name)[2] for name in circuits)
        rows.append((x,) + tuple(iv) + (sum(per_ball),) + fluxes
                    + (tuple(per_ball) if n_balls > 1 else ()))
    print("x = %.2f mm done (%.1f s)" % (x, time.time() - t0))

f = open(job["out"], "w")
if grp:
    head = ("x_mm," + ",".join("i%d_A" % (k + 1) for k in range(K)) + ",force_N," +
            ",".join("flux%d_Wb" % (k + 1) for k in range(K)))
else:
    head = "x_mm,i_A,force_N,flux_Wb"
f.write(head + "".join(",f%d_N" % (k + 1) for k in range(n_balls if n_balls > 1 else 0)) + "\n")
for r in rows:
    f.write(",".join("%.9g" % v for v in r) + "\n")
f.close()
print("wrote %d rows to %s in %.1f s" % (len(rows), job["out"], time.time() - t0))
