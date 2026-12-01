# What each file does

Paths are relative to the project folder, the one that contains `app.py`. [ARCHITECTURE.md](../ARCHITECTURE.md) is the map: which front-end, route, back-end and external pieces belong to each source. This file lists every file, one line each, in the same folder order.

Virtual environments (`.venv/`, `venv/`) and `__pycache__/` are installed packages and bytecode. They are not part of the program you edit.

Runtime data files stay in the project root and `.gitignore` excludes them: `local_users.json`, `job_store/`, `public_base_url.txt`, `thermoworks_sidecar_url.txt`. `backend/paths.py` points the code at that root.

## Project root

| File | Responsibility |
|---|---|
| `app.py` | Flask server. Every route, the login gate, one background thread per run, the sample-data mode, the plot, and the status JSON. Serves pages from `frontend/`. Binds `0.0.0.0:5000` when started directly. |
| `ARCHITECTURE.md` | Map of the project by source and by layer. |
| `README.md` | Short start. |
| `requirements.txt` | Python packages: numpy, scipy, matplotlib, requests, flask, pyserial, zeroconf, thermoworks-cloud, aiohttp, gunicorn. |
| `.gitignore` | Skips the account file, job JSON, tunnel URL files, both virtualenvs, bytecode, and `.DS_Store`. |

### Routes in `app.py`

| Route | Responsibility |
|---|---|
| `GET /` | Sends an anonymous visitor to login, or a signed-in visitor to the dashboard. |
| `GET/POST /login` | Renders `login.html` and checks `local_accounts.verify_login`. |
| `GET/POST /register` | Creates a profile when the lab access code matches. |
| `GET/POST /forgot-password` | Resets a password with the same code. Sends no email. |
| `GET /logout` | Clears the session. |
| `GET /dashboard` | Renders the three-step form and the current user's jobs. |
| `POST /analyze` | Starts a run from `model_id`, `source`, and `mode`. |
| `GET /status/<task_id>` | Progress page, or the results page once the job has finished. Owner must match the session. |
| `GET /api/status/<task_id>` | JSON polled by the progress page. |
| `POST /api/stop/<task_id>` | Stop button: ends collection, then the growth model runs on what was collected. |
| `GET /api/jobs` | JSON list for Your runs and for `run_watch.js` (includes `stalled`, `seconds_since_data`, `needs_appcheck`). |
| `GET /api/models` | Catalog grouped by bacterium for the two dropdowns. |
| `GET /api/arduino/ports` | USB serial ports on this computer. |
| `GET /api/arduino/wifi` | Boards announcing `_microbial._tcp`, plus an optional `host` lookup. |
| `POST /api/arduino/ingest` | Celsius JSON from a board. Token check, no browser session. |
| `GET /api/arduino/push_status` | Latest push devices, ingest URL, and token for the dashboard panel. |
| `POST /api/signals/devices` | ThermoWorks device list for the Signals panel. |
| `GET /thermoworks/appcheck` | Popup page that starts App Check minting. |
| `GET/POST /api/thermoworks/appcheck` | Stores a browser token, or reports bridge status. POST allows the ThermoWorks origin. |
| `GET /api/thermoworks/appcheck/status` | Poll used by the popup, the dashboard, and `run_watch.js`. |
| `POST /api/thermoworks/appcheck/bridge` | Mints a one-time bridge id. |

## `frontend/` — runs in the browser

Jinja templates rendered by `app.py`. `base.html` is the shell. The other pages extend it, except `thermoworks_appcheck.html`, which is a small standalone popup.

| File | Responsibility |
|---|---|
| `frontend/templates/base.html` | Navbar, flashed messages, loading overlay, and the run-watcher alert area. Loads `run_watch.js` on signed-in pages. |
| `frontend/templates/login.html` | Sign-in and create-profile tabs. |
| `frontend/templates/forgot_password.html` | Reset form: email, new password, lab access code. |
| `frontend/templates/dashboard.html` | Your runs, the three steps, and the browser script that fills models, ports, Wi-Fi boards, push status, and Signals devices. Each source's panel and script start with a `=====` marker comment that names its back end. |
| `frontend/templates/status.html` | Progress bar, timer, log and Stop button. Polls `/api/status/<task_id>`. |
| `frontend/templates/results.html` | Error card, or the PNG, the stat cards, and the log. |
| `frontend/templates/thermoworks_appcheck.html` | Page that asks the helper or the console fallback to POST an App Check token for its `bridge_id`. |
| `frontend/static/style.css` | All visual rules for those pages. The app does not load `docs/DESIGN.md`. |
| `frontend/static/run_watch.js` | Polls `/api/jobs` from any signed-in page. Shows a banner, desktop notification and beep when a run stops getting data, and again when it recovers. Asks the Chrome helper to renew the ThermoWorks token before it expires. |

