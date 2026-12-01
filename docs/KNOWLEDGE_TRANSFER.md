# Knowledge transfer: Microbial Growth Dashboard

This is the hand-over document for someone taking over or helping with this project. It covers:
- what the app does and which tools it uses for each task;
- how one run flows from the browser to the plot;
- how each temperature source works;
- how it is hosted, what to configure, and what can go wrong.

For a quick "which file is which", see [ARCHITECTURE.md](../ARCHITECTURE.md) and [FILES.md](FILES.md). This document explains *why* and *how*.

---

## 1. What the app does

A lab dashboard for predicting bacterial growth in food from a real temperature history.

1. A signed-in user picks a **bacterium + food model** (for example *C. perfringens*, cooling of meat).
2. They pick a **temperature source**:
   - a MEATER wireless probe;
   - a ThermoWorks Signals thermometer;
   - an Arduino board with a DS18B20 probe;
   - built-in sample data.
3. The server records temperatures for the chosen time (minutes, 8 hours, or until Stop).
4. It runs a **Baranyi–Roberts growth model** over that temperature curve.
5. It shows a plot and numbers: how many log CFU the bacteria grew.

While a run is going, the status page shows live readings and a live population estimate. The user can leave and come back later from "Your runs".

---

## 2. The tech stack at a glance

| Layer | Technology | Version / detail | Used for |
|---|---|---|---|
| Language (server) | **Python** | 3.12 locally (numpy 2.4 needs ≥ 3.11) | Everything on the server |
| Web framework | **Flask** | 3.1.3 | Routes, sessions, HTML templates |
| Production server | **gunicorn** | latest | How Render runs `app:app` |
| Templates | **Jinja2** (comes with Flask) | – | HTML pages in `frontend/templates/` |
| Front-end code | **Plain JavaScript** (no React or other framework) | – | Dashboard interactions, polling, alerts |
| Styling | **One hand-written CSS file** | `frontend/static/style.css` | Look and feel, inspired by IBM Carbon (see [DESIGN.md](DESIGN.md)) |
| Numbers / science | **NumPy**, **SciPy** (`CubicSpline`) | 2.4.3, 1.17.1 | Temperature arrays, spline, growth integration |
| Plots | **Matplotlib** (`Agg` back end, no screen needed) | 3.10.8 | Results PNG, sent to the page as base64 |
| HTTP client | **requests** | 2.32.5 | MEATER Cloud API, calls to the sidecar |
| Async HTTP | **aiohttp** | ≥ 3.9 | ThermoWorks library, Chrome DevTools connection |
| ThermoWorks | **thermoworks-cloud** (community Python library) | 0.1.17 | Firebase sign-in and device reads for ThermoWorks Cloud |
| USB serial | **pyserial** | 3.5 | Arduino over a USB cable |
| Network discovery | **zeroconf** (mDNS / Bonjour) | 0.151.5 | Finding Arduino boards on the same Wi-Fi |
| Passwords | **Werkzeug** `generate_password_hash` (comes with Flask) | PBKDF2-SHA256 | Dashboard account hashes |
| Browser extension | **Chrome extension, Manifest V3** | helper v1.3.0 | Getting the ThermoWorks App Check token |
| Microcontroller | **Arduino UNO R4 WiFi** + **DS18B20** probe, C++ (`.ino`) | libraries: OneWire, DallasTemperature, WiFiS3, ArduinoMDNS, ArduinoHttpClient | Arduino temperature sources |
| Tunnels | **Cloudflare quick tunnels** (`cloudflared`) | `*.trycloudflare.com` | Making a lab PC reachable from the internet |
| Hosting | **Render** (web service) | auto-deploys from GitHub | The live website |
| Source control | **Git + GitHub** | remote `monish` = MonishBajaj/microbial-growth-modeling (deployed); `origin` = roysid09/microbial_growth_modeling (original) | Code history, deploys |
| Storage | **JSON files on disk** (no database) | `job_store/`, `local_users.json`, `/tmp/…appcheck-state.json` | Runs, accounts, App Check token |

