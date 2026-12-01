"""Arduino boards with a DS18B20 probe.

arduino_serial.py  USB cable (board on the same computer as the server)
arduino_wifi.py    local network, TCP port 8080 + mDNS (reuses the serial parser)
arduino_push.py    board POSTs to /api/arduino/ingest (works through tunnels/Render)

Front end: the Arduino cards in frontend/templates/dashboard.html.
Outside the server: sketches in external/arduino_sketches/.
"""
