"""Temperature sources. Each collector returns the same series dict
(time_hours, ambient_temperature, internal_temperature, readings_count) and logs
each new sample as "🌡️ Reading #N", which job_store uses for no-data alerts.

meater/       MEATER Cloud (phone app + MEATER Cloud)
thermoworks/  ThermoWorks Signals via ThermoWorks Cloud (+ App Check token)
arduino/      Arduino over USB, local Wi-Fi, or HTTPS push
"""