There is **no database, no React or other front-end framework, and no build step**. You edit a file, restart Flask (or push to GitHub for Render), and the change is live.

---

## 3. How one run works, end to end

```
Browser (dashboard.html)                 Server (app.py)                         Outside
─────────────────────────                ─────────────────                       ───────
1. Sign in ───────────────────────────►  /login checks local_users.json
                                         (stores email + password in session)
2. Pick model  ◄── GET /api/models ────  backend/growth_model/pmp_catalog.py
3. Pick source (+ device list) ───────►  /api/signals/devices, /api/arduino/... ─► ThermoWorks / boards
4. Start ── POST /analyze ────────────►  create_job() → job_store/<id>.json
                                         starts a background thread
   redirected to /status/<id>            thread calls the source's collector ──► MEATER / ThermoWorks /
5. status.html polls                     each reading → job log line "🌡️ …"         Arduino
   GET /api/status/<id> every 2–3 s ◄──  + live population estimate
6. Stop button ── POST /api/stop/<id> ►  run_control: collector stops within ~1 s
7. Run ends                              growth model → matplotlib PNG →
   page reloads into results.html ◄────  result saved in the job file
```

Points worth knowing:

- **One thread per run.** `POST /analyze` returns at once; the reading happens on a Python `threading.Thread`. This is why you can close the tab and come back.
- **Runs are saved as JSON files** (`backend/core/job_store.py`), one per run. Several gunicorn worker processes can all see the same run because they read the same files.
- **Every source returns the same shape:** `time_hours`, `ambient_temperature`, `internal_temperature`. The growth model only uses `ambient_temperature`, the selected probe channel. This is what lets one model serve five different sources.
- **Run modes** (`LIVE_RUNS` in `app.py`):

  | Mode | Name | Length | Reading every |
  |---|---|---|---|
  | 1 | Quick connection test | a few readings | 2 s |
  | 2 | Short real-time | 0.1 h (6 min) | 2 s |
  | 3 | Full real-time | 8 h | 60 s |
  | 5 | Continuous | until Stop | 30 s |
  | 4 | Sample data | instant, no device | – (sine wave) |

---

## 4. Each task / source in detail

### 4.1 MEATER (wireless meat probe)

**Tech:** MEATER Cloud REST API over HTTPS with `requests`. Code: `backend/sources/meater/enhanced_meater_api.py`.

**Chain:** probe ──Bluetooth──► MEATER phone app (or MEATER Block) ──internet──► MEATER Cloud ◄──HTTPS── our server.

**How it works**
1. Sign in with `POST https://public-api.cloud.meater.com/v1/login` and get a bearer token (it does not expire).
   - The email and password are **the same ones used to sign in to the dashboard**. The app saves them in the session at login.
   - There is no separate MEATER login in the code.
2. List probes with `GET /devices`.
   - `find_device` retries for up to 60 s, because a probe can take a moment to appear.
3. Read the chosen probe with `GET /devices/{id}`.
   - `extract_live_meater_reading` throws away readings that are stale (older than `MEATER_PROBE_MAX_AGE_SEC`, default 90 s), have no timestamp, or are outside a sane Celsius range.

**Requirements and pitfalls**
- **The dashboard account must be the same email and password as the MEATER app account.**
  - Wrong password: HTTP 401, which the run log explains.
  - Right password but a different MEATER account: sign-in works, but no probe is found.
- **A probe is listed only while the phone app is open nearby with Bluetooth on and MEATER Cloud switched on** (app → Settings → MEATER Cloud).
- **Rate limits:** MEATER recommends at most 2 requests per minute and allows 60 per minute; above that it returns HTTP 429. The 2-second modes are short on purpose.
- When nothing is found, the run log prints `MEATER_NOT_LISTED_HELP`, a checklist.

### 4.2 ThermoWorks Signals (the hardest one)

**Tech:**
- the `thermoworks-cloud` Python library (Firebase Auth + Firestore behind the scenes) on `aiohttp`;
- a **Firebase App Check** token;
- the **Chrome extension** to get that token.