## `backend/` — runs on the server, imported by `app.py`

| File | Responsibility |
|---|---|
| `backend/paths.py` | `PROJECT_ROOT`, where the runtime data files live. |
| `backend/*/__init__.py` | Each package's docstring says what is in that folder and which front-end and external pieces go with it. |

### `backend/core/` — shared by every source

| File | Responsibility |
|---|---|
| `backend/core/local_accounts.py` | Loads and saves dashboard users, checks the lab access code, hashes passwords, and merges the seed accounts. |
| `backend/core/job_store.py` | `JobRecord` and `JobLogs`. Writes one JSON file per run so another worker, or a later page load, can see status and the plot. Stamps `last_reading_at` for each new reading line. |
| `backend/core/run_control.py` | Stop-button marker checks and the `CONTINUOUS` duration used by continuous monitoring. |

### `backend/growth_model/` — the science

| File | Responsibility |
|---|---|
| `backend/growth_model/pmp_catalog.py` | Every bacterium and food the menu can show. Ready entries hold coefficients. Pending entries hold a reason and `coeffs: null`. `get_model`, `list_models_for_api`, and `require_ready` are the functions other modules call. |
| `backend/growth_model/corrected_microbial_growth_model.py` | The integrator the web app runs. One-minute grid, cubic spline, Runge-Kutta for Q and for log population. `secondary_model` implements `legacy_quadratic` and `ratkowsky_sqrt_egr`. Also the live population estimate shown on each reading. |

### `backend/sources/meater/`

| File | Responsibility |
|---|---|
| `backend/sources/meater/enhanced_meater_api.py` | MEATER Cloud client. Login, `find_device` (retries for a minute and says why nothing is listed), realtime read, stale-sample filter, and `collect_temperature_data_realtime`. |

### `backend/sources/thermoworks/`

| File | Responsibility |
|---|---|
| `backend/sources/thermoworks/thermoworks_signals.py` | Lists devices and collects one channel. Uses `thermoworks-cloud` locally, or POSTs to the sidecar when `THERMOWORKS_SIDECAR_URL` is set. Puts the chosen channel in `ambient_temperature`. |
| `backend/sources/thermoworks/thermoworks_appcheck.py` | Stores browser-minted App Check tokens (including bridge ids) and, on a desktop, opens Chrome to mint one. Cache file defaults to `/tmp/microbial-thermoworks-appcheck-state.json`. |

### `backend/sources/arduino/`

| File | Responsibility |
|---|---|
| `backend/sources/arduino/arduino_serial.py` | Lists USB serial ports and reads one Celsius line at a time into the shared series dictionary. Baud 9600. Waits 2 seconds after open. |
| `backend/sources/arduino/arduino_wifi.py` | Browses `_microbial._tcp`, scans local subnets, and reads the same line protocol over TCP port 8080. |
| `backend/sources/arduino/arduino_push.py` | Token check, public URL helpers, the in-memory deque, and collection from that deque during a run. |

## `external/` — runs outside the server

### `external/arduino_sketches/`

| File | Responsibility |
|---|---|
| `external/arduino_sketches/temperature_sensor/temperature_sensor.ino` | UNO R4 WiFi sketch for USB serial and for the on-LAN TCP/mDNS server. DS18B20 on pin 2. Contains Wi-Fi settings. The other end of `arduino_serial.py` and `arduino_wifi.py`. |
| `external/arduino_sketches/temperature_push/temperature_push.ino` | UNO R4 WiFi sketch that POSTs JSON to `/api/arduino/ingest`. Contains Wi-Fi settings and `SERVER_HOST`. |
| `external/arduino_sketches/temperature_push/README.md` | Short push setup: libraries, tunnel script, and the fields to edit in the sketch. |

