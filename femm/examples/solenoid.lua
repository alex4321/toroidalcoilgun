-- solenoid.lua -- minimal axisymmetric magnetostatic problem (Lua 4, run via ../run-lua.sh).
-- Air-cored solenoid: 100 turns, 1 A, winding r = 5..10 mm, z = -10..10 mm.
-- Prints FEMM's inductance and a Wheeler-formula estimate (~65 uH) as a sanity check.
N = 100; I = 1
-- Generated files (solenoid_lua.fem/.ans) go next to this script, as in hello.lua.
local s, e = strfind(arg[0], ".*[/\\]")
if s then setcurrentdirectory(strsub(arg[0], 1, e)) end
newdocument(0)
mi_probdef(0, "millimeters", "axi", 1e-8, 0, 30)
mi_addmaterial("Air", 1, 1, 0, 0, 0, 0, 0, 1, 0, 0, 0)
mi_addmaterial("Coil", 1, 1, 0, 0, 58, 0, 0, 1, 0, 0, 0)
mi_addcircprop("coil", I, 1)
mi_drawrectangle(5, -10, 10, 10)
mi_makeABC(7, 60, 0, 0, 0)
mi_addblocklabel(7.5, 0); mi_selectlabel(7.5, 0)
mi_setblockprop("Coil", 1, 0, "coil", 0, 0, N); mi_clearselected()
mi_addblocklabel(2, 30); mi_selectlabel(2, 30)
mi_setblockprop("Air", 1, 0, "<None>", 0, 0, 0); mi_clearselected()
mi_saveas("solenoid_lua.fem")
mi_analyze(1)
mi_loadsolution()
i, v, flux = mo_getcircuitproperties("coil")
print(format("FEMM:    L = %.2f uH  (I = %g A, flux = %g Wb)", flux / i * 1e6, i, flux))
print(format("Wheeler: L = %.2f uH", 31.6 * N * N * 0.0075 ^ 2 / (6 * 0.0075 + 9 * 0.02 + 10 * 0.005)))
