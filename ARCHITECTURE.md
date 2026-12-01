# How the project is organized

The project has three parts:

| Part | Folder | Runs where |
|---|---|---|
| **Front end** | `frontend/` | In the browser: HTML pages, CSS, JavaScript |
| **Back end** | `backend/` and `app.py` | On the server (Render, or `python app.py` on a lab computer) |
| **External** | `external/` | On other devices: Arduino boards, the Chrome helper, the lab-PC sidecar |

`app.py` is the only thing the browser talks to. It serves the pages in `frontend/`, answers the routes listed below, and starts one background thread per run, which reads temperatures through a module in `backend/sources/`.

```mermaid
flowchart LR
  subgraph Browser["Browser (frontend/)"]
    D[dashboard.html]
    S[status.html / results.html]
    W[run_watch.js]
  end
  subgraph Server["Server (app.py + backend/)"]
    A[app.py routes]
    M[sources/meater]
    T[sources/thermoworks]
    R[sources/arduino]
    G[growth_model]
    J[core/job_store]
  end
  subgraph Outside["Outside the server (external/ + vendors)"]
    MC[(MEATER Cloud)]
    TC[(ThermoWorks Cloud)]
    CE[Chrome helper]
    AB[Arduino boards]
  end
  D & S & W --> A
  A --> M & T & R & G & J
  M --> MC
  T --> TC
  CE -- App Check token --> A
  AB -- USB / Wi-Fi / HTTPS push --> R
```

## Folder tree

```
microbial_growth_modeling/
├── app.py                    Flask server: every route + the run threads (start here)
├── ARCHITECTURE.md           this map
├── requirements.txt          Python packages (Render installs these)
│
├── frontend/                 ── FRONT END (browser) ──
│   ├── templates/            HTML pages rendered by app.py
│   │   ├── base.html             shared nav bar; loads run_watch.js on every signed-in page
│   │   ├── login.html, forgot_password.html
│   │   ├── dashboard.html        pick model, pick source, start a run (all sources' panels)
│   │   ├── status.html           live progress of one run, Stop button
│   │   ├── results.html          plot + numbers after a run
│   │   └── thermoworks_appcheck.html   popup that gets the ThermoWorks token
│   └── static/
│       ├── style.css             the only stylesheet
│       └── run_watch.js          no-data alerts + ThermoWorks token renewal
│
├── backend/                  ── BACK END (server, imported by app.py) ──
│   ├── paths.py              PROJECT_ROOT: where data files live
│   ├── core/                 shared by everything
│   │   ├── job_store.py          one JSON file per run (status, logs, result)
│   │   ├── run_control.py        Stop button + "continuous" duration
│   │   └── local_accounts.py     dashboard sign-in accounts
│   ├── growth_model/         the science
│   │   ├── pmp_catalog.py        bacteria × food coefficients
│   │   └── corrected_microbial_growth_model.py   growth integrator
│   └── sources/              one folder per temperature source
│       ├── meater/enhanced_meater_api.py
│       ├── thermoworks/thermoworks_signals.py, thermoworks_appcheck.py
│       └── arduino/arduino_serial.py, arduino_wifi.py, arduino_push.py
│
├── external/                 ── RUNS OUTSIDE THE SERVER ──
│   ├── arduino_sketches/     .ino files you upload to the boards
│   ├── chrome_extension/     ThermoWorks App Check helper (Load unpacked)
│   └── thermoworks_sidecar/  optional lab-PC helper app for ThermoWorks
│
├── scripts/                  shell scripts: Cloudflare tunnels for push / sidecar
├── tests/                    python -m tests.test_model_catalog
├── docs/                     user guides, setup guides, FILES.md (every file)
└── legacy/                   old MEATER client, old model, terminal demos (not used by the app)
```

Runtime data stays in the project root and is gitignored: `local_users.json`, `job_store/`, `public_base_url.txt`, `thermoworks_sidecar_url.txt`.

## Each temperature source, front to back

Every source is picked on the dashboard (`data-source="…"` cards in step 2) and started by `POST /analyze`. Each table lists everything else that belongs to that source.

### MEATER

| Layer | Where |
|---|---|
| Front end | `frontend/templates/dashboard.html`: the "MEATER Cloud" card. It has no panel, because it signs in with the dashboard email and password. |
| Routes | `POST /analyze` with `source=meater` |
| Run thread | `app.py`: `_run_mode1` (quick test) and `_run_mode2_3` (short / full / continuous) |
| Back end | `backend/sources/meater/enhanced_meater_api.py`: sign-in, `find_device`, live readings, stale-reading filter |
| Outside | MEATER phone app (Bluetooth to the probe, MEATER Cloud switched on) → MEATER Cloud `public-api.cloud.meater.com` |

### ThermoWorks Signals

