# hello_mpy.py — embedded MicroPython version of hello.lua / hello.py.
# Runs INSIDE FEMM: wine femm5/bin/femm_headless.exe -run examples/hello_mpy.py
# The manual Ch.3 commands are global here (no import femm, no femm. prefix).
# Same problem, expect the same numbers.

print("hello from FEMM MicroPython! solving: 4x4 mm square coil, 1 A, in a 40 mm air square")

# 0. Generated files go next to this script (sys.argv[0] is its path).
import sys, os.path
_here = os.path.dirname(sys.argv[0])
if _here:
    setcurrentdirectory(_here)

# 1. Problem: DC (frequency 0), millimeters, planar, tolerance 1e-8, depth 50 mm.
newdocument(0)
mi_probdef(0, "millimeters", "planar", 1e-8, 50)

# 2. Materials: linear air, and a coil region (mu_r = 1, current from the circuit).
mi_addmaterial("Air", 1, 1, 0, 0, 0, 1)
mi_addmaterial("Coil", 1, 1, 0, 0, 0, 1)

# 3. Circuit property: series-connected, 1 ampere.
mi_addcircprop("coil", 1.0, 1)

# 4. Geometry: outer air square (0,0)-(40,40), coil (18,18)-(22,22).
mi_drawrectangle(0, 0, 40, 40)
mi_drawrectangle(18, 18, 22, 22)

# 5. Block labels by coordinate; mi_attachdefault while still selected;
#    mi_clearselected after each block (selections are cumulative).
mi_addblocklabel(20, 20)
mi_selectlabel(20, 20)
mi_setblockprop("Coil", 1, 0, "coil", 0, 0, 1)
mi_clearselected()
mi_addblocklabel(5, 5)
mi_selectlabel(5, 5)
mi_setblockprop("Air", 1, 0, "<None>", 0, 0, 0)
mi_attachdefault()
mi_clearselected()

# 6. Asymptotic-boundary shells; save before analysis; mesh + solve.
mi_makeABC(3, 30, 20, 20, 0)
mi_saveas("hello.fem")
smartmesh(1)
mi_analyze(1)
mi_loadsolution()

# 7. Results.
ptype, freq, depth, unit = mo_getprobleminfo()
print(f"solved: problemtype={ptype} freq={freq}Hz depth={depth}m unit={unit}m")

# mo_getpointvalues returns A, B1, B2, Sig, E, H1, H2, Je, Js, Mu1, Mu2, Pe, Ph, ff.
a, b1, b2 = mo_getpointvalues(20, 20)[:3]
print(f"at coil center: A={a} Wb, Bx={b1} By={b2} T")

cur, volts, flux = mo_getcircuitproperties("coil")
print(f"circuit 'coil': I={cur} A, flux linkage={flux} Wb-turns")
print(f"=> DC self-inductance ~ {flux / cur} H (per model depth)")

mi_close()
mo_close()
