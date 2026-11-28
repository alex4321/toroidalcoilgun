-- hello.lua -- smoke test that solves a REAL (if tiny) magnetostatic problem:
-- a square "coil" carrying 1 A inside an air domain, 2-D planar.
-- We solve it and report the coil's flux linkage -> DC self-inductance.
-- Commands follow manual Ch.3 (femm/docs/manual.md); language is Lua 4.

print("hello from FEMM Lua! solving: 4x4 mm square coil, 1 A, in a 40 mm air square")

-- 0. Put generated files (hello.fem, hello.ans) next to this script.
--    arg[0] is the script path; grab its directory part with strfind/strsub.
local s, e = strfind(arg[0], ".*[/\\]")
if s then setcurrentdirectory(strsub(arg[0], 1, e)) end

-- 1. Problem: DC (frequency 0), millimeters, planar, tolerance 1e-8, depth 50 mm.
newdocument(0)
mi_probdef(0, "millimeters", "planar", 1E-8, 50)

-- 2. Materials: linear air, and a coil region (mu_r = 1, current comes from the circuit).
mi_addmaterial("Air", 1, 1, 0, 0, 0, 1)
mi_addmaterial("Coil", 1, 1, 0, 0, 0, 1)

-- 3. Circuit property: series-connected, 1 ampere.
mi_addcircprop("coil", 1.0, 1)

-- 4. Geometry: outer air square (0,0)-(40,40), coil (18,18)-(22,22).
mi_drawrectangle(0, 0, 40, 40)
mi_drawrectangle(18, 18, 22, 22)

-- 5. Label properties: coil block is in circuit "coil", 1 turn; air is the default block.
-- (Labels are placed, then selected by coordinates. mi_clearselected() after
-- each set: the selection is cumulative, so a stale selection would get the
-- NEXT setblockprop applied to it as well -- that would silently drop the
-- coil's circuit assignment. Sequence follows femm5/pyfemm/examples/demo2.py.)
mi_addblocklabel(20, 20)
mi_selectlabel(20, 20)
mi_setblockprop("Coil", 1, 0, "coil", 0, 0, 1)
mi_clearselected()
mi_addblocklabel(5, 5)
mi_selectlabel(5, 5)
mi_setblockprop("Air", 1, 0, "<None>", 0, 0, 0)
mi_attachdefault()   -- while the Air label is still selected
mi_clearselected()

-- 6. Open boundary via asymptotic shells, then mesh + solve.
-- (FEMM 5 requires the document saved on disk before analysis.)
mi_makeABC(3, 30, 20, 20, 0)
mi_saveas("hello.fem")
smartmesh(1)
mi_analyze(1)
mi_loadsolution()

-- 7. Post-processing: what did we solve, and what flux did 1 A produce?
local ptype, freq, depth, unit = mo_getprobleminfo()
print("solved: problemtype=" .. ptype .. " freq=" .. freq .. "Hz depth="
      .. depth .. "m unit=" .. unit .. "m")

-- mo_getpointvalues returns A, B1, B2, Sig, E, H1, H2, Je, Js, Mu1, Mu2, Pe, Ph, ff
-- (manual Ch.3; Lua lets us bind just the leading ones).
local av, b1, b2 = mo_getpointvalues(20, 20)
print("at coil center: A=" .. av .. " Wb, Bx=" .. b1 .. " By=" .. b2 .. " T")
local cur, volts, flux = mo_getcircuitproperties("coil")
print("circuit 'coil': I=" .. cur .. " A, flux linkage=" .. flux .. " Wb-turns")
print("=> DC self-inductance ~ " .. (flux / cur) .. " H (per model depth)")

-- 8. Tidy up.
mi_close()
mo_close()