Code:
- `backend/sources/thermoworks/thermoworks_signals.py` (devices + readings);
- `thermoworks_appcheck.py` (the token).

**Chain:** probe ──► Signals base ──Wi-Fi──► ThermoWorks Cloud (Google Firebase) ◄── our server.

**How reading works**
- Sign in with the ThermoWorks email and password (entered in the Signals panel).
- List devices, pick a serial number + channel (1–4), and read that channel every interval.
- Readings older than `THERMOWORKS_PROBE_MAX_AGE_SEC` (default 90 s) or with a status like "no probe" or "disconnected" are rejected.
- A second ("companion") channel is plotted for reference only.

**The App Check problem: why ThermoWorks keeps "disconnecting"**
- ThermoWorks Cloud refuses every request that doesn't carry an **App Check token**. The library adds it as the header `X-Firebase-AppCheck`.
- The token can only be obtained by running **Google reCAPTCHA Enterprise on `cloud.thermoworks.com` inside a real, visible Chrome**. ThermoWorks rejects headless (invisible) Chrome.
- **The token lasts about 1 hour.** The server treats it as expired 2 minutes early.
- When it expires, every read fails with "App Check token missing". The run keeps retrying and resumes as soon as a new token arrives ("✅ reads working again").

**Three ways a token arrives**

| Path | How | Hands-free? |
|---|---|---|
| **A. Chrome helper extension** (main path on Render) | `external/chrome_extension/thermoworks_appcheck/`. See below. | Yes, while a dashboard tab is open in that Chrome and the computer is awake |
| **B. Lab-PC sidecar** | `external/thermoworks_sidecar/` on an always-on desktop, exposed with a Cloudflare tunnel. Render forwards ThermoWorks calls to it in 5-minute chunks. It opens real Chrome itself through the **Chrome DevTools Protocol** to get tokens. | Yes, fully, as long as that PC is on and signed in to its desktop |
| **C. Server with a screen** | `python app.py` on a lab PC: `_mint()` opens Chrome directly (needs `DISPLAY`) | Yes, on that PC |

**How the Chrome helper (path A) works**
- **First token, when you click Refresh:**
  1. The dashboard asks the server for a one-time **bridge id**.
  2. The page sends it to the extension through `window.postMessage` → content script `dashboard_bridge.js` → service worker `background.js`.
  3. The extension opens `cloud.thermoworks.com` and runs reCAPTCHA in the page ("MAIN world" scripting).
  4. It swaps the reCAPTCHA result for an App Check token at `content-firebaseappcheck.googleapis.com`.
  5. It POSTs the token to `/api/thermoworks/appcheck` with the bridge id.
- **Renewal during a run (v1.3.0):**
  - `frontend/static/run_watch.js`, loaded on every signed-in page, checks the token.
  - When less than 15 minutes are left, it asks the extension to renew. The extension opens ThermoWorks in a **hidden background tab**, gets a new token, posts it and closes the tab, in about 30 s.
  - A localStorage lock makes sure only one open tab asks at a time.
- **After an update** to the extension's files, reload it in `chrome://extensions`. The folder must be the current one: `external/chrome_extension/thermoworks_appcheck`.
- The extension only talks to the hosts in its `manifest.json`: `*.onrender.com`, `*.trycloudflare.com`, localhost, ThermoWorks and Firebase. A dashboard on another domain must be added there.

**Token storage:** in memory plus `/tmp/microbial-thermoworks-appcheck-state.json`, so all gunicorn workers share it. It is lost when Render restarts the service, so you click Refresh again.

### 4.3 Arduino over USB

**Tech:** `pyserial`, 9600 baud, one Celsius number per line. Code: `backend/sources/arduino/arduino_serial.py`. Sketch: `external/arduino_sketches/temperature_sensor/temperature_sensor.ino`.

