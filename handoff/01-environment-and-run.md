# 1. Environment, and how to run it

## What has to be on the machine

| | |
| --- | --- |
| **Python** | 3.12 is what it is developed on (`.python-version`). 3.10 or newer works; nothing uses a 3.12-only feature. |
| **OS** | Developed on Windows 10. Nothing is Windows-specific except the `.bat` launchers; the application itself runs anywhere Python does. |
| **Packages** | `flask>=3.0` and `openpyxl>=3.1`. That is the whole list for the web application. |
| **Browser** | Any modern one. The sign-in page plays an MP4 and uses CSS custom properties, `color-mix` and `aspect-ratio`. |

`requirements.txt` — what a host installs:

```
flask>=3.0
openpyxl>=3.1
```

`requirements-streamlit.txt` — only for the older Streamlit front end
(`app.py`, `ui/`), which is kept for local use and is not deployed:

```
-r requirements.txt
streamlit>=1.40
pandas>=2.2
```

Optional, for the verification suites only: `playwright` plus its Chromium
build (`python -m playwright install chromium`). The application never needs it.

## Running it locally

```
python -m pip install -r requirements.txt
python web.py
```

```
==============================================================
  Annual Fee Recurring Engine
==============================================================
  Open:  http://127.0.0.1:8780/login.html
  Guest: reco / reco@123   - the sample login, for a look round
  Demo:  admin / rfc@2025   or   operator / fee@2025
  Stop:  Ctrl+C
==============================================================
```

On Windows, `run_web.bat` does the same and opens the browser: it checks that
Python is on PATH, installs the requirements on first run, opens
`http://127.0.0.1:8780/login.html` and then starts the server.

### The port

**8780**, overridable with the `RFC_PORT` environment variable.

> Port **8770 belongs to a different application** on the author's machine
> (the KONA WebView API Console) and must never be bound by this one. If you
> change the default, do not change it to 8770.

### Two things to know before you edit anything

1. The server runs with `debug=False, use_reloader=False`. **Every change to a
   `.py` file and every change to a template needs the server restarted** —
   Jinja's auto-reload is off with the reloader. CSS and JS under `static/`
   are served from disk, so those only need a browser refresh.
2. On Windows a killed console can leave a stale `python web.py` holding the
   port. Find and stop it before restarting:

   ```
   netstat -ano | findstr ":8780" | findstr LISTENING
   taskkill /PID <pid> /F
   ```

### The other entry points

| Command | What it starts |
| --- | --- |
| `python web.py` | **The application.** Flask, real `.html` URLs, port 8780. |
| `run_web.bat` | The same, with the dependency check and the browser. |
| `streamlit run app.py` / `run_app.bat` | The older Streamlit front end. Same `rfc/` engine, fewer screens. Kept for local use. |
| `python serve_live.py` / `run_live.bat` | The Streamlit app behind a Cloudflare quick tunnel, for a temporary public URL. |
| `wsgi.py` | The WSGI entry point hosts import (`wsgi:app`). |

## What the first run creates

All of it under `data/`, all of it gitignored, none of it in the deployment
bundle:

| File | What it holds |
| --- | --- |
| `data/users.json` | Accounts: username, full name, PBKDF2-HMAC-SHA256 hash (200,000 iterations), per-account salt. Never a readable password. |
| `data/appearance.json` | Per-account appearance preferences. |
| `data/secret.key` | The cookie signing key, kept so a restart does not sign everybody out. |

Three accounts are seeded on first run.

**reco / reco@123** (*Guest User*) is the sample login. The sign-in card
prints it, with a button that fills the form in, so anyone can look round
without registering. It is made wherever the app runs and accepted
everywhere, a public URL included — a demonstration nobody can get into is
no demonstration. `RFC_NO_GUEST=1` takes it away, page and all.

**admin / rfc@2025** and **operator / fee@2025** are the operator logins.
They are switched off automatically when the app detects it is on a public
URL (`auth.is_public_mode()`), where every other visitor has to create an
account instead, and `RFC_NO_DEMO_ACCOUNTS=1` stops them being created at
all.

## Environment variables

| Variable | Default | What it does |
| --- | --- | --- |
| `RFC_PORT` | `8780` | The port `python web.py` listens on. |
| `RFC_SECRET_KEY` | generated | Cookie signing key. Set it on a host with more than one instance. |
| `RFC_PUBLIC` | unset | `1` forces public mode: the page says so, and an account still on its shipped password is refused. |
| `RFC_NO_DEMO_ACCOUNTS` | unset | `1` stops `admin` / `operator` being created at all. |
| `RFC_NO_GUEST` | unset | `1` takes the sample login `reco` / `reco@123` away: not created, not accepted, not printed on the sign-in page. |
| `RFC_DEMO_URL` | unset | Where the home page plays the product demo from, for a copy that does not carry the 68 MB file. |
| `RFC_DATA_DIR` | `./data` | Where state is written when the folder beside the code is read-only. |
| `KV_REST_API_URL` / `KV_REST_API_TOKEN` | unset | An Upstash-style Redis REST store, used for accounts and session state on a serverless host. Vercel's marketplace sets these. Any pair of names ending `..._REST..._URL` / `..._REST..._TOKEN` is found, whatever prefix the host chose. |

`reference/DEPLOY.md` is the full account of hosting, including what a
serverless host does to a stateful application and how this one answers it.

## Deployment targets that are already wired

- **Vercel** — `wsgi.py` + `vercel.json` + `pyproject.toml`; `.vercelignore`
  keeps the 68 MB demo film and the screenshot folders out of the bundle.
- **Anything with a Procfile** (Render, Railway, Heroku-likes) —
  `web: gunicorn wsgi:app --bind 0.0.0.0:$PORT --workers 1 --threads 8 --timeout 120`.
  `render.yaml` is a ready blueprint.
- **Docker** — `Dockerfile` and `.dockerignore`.

One worker is deliberate: with the file-backed store, two workers on one box
would hold two different working states.