Libraries the sketches expect from the Arduino Library Manager: OneWire and DallasTemperature for both; ArduinoMDNS for the sensor sketch; ArduinoHttpClient (and the board's WiFiS3 / WiFiSSLClient) for the push sketch.

### `external/chrome_extension/` — ThermoWorks App Check helper

Load `external/chrome_extension/thermoworks_appcheck/` in Chrome as an unpacked extension. Version 1.3.0.

| File | Responsibility |
|---|---|
| `manifest.json` | Manifest v3. Permissions: storage, tabs, scripting. Host access for ThermoWorks, Render, Cloudflare tunnels, Firebase App Check, and localhost. |
| `background.js` | Service worker. Interactive mint: opens `cloud.thermoworks.com` in the same tab, mints, POSTs the token to the dashboard, returns. Background renewal: mints in a hidden tab and closes it. |
| `dashboard_bridge.js` | Content script on the dashboard origin. Forwards `tw-appcheck-request` and `tw-appcheck-renew` window messages to the service worker. |
| `thermoworks_content.js` | Marker left so an older install still has a file of this name. It does not mint. |
| `popup.html` | Toolbar popup. Shows the installed version and says to let ThermoWorks and Google APIs through ad blockers. |
| `README.md` | Install steps and the ad-blocker failure mode (`ERR_BLOCKED_BY_CLIENT`). |
| `../thermoworks_appcheck.zip` | A packed copy of this extension. The unpacked folder is the one to load while you are changing it. |

### `external/thermoworks_sidecar/`

| File | Responsibility |
|---|---|
| `external/thermoworks_sidecar/thermoworks_sidecar_app.py` | Small Flask app for a lab PC. `GET /health`, `POST /v1/devices`, `POST /v1/collect`, authorized by `THERMOWORKS_SIDECAR_SECRET`. Forces local App Check so it will not proxy to itself. |

## `scripts/`

| File | Responsibility |
|---|---|
| `scripts/start_push_tunnel.sh` | Starts `app.py` and a Cloudflare quick tunnel to port 5000, then writes `public_base_url.txt`. |
| `scripts/start_thermoworks_sidecar.sh` | Kills an old sidecar, starts `external/thermoworks_sidecar/thermoworks_sidecar_app.py` on port 5055, waits for `/health`, starts `cloudflared`, prints the public URL and secret, and writes `thermoworks_sidecar_url.txt`. |
| `scripts/meater_check.py` | Asks MEATER Cloud directly which probes it lists for an email (password typed, not saved). Use it when the dashboard says "no probes" to tell a MEATER app/account problem from a dashboard problem. |

## `tests/`

| File | Responsibility |
|---|---|
| `tests/test_model_catalog.py` | `python -m tests.test_model_catalog`. Prints PASS/FAIL for catalog honesty, the Pseudomonas regression, Juneja table checks, the Bacillus cereus test set, and the direction of two cooling profiles. No network and no hardware. |

## `docs/`

| File | Responsibility |
|---|---|
| `docs/USER_GUIDE.md` | How a signed-in run moves from the form to the plot, and the HTTP each source sends. |
| `docs/ARDUINO_SETUP.md` | What to install, how to wire the DS18B20, what each port number means, and the sketches to paste into the Arduino IDE. |
| `docs/CONNECT_THERMOMETERS.md` | MEATER Cloud sign-in, ThermoWorks Signals, and how to load the Chrome extension. |
| `docs/THERMOWORKS_SIDECAR.md` | Short procedure for the Chrome helper and for the lab-PC sidecar, including the Render environment variables. |
| `docs/DESIGN.md` | IBM Carbon token sheet (colors, type, buttons). Not imported by the app. The pages use `frontend/static/style.css`. |
| `docs/README.md` | Points at those guides. |
| `docs/FILES.md` | This file. |

## `legacy/` — not used by the web app

| File | Responsibility |
|---|---|
| `legacy/meater_api.py` | Earlier MEATER client with a 30-second delay and no stale-sample filter. |
| `legacy/microbial_growth_model.py` | Older class with the Pseudomonas numbers fixed inside `__init__`. Growth rate is forced to 0 below 15 C. |
| `legacy/example_usage.py` | `python -m legacy.example_usage`. Terminal demo of the two files above, including a sample-wave option. Contains a hardcoded MEATER login. Replace that login before running or sharing. |
| `legacy/enhanced_example_usage.py` | `python -m legacy.enhanced_example_usage`. Terminal demo of the current MEATER client plus `CorrectedMicrobialGrowthModel`, with its own plot window. |
| `legacy/microbial-growth-python.md` | Early writeup of the MATLAB-to-Python model and the MEATER client. The file tree at the bottom names modules that are not in this project. |
| `legacy/sample_outputs/*.png` | Plots saved from earlier command-line runs (September 2025). The web app does not open them. |
