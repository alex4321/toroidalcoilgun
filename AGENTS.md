# AGENTS.md — Coilgun Project

## What this project is

Design and modeling of a **coilgun accelerator**: a **toroidal**, **low-current**, **low-voltage**
coilgun. The core physics/magnetic modeling is done in **FEMM** (Finite Element Method Magnetics).

## Ground rules for agents

- **Modeling tool:** FEMM. Magnetic models (axisymmetric or planar) are authored as `.fem` files;
  treat them as source, not build artifacts.
- **Design intent:** toroidal geometry, deliberately operated at **low current** and **low voltage**.
  Do not introduce high-voltage/high-current assumptions into models or scripts without a stated reason.
- **Language:** Python. Notebooks for exploration (Jupyter), scripts for anything reproducible.
- **Dependencies:** keep `requirements.txt` minimal; add entries only when actually used.
- **Docs:** markdown notes live in `docs/`; keep them updated when design decisions change.

## Layout

- `docs/` — design notes and references (being filled in)
- `notebooks/` — Jupyter exploration
- `femm/` — FEMM models (`.fem`) and related geometry inputs