- **Hardware:** Arduino UNO R4 WiFi + DS18B20 waterproof probe on **pin 2**, with a **4.7 kΩ pull-up** resistor. Libraries: OneWire and DallasTemperature.
- The port list (`GET /api/arduino/ports`) shows only USB-like ports: `ttyACM`, `ttyUSB`, `usbmodem`.
- Opening the port resets the board, so the code waits 2 s first.
- **It only works when the server runs on the same computer as the cable.** It can't work from Render.

### 4.4 Arduino over Wi-Fi (same network)

**Tech:** raw **TCP socket on port 8080**, plus **mDNS/Bonjour** discovery with `zeroconf` (service `_microbial._tcp`). Code: `arduino_wifi.py`. Same sketch as USB.

- The board joins Wi-Fi (SSID and password are set in the sketch), advertises itself as `temp-XXXX` (the last bytes of its MAC address), and serves the same one-number line on port 8080.
- The dashboard finds boards automatically, or you type the IP address.
- **The server and the board must be on the same local network.** It can't work from Render.

### 4.5 Arduino Push (works with Render)

**Tech:** the board makes an **HTTPS POST** (`WiFiSSLClient` + `ArduinoHttpClient`) to `/api/arduino/ingest` with a **bearer token**. Code: `arduino_push.py`. Sketch: `external/arduino_sketches/temperature_push/temperature_push.ino`.

- The board sends `{"celsius": …, "device_id": …}` every few seconds.
- The server keeps the readings in an **in-memory buffer**, and a push run reads from that buffer.
- `SERVER_HOST` in the sketch must be the live host without `https://` (your Render host, or a `trycloudflare.com` host from `scripts/start_push_tunnel.sh`). The port is 443.
- The token is `ARDUINO_PUSH_TOKEN`. Set your own on Render; the code has a default.
- The buffer is **not saved to disk**: a restart empties it, and with several gunicorn workers the POST and the run must land on the same worker.

### 4.6 Sample data

Mode 4. A 50-hour sine wave (25 ± 10 °C) built in the request. There's no thread and no device. It is used to check the model against the original MATLAB results.

---

## 5. The science: growth model

Code: `backend/growth_model/`.

- **Primary model: Baranyi–Roberts.**
  - Two equations: the "physiological state" Q (lag phase), and the log population y up to a maximum `ymax`.
    - dQ/dt = μmax(T)
    - dy/dt = μmax(T) · α(Q) · (1 − e^(y − ymax)), with α(Q) = 1/(1 + e^−Q)
  - Starting values: `y0` (initial log CFU), `h0` (lag), `ymax`.
- **Secondary model** (growth rate from temperature), one of:
  - `legacy_quadratic`: μ = a(T − Tmin)² (1 − e^(b(T − Tmax))). Used by the Pseudomonas baseline and the *Bacillus cereus* `Test_Parameter` set.
  - `ratkowsky_sqrt_egr`: EGR = [a(T − Tmin)]² (1 − e^(b(T − Tmax))), in log10 CFU/h. Used by the Juneja (2001) cooling models.
- **Numerical method:**
  1. Put the measured temperatures on a **1-minute grid** with a SciPy **cubic spline**.
  2. Integrate with **4th-order Runge–Kutta** (RK4).
  3. During a run, `LivePopulationEstimate` does the same step by step on each new reading, with straight lines between readings.
- **Catalog** (`pmp_catalog.py`): **89 entries, 4 ready to run**:
  - Pseudomonas (MATLAB-matched default);
  - *C. perfringens* cooling (Juneja 2001);
  - *C. botulinum* cooling (Juneja 2001);
  - *B. cereus* `Test_Parameter`.

  The other 85 follow the names in USDA **PMP Online** so the menus match, but stay disabled (`pending_coefficients`) until someone adds checked coefficients. PMP Online has no API, so coefficients are typed in by hand from papers.
- **Tests:** `python -m tests.test_model_catalog` checks the ready models against published Table 4 values and the old MATLAB output.

Adding a model means adding a `MODELS` entry with:
- `status: 'ready'`;
- `coeffs` (`Tmin_C`, `Tmax_C`, `a`, `b`, `y0`, `h0`, `ymax`, `secondary`);
- a citation.

Then add a check to the test file.

