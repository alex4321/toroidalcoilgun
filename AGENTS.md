# AGENTS.md — Coilgun Project

## What this project is

Design and modeling of a **coilgun accelerator**: a **toroidal**, **low-current**, **low-voltage**
coilgun. The core physics/magnetic modeling is done in **FEMM** (Finite Element Method Magnetics).

## Ground rules for agents

- **Modeling tool:** FEMM. Magnetic models (axisymmetric or planar) are authored as `.fem` files;
  treat them as source, not build artifacts.
- **Design intent:** toroidal geometry, deliberately operated at **low current** and **low voltage**.
  Do not introduce high-voltage/high-current assumptions into models or scripts without a stated reason.
- **Languages:**
  - **Lua is the primary scripting language** — FEMM's built-in Lua is used to set up geometry,
    materials, mesh and to run simulations (`.lua` scripts driving FEMM directly).
  - **Python is secondary** — used outside FEMM for analysis and visualization of exported results.
    Do NOT assume results flow from FEMM through a Python host API; FEMM-side work stays in Lua,
    and data crosses the boundary via exported files.
- **Dependencies:** keep `requirements.txt` minimal; add entries only when actually used.
- **Docs:** markdown notes live in `docs/`; keep them updated when design decisions change.

## Layout

- `docs/` — design notes and references (being filled in)
- `femm/` — FEMM models (`.fem`) and Lua scripts (`.lua`) that set up and run them
- `notebooks/` — Jupyter (Python) analysis and visualization of exported FEMM results
