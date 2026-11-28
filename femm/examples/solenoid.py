"""solenoid.py -- the same problem as solenoid.lua, via pyfemm (run with ../run-py.py)."""
import os
import femm

# Generated files (solenoid_py.fem/.ans) go next to this script, as in hello.py.
femm.callfemm("setcurrentdirectory(" + femm.quote(os.path.dirname(os.path.abspath(__file__))) + ")")

N, I = 100, 1
femm.newdocument(0)
femm.mi_probdef(0, "millimeters", "axi", 1e-8, 0, 30)
femm.mi_addmaterial("Air", 1, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0)
femm.mi_addmaterial("Coil", 1, 1, 0, 0, 58, 0, 0, 1, 0, 0, 0)
femm.mi_addcircprop("coil", I, 1)
femm.mi_drawrectangle(5, -10, 10, 10)
femm.mi_makeABC(7, 60, 0, 0, 0)
femm.mi_addblocklabel(7.5, 0); femm.mi_selectlabel(7.5, 0)
femm.mi_setblockprop("Coil", 1, 0, "coil", 0, 0, N); femm.mi_clearselected()
femm.mi_addblocklabel(2, 30); femm.mi_selectlabel(2, 30)
femm.mi_setblockprop("Air", 1, 0, "<None>", 0, 0, 0); femm.mi_clearselected()
femm.mi_saveas("solenoid_py.fem")
femm.mi_analyze(1)
femm.mi_loadsolution()
i, v, flux = femm.mo_getcircuitproperties("coil")[:3]
print(f"FEMM:    L = {flux / i * 1e6:.2f} uH  (I = {i} A, flux = {flux} Wb)")
r, l, c = 0.0075, 0.02, 0.005
print(f"Wheeler: L = {31.6 * N**2 * r**2 / (6*r + 9*l + 10*c):.2f} uH")