---

## 6. Shared features

| Feature | How it's built |
|---|---|
| **Accounts** | `local_users.json`, with passwords hashed by Werkzeug (PBKDF2-SHA256). Creating a profile or resetting a password needs the lab **access code** (`LAB_ACCESS_CODE`). Three lab accounts are added automatically. Passwords can't be read back, only reset. |
| **Sessions** | Flask's signed cookie. It holds the email and **the plaintext password** (so MEATER can reuse it). See the risks in section 9. |
| **Run storage** | `job_store/<id>.json`: status, log lines, last reading time, result and plot. Each user only sees their own runs (`owner` = email). |
| **Stop button** | `backend/core/run_control.py`: collectors check a `should_stop()` function between readings and sleep in short steps, so Stop takes effect within about 1 s. |
| **"Your runs" list** | The dashboard polls `GET /api/jobs` every 15 s. |
| **No-data alerts** | `run_watch.js` polls `/api/jobs` every 30 s. A run counts as stalled when no new reading has arrived for max(4 × interval, 2 min). You then get an on-page banner, a browser notification, a beep and "⚠ No data" in the tab title, plus "Data is back" when it recovers. You must click **Enable alerts** once per browser. |
| **Plots** | Matplotlib → PNG → base64 string embedded in `results.html`. There are no image files. |

---

## 7. Hosting and day-to-day operations

### Render (the live site)
- Render watches the GitHub repo **MonishBajaj/microbial-growth-modeling** (`monish` remote, `main` branch). **A push to `main` deploys automatically.**
- The build installs `requirements.txt`. The start command (set in the Render dashboard, not in the repo) runs gunicorn on `app:app`. `app.py` must stay in the root folder.
- On Render, **these don't work**: Arduino USB and Arduino Wi-Fi (Render can't see your laptop's USB or local network).
- **These work**: MEATER, ThermoWorks (with the Chrome helper or the sidecar), Arduino Push, and sample data.
- **Every deploy or restart:**
  - stops any running runs;
  - clears the App Check token and the push buffer;
  - may wipe `job_store/` and accounts created on the site, unless a Render persistent disk is attached.

### Running locally / on a lab PC
```bash
python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
.venv/bin/python app.py               # http://127.0.0.1:5000
.venv/bin/python -m tests.test_model_catalog
scripts/start_push_tunnel.sh          # public URL for Arduino Push
scripts/start_thermoworks_sidecar.sh  # sidecar + tunnel for ThermoWorks
```
Locally, every source works, including USB and Wi-Fi, and Chrome can get the ThermoWorks token by itself.

Cloudflare quick-tunnel URLs **change every time** the script restarts. Update `THERMOWORKS_SIDECAR_URL` on Render, or `SERVER_HOST` in the push sketch, each time.

### Deploying a change
1. Edit and test locally.
2. `git commit` and `git push monish main`. Render rebuilds in a few minutes.
3. If anything in `external/chrome_extension/` changed: reload the extension in `chrome://extensions` on every lab Chrome, and rebuild `thermoworks_appcheck.zip`.
4. If an `.ino` sketch changed: re-upload it with the Arduino IDE.

---

## 8. Configuration (environment variables)

Set these in Render → Environment, or in your shell locally. All are optional; the defaults are in the code.

