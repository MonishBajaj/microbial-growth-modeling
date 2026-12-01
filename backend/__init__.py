"""Server-side Python: everything app.py imports. See ARCHITECTURE.md for the map.

core/          accounts, saved runs, stop control (used by every source)
growth_model/  bacteria/food catalog and the growth integrator
sources/       one sub-package per temperature source (meater, thermoworks, arduino)
paths.py       PROJECT_ROOT, where runtime data files live
"""
