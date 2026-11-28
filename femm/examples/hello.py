# hello.py — the same real smoke test as hello.lua, on pyfemm.
# A square "coil" carrying 1 A inside an air domain, 2-D planar; solve and
# report flux linkage -> DC self-inductance. Commands per manual Ch.3.
#
# Run with ./run-py.py (it starts the Wine FEMM server and connects the
# session; do NOT call femm.openfemm() here). Same numbers as hello.lua.
import os
import femm

print("hello from FEMM Python! solving: 4x4 mm square coil, 1 A, in a 40 mm air square")

# 0. Put generated files (hello.fem, hello.ans) next to this script.
here = os.path.dirname(os.path.abspath(__file__))
femm.callfemm("setcurrentdirectory(" + femm.quote(here) + ")")

# 1. Problem: DC (frequency 0), millimeters, planar, tolerance 1e-8, depth 50 mm.
femm.newdocument(0)
femm.mi_probdef(0, "millimeters", "planar", 1e-8, 50)

# 2. Materials: linear air, and a coil region (mu_r = 1, current from the circuit).
femm.mi_addmaterial("Air", 1, 1, 0, 0, 0, 1)
femm.mi_addmaterial("Coil", 1, 1, 0, 0, 0, 1)

# 3. Circuit property: series-connected, 1 ampere.
femm.mi_addcircprop("coil", 1.0, 1)

# 4. Geometry: outer air square (0,0)-(40,40), coil (18,18)-(22,22).
femm.mi_drawrectangle(0, 0, 40, 40)
femm.mi_drawrectangle(18, 18, 22, 22)

# 5. Label properties: coil block in circuit "coil", 1 turn; Air is the default
#    block (mi_attachdefault while it is still selected; mi_clearselected after
#    each block -- selections are cumulative; sequence per femm5/pyfemm/demo2.py).
femm.mi_addblocklabel(20, 20)
femm.mi_selectlabel(20, 20)
femm.mi_setblockprop("Coil", 1, 0, "coil", 0, 0, 1)
femm.mi_clearselected()
femm.mi_addblocklabel(5, 5)
femm.mi_selectlabel(5, 5)
femm.mi_setblockprop("Air", 1, 0, "<None>", 0, 0, 0)
femm.mi_attachdefault()
femm.mi_clearselected()

# 6. Open boundary via asymptotic shells; save before analysis; mesh + solve.
femm.mi_makeABC(3, 30, 20, 20, 0)
femm.mi_saveas("hello.fem")
femm.smartmesh(1)
femm.mi_analyze(1)
femm.mi_loadsolution()

# 7. Post-processing: what did we solve, and what flux did 1 A produce?
ptype, freq, depth, unit = femm.mo_getprobleminfo()
print(f"solved: problemtype={ptype} freq={freq}Hz depth={depth}m unit={unit}m")

# mo_getpointvalues returns A, B1, B2, Sig, E, H1, H2, Je, Js, Mu1, Mu2, Pe, Ph, ff.
a, b1, b2 = femm.mo_getpointvalues(20, 20)[:3]
print(f"at coil center: A={a} Wb, Bx={b1} By={b2} T")

cur, volts, flux = femm.mo_getcircuitproperties("coil")
print(f"circuit 'coil': I={cur} A, flux linkage={flux} Wb-turns")
print(f"=> DC self-inductance ~ {flux / cur} H (per model depth)")

# 8. Tidy up (closefemm + server shutdown are done by run-py.py).
femm.mi_close()
femm.mo_close()