| Variable | Used by | Meaning |
|---|---|---|
| `LAB_ACCESS_CODE` | accounts | Code needed to create a profile or reset a password |
| `ARDUINO_PUSH_TOKEN` | Arduino Push | Token the board must send; must match the sketch |
| `PUBLIC_BASE_URL` / `RENDER_EXTERNAL_URL` | Arduino Push | Public origin shown to the board |
| `MEATER_PROBE_MAX_AGE_SEC` | MEATER | Oldest reading accepted (default 90) |
| `MEATER_REQUIRE_COOK` | MEATER | Only accept probes with an active cook |
| `THERMOWORKS_PROBE_MAX_AGE_SEC` | ThermoWorks | Oldest reading accepted (default 90) |
| `THERMOWORKS_SIDECAR_URL` / `THERMOWORKS_SIDECAR_SECRET` | ThermoWorks | Send ThermoWorks calls to the lab-PC sidecar |
| `THERMOWORKS_SIDECAR_PORT` | sidecar | Port of the sidecar app (default 5055) |
| `THERMOWORKS_APPCHECK_TOKEN` / `_TTL_SECONDS` | ThermoWorks | Paste a token by hand (good for about 1 h only) |
| `THERMOWORKS_APPCHECK_STATE` | ThermoWorks | Where the token file is kept |
| `THERMOWORKS_FORCE_LOCAL` | sidecar | Stops the sidecar from forwarding to itself |
| `JOB_STORE_DIR`, `LOCAL_USERS_FILE` | storage | Move runs or accounts, e.g. onto a persistent disk |
| `DISPLAY` | ThermoWorks | Set automatically on a desktop; lets the server open Chrome itself |

---

## 9. Known limitations and risks (read before changing things)

1. **The plaintext password is in the session cookie.** Flask cookies are signed but **not encrypted**, so anyone who copies the cookie can read the password. It's there because MEATER needs it. A safer design would store only the MEATER bearer token after the first sign-in.
2. **`app.secret_key = os.urandom(24)`.** A new key is made each time the server starts, so:
   - everyone is signed out on every deploy;
   - **if gunicorn runs more than one worker**, a sign-in on one worker isn't recognised by another. Set a fixed key from an environment variable before adding workers.
3. **Default secrets live in the code**: push token, sidecar secret, access code, and the Wi-Fi name and password in the sketches. Override them with environment variables, and edit the sketches before sharing.
4. **ThermoWorks needs a real Chrome every hour** (section 4.2). Without the helper plus an open dashboard tab, or the sidecar, a run loses data after about 1 h.
5. **Render restarts** stop runs and lose the token, the push buffer, and possibly run history (section 7).
6. **Arduino USB and Wi-Fi only work when the server runs locally.**
7. **Only 4 of 89 models are runnable.** The rest are placeholders until coefficients are verified.
8. **Automated tests cover only the growth model.** Sources are tested by hand with the Quick connection test (mode 1).
9. **The MEATER and ThermoWorks APIs belong to those companies.** ThermoWorks' App Check rules or MEATER's limits can change without notice and break the source. Start debugging in the run log.

---

## 10. Where to look when something breaks

| Symptom | First place to look |
|---|---|
| "Read failed: App Check token missing" | Chrome helper loaded (v1.3.0)? Dashboard tab open? Laptop awake? Then click **Renew now** / **Refresh**. See 4.2. |
| MEATER "no probe found" | Phone app open, Bluetooth on, MEATER Cloud on, and the same account as the dashboard. See 4.1. |
| MEATER HTTP 401 | Dashboard password ≠ MEATER password |
| MEATER HTTP 429 | Too many requests; wait a minute, use a longer interval |
| Arduino USB: no port listed | The server isn't on the computer with the cable, or the cable is charge-only |
| Arduino Wi-Fi: board not found | Different network, or the network blocks mDNS; type the IP address |
| Arduino Push: no readings | `SERVER_HOST` or token mismatch; tunnel URL changed; Render restarted |
| "⚠ No data for N min" | The source stopped. The run's log explains which and why. |
| Growth numbers look wrong | `python -m tests.test_model_catalog`, then the coefficients in `pmp_catalog.py` |
| Page or button broken | `frontend/templates/dashboard.html` (search `=====`) and the browser console |
| Route error | `app.py` (search `# ----`) and the Render logs |

---

## 11. How the project was built

### History (from `git log`)