| Layer | Where |
|---|---|
| Front end | `dashboard.html`: Signals card and `#signals-panel`; JS `loadSignalsDevices`, `ensureThermoworksAppCheck`, `fillSignalsChannels`. Also `frontend/templates/thermoworks_appcheck.html` (token popup) and `frontend/static/run_watch.js` (renews the token during runs) |
| Routes | `POST /api/signals/devices`, `GET /thermoworks/appcheck`, `GET/POST /api/thermoworks/appcheck`, `GET /api/thermoworks/appcheck/status`, `POST /api/thermoworks/appcheck/bridge`, `POST /analyze` with `source=signals` |
| Run thread | `app.py`: `_run_live_test` / `_run_live_analysis` |
| Back end | `backend/sources/thermoworks/thermoworks_signals.py` (devices + readings), `thermoworks_appcheck.py` (holds the Firebase App Check token) |
| Outside | `external/chrome_extension/thermoworks_appcheck/` (gets the token in your Chrome); optional `external/thermoworks_sidecar/` + `scripts/start_thermoworks_sidecar.sh`; ThermoWorks Cloud |

### Arduino USB

| Layer | Where |
|---|---|
| Front end | `dashboard.html`: "Arduino USB" card and `#arduino-panel`; JS `loadPorts` |
| Routes | `GET /api/arduino/ports`, `POST /analyze` with `source=arduino_usb` |
| Run thread | `app.py`: `_run_live_test` / `_run_live_analysis` |
| Back end | `backend/sources/arduino/arduino_serial.py` |
| Outside | `external/arduino_sketches/temperature_sensor/temperature_sensor.ino` on a board plugged into **the computer running the server** (so not Render) |

### Arduino Wi-Fi

| Layer | Where |
|---|---|
| Front end | `dashboard.html`: "Arduino Wi-Fi" card and `#wifi-panel`; JS `refreshBoards`, `lookupWifi`, `watchWifi` |
| Routes | `GET /api/arduino/wifi`, `POST /analyze` with `source=arduino_wifi` |
| Run thread | `app.py`: `_run_live_test` / `_run_live_analysis` |
| Back end | `backend/sources/arduino/arduino_wifi.py` (reuses the line parser in `arduino_serial.py`) |
| Outside | The same `temperature_sensor.ino` sketch, on the same network as the server: TCP port 8080 and mDNS `_microbial._tcp` |

### Arduino Push

| Layer | Where |
|---|---|
| Front end | `dashboard.html`: "Arduino Push" card and `#push-panel`; JS `refreshPushStatus`, `copyPushUrl` |
| Routes | `POST /api/arduino/ingest` (the board posts here with a token; no sign-in), `GET /api/arduino/push_status`, `POST /analyze` with `source=arduino_push` |
| Run thread | `app.py`: `_run_live_test` / `_run_live_analysis` |
| Back end | `backend/sources/arduino/arduino_push.py` |
| Outside | `external/arduino_sketches/temperature_push/temperature_push.ino`; `scripts/start_push_tunnel.sh` when the server is not public |

### Sample data (no device)

Mode 4 on the dashboard. `POST /analyze` builds a sine-wave temperature series inside the request and renders `results.html` straight away. There's no thread and no source module.

## Shared pieces (not tied to one source)

| Feature | Front end | Routes | Back end |
|---|---|---|---|
| Sign in / accounts | `login.html`, `forgot_password.html` | `/login`, `/register`, `/forgot-password`, `/logout` | `backend/core/local_accounts.py` |
| Pick bacteria + food | `dashboard.html` `#model-panel`; JS `loadModelCatalog` | `GET /api/models` | `backend/growth_model/` |
| Run progress + Stop | `status.html` | `GET /status/<id>`, `GET /api/status/<id>`, `POST /api/stop/<id>` | `backend/core/job_store.py`, `run_control.py` |
| Results plot | `results.html` | `GET /status/<id>` once the run is done | `app.py` (`_finish_analysis`, `_generate_plot`) |
| Your runs list | `dashboard.html` `#jobs-panel`; JS `loadJobs` | `GET /api/jobs` | `job_store.py` |
| No-data alerts | `frontend/static/run_watch.js` (loaded by `base.html`) | `GET /api/jobs` (fields `stalled`, `seconds_since_data`) | `app.py` `_with_data_watch`; `job_store.py` stamps `last_reading_at` |

## Where to look when…

- **A source can't connect or find a device:** that source's `backend/sources/<source>/` module. Its log lines appear on the run's status page.
- **A button or panel looks wrong:** `frontend/templates/dashboard.html`. Search for `=====`: each source's HTML panel and JavaScript start with a marker comment that names its back end.
- **A route returns an error:** `app.py`. Search for `# ----`: routes are grouped by source.
- **The growth numbers look wrong:** `backend/growth_model/`, and check with `python -m tests.test_model_catalog`.
- **Something on a board or in Chrome:** `external/`.

## Running things

| What | Command (from this folder) |
|---|---|
| Web app | `python app.py` (Render runs the same `app.py`) |
| Model tests | `python -m tests.test_model_catalog` |
| ThermoWorks sidecar | `scripts/start_thermoworks_sidecar.sh` |
| Push tunnel | `scripts/start_push_tunnel.sh` |
| Old terminal demos | `python -m legacy.example_usage` |

Every file, one line each: [docs/FILES.md](docs/FILES.md).
Tech stack, how everything works, and known risks (hand-over guide): [docs/KNOWLEDGE_TRANSFER.md](docs/KNOWLEDGE_TRANSFER.md).
