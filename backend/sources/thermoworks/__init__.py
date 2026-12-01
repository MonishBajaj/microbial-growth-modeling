"""ThermoWorks Signals via ThermoWorks Cloud.

thermoworks_signals.py   device list + collection (direct, or via the lab sidecar)
thermoworks_appcheck.py  holds the Firebase App Check token ThermoWorks requires

Front end: the Signals card in frontend/templates/dashboard.html,
frontend/templates/thermoworks_appcheck.html (token popup) and
frontend/static/run_watch.js (renews the token during runs).
Outside the server: external/chrome_extension/ (mints the token) and
external/thermoworks_sidecar/ (optional lab-PC helper).
"""