| When | Who / tools | What |
|---|---|---|
| Sep 2025 | roysid09 (original repo `roysid09/microbial_growth_modeling`), 1 commit | Python port of the lab's MATLAB growth model plus a MEATER client, run as terminal scripts with PNG plots. This code is now in `legacy/`; the model became `backend/growth_model/`. The `.DS_Store` file and Python 3.12/3.13 `.pyc` files suggest a Mac. |
| 20–22 Nov 2026 | Monish (`Moneshk`) in VS Code, 17 commits | The Flask dashboard; Render hosting (gunicorn); ThermoWorks with App Check, the Chrome helper and the sidecar; the three Arduino paths; accounts; saved runs; the PMP food menus |
| 22 Nov 2026 onward | Monish in VS Code | Docs; continuous mode and live population estimate; ThermoWorks token renewal and no-data alerts; MEATER diagnostics; the folder reorganization; this guide |



### Creating a new file

In VS Code: Explorer panel → **New File**. Then:
1. Put it in the right folder:
   - browser code → `frontend/`;
   - server code for a source → `backend/sources/<source>/`;
   - shared server code → `backend/core/`;
   - science → `backend/growth_model/`;
   - anything that runs on a board or in Chrome → `external/`.
2. Start it with a short docstring/comment saying what it does and what calls it.
3. Import with full paths: `from backend.sources.meater.enhanced_meater_api import …`. For a data file in the project root, use `backend/paths.PROJECT_ROOT`.
4. Add one line for it in [FILES.md](FILES.md). Add it to [ARCHITECTURE.md](../ARCHITECTURE.md) if it's a new source or feature.
5. Run `python -m tests.test_model_catalog` and a Quick connection test, then commit.

### Why Render (and not Azure)

The repo doesn't record the original reasons. These are the reasons that hold up against what the app needs:

- **Render fits a small Flask app with almost no setup.**
  - Connect the GitHub repo, set the build command (`pip install -r requirements.txt`) and the start command (gunicorn), and every push deploys.
  - There's no Docker, no cloud account structure, and no portal setup.
  - It gives an **HTTPS URL** automatically (`*.onrender.com`). Arduino Push needs that for TLS, and the Chrome helper's `host_permissions` are written around it.
- **Azure App Service could run this same app.** Nothing in the code is Render-specific except the `RENDER_EXTERNAL_URL` fallback and the `*.onrender.com` entries in the Chrome helper manifest. But on Azure:
  - setup takes more steps (subscription, resource group, App Service plan, deployment settings);
  - the free tier caps daily CPU time and does not keep the app running ("Always On" is a paid option). That's a problem for long background runs.
- **Consider Azure (or a university server)** if UGA provides it for free, or if you need a fixed IP, campus sign-in, or guaranteed always-on hosting. Moving is mostly configuration work:
  1. host `app.py` with gunicorn;
  2. set the same environment variables;
  3. add the new domain to the Chrome helper's `manifest.json`;
  4. change `SERVER_HOST` in the push sketch.
- **A Render limit to remember:** on Render's free plan, a web service with no incoming traffic for 15 minutes is put to sleep, which stops runs. An open dashboard tab polls every 15–30 s and keeps it awake, but long unattended runs need a paid plan. Check which plan the service uses in the Render dashboard.

---

## 12. Glossary

- **App Check**: a Google Firebase feature that only lets "real" app or browser clients talk to ThermoWorks' database. It proves itself with a short-lived token.
- **reCAPTCHA Enterprise**: Google's invisible bot check that App Check uses on the ThermoWorks website.
- **Bridge id**: a one-time code that links the Chrome helper's token to your dashboard session.
- **Sidecar**: a small helper server on a lab PC that handles ThermoWorks for Render.
- **Cloudflare quick tunnel**: a free temporary public URL (`*.trycloudflare.com`) that forwards to a program on your PC.
- **mDNS / Bonjour**: how devices announce themselves on a local network ("temp-ab12.local").
- **DS18B20**: a digital waterproof temperature probe (one-wire bus).
- **Baranyi–Roberts**: the standard predictive-microbiology growth model with a lag phase.
- **EGR**: exponential growth rate (log10 CFU per hour).
- **PMP Online**: USDA's Pathogen Modeling Program website, which the bacteria and food menus follow.
- **Job / run**: one analysis, stored as `job_store/<id>.json`.
- **gunicorn worker**: one of several Python processes serving the site; they share state only through files.
