# Hosting the Annual Fee Recurring Engine

The application is the Flask one — the same thing `run_web.bat` starts on
`http://127.0.0.1:8780`. Nothing about the business behaviour changes when it
is hosted; what changes is where it is allowed to write and how long anything
it holds stays held.

Two files are all a host needs:

| File | What it is for |
| --- | --- |
| `wsgi.py` | The application, as a host imports it: `wsgi:app` |
| `requirements.txt` | Flask and openpyxl, and nothing else |

---

## Vercel

### 1. Push the repository to GitHub

Vercel deploys from a Git repository. Nothing extra is needed in it: the
`vercel.json`, `pyproject.toml`, `.python-version` and `.vercelignore` files
are already there.

### 2. Import the project

On [vercel.com](https://vercel.com) → **Add New… → Project** → pick the
repository → **Deploy**. There is no framework preset to choose and no build
command to write; Vercel reads `pyproject.toml`, finds

```toml
[tool.vercel]
entrypoint = "wsgi:app"
```

and serves every path from that one application — `/login.html`,
`/schedule.html`, `/engine.html` and the rest.

### 3. Set one environment variable

**Settings → Environment Variables**, for Production, Preview and Development:

| Name | Value |
| --- | --- |
| `RFC_SECRET_KEY` | 64 random hex characters |

Make one with:

```bash
python -c "import secrets; print(secrets.token_hex(32))"
```

This signs the session cookie. Without it the app derives a key from the
deployment's own name so a demo still works, but anyone who knows that name
could forge a sign-in. Set it.

Three more, and on anything other people can reach you want all three:

| Name | Value | What it does |
| --- | --- | --- |
| `RFC_PUBLIC` | `1` | Tells the app it is on a public URL. The sign-in page says so, the account page lists any login still on its shipped password, **and an account still on that password cannot sign in** — so the page's promise is kept. Change the password and the account works again |
| `RFC_NO_DEMO_ACCOUNTS` | `1` | Stops `admin` / `operator` being created at all. With this set and no accounts, the only way in is the sign-up page |
| `RFC_DEMO_URL` | a URL | Plays the product demo from somewhere else entirely. Not needed: the film ships in `public/`, which the host serves itself |
| `RFC_NO_GUEST` | `1` | Takes the sample login `reco` / `reco@123` away — not created, not accepted, and the sign-in page stops printing it. Only for a deployment that is no longer a demonstration |

Redeploy after adding them.

### 4. The demo film

Nothing to do: it is in `public/Recurring Fee Collection Demo.mp4`, and
everything under `public/` is
served by the host itself, from its CDN, without the application being asked.
The film plays on the hosted home page, it is not inside the function, and it
costs a cold start nothing.

To play it from somewhere else — a bucket, a Blob store, another CDN — set
`RFC_DEMO_URL` to its address and that is what the page plays instead.

### 5. Sign in

`https://<your-project>.vercel.app/login.html`. The sign-in card prints the
sample login — **`reco` / `reco@123`, shown as *Guest User*** — and a button
that fills it in, so a visitor can look round without registering. That one
login is made on every instance and accepted everywhere, `RFC_PUBLIC` and
`RFC_NO_DEMO_ACCOUNTS` notwithstanding: an application nobody can get into
cannot be demonstrated. `RFC_NO_GUEST=1` takes it away when the deployment
stops being a demonstration.

`admin` / `rfc@2025` and `operator` / `fee@2025` are the other story: with
the two flags above they are never created and never accepted, so the only
other way in is **Create account**.

---

## What a serverless host does to a stateful app

Read this before showing the deployment to anyone.

A serverless host does not run the app. It imports it, answers a request with
it, and is free to throw that instance away and start another for the next
request. Two things follow.

**The deployed files are read only.** The accounts, the appearance
preferences and the cookie signing key are written to the temporary folder
instead, seeded from whatever shipped. `rfc/runtime.py` is what decides this,
and nothing else in the app knows the difference.

**A browser's working state — the sheet it has loaded, the configuration it is
running, the runs it has made — has to outlive the instance.** It is written
to the temporary folder as well, which carries it across one instance being
re-used. That is most of the time on a quiet deployment, and it is **not a
promise**: when the host starts a fresh instance, that browser is back to the
opening sample sheet.

For one person demonstrating the engine, that is usually fine. For anything
shared, give it a key/value store.

### Making the state durable

**Storage → Create → Upstash Redis** (Vercel's marketplace, free tier),
connected to the project. It sets `KV_REST_API_URL` and `KV_REST_API_TOKEN`
by itself; the app finds them and uses them. Nothing to install — it is plain
HTTP, written in `rfc/kv.py`.

### Is it connected? Ask the deployment

`https://<your-project>.vercel.app/health.json` answers without signing in:

```json
{"ok": true, "serverless": true, "accounts": "shared store",
 "sessions": "redis", "film": true}
```

`"accounts": "shared store"` is what you want. **`"this instance only"` is the
state where an account can be created, used, and then not recognised a minute
later** - it was written to a folder belonging to the instance that made it,
and the next request was answered by another one. Connect the store and
redeploy.

The sidebar says the same thing on every screen, under ACCOUNTS.

Vercel lets you choose the prefix a store's variables are given, so the names
are not always `KV_REST_API_*`. Any pair whose names end in `..._REST..._URL`
and `..._REST..._TOKEN` is found. A `REDIS_URL` on its own is not enough: that
is a `redis://` connection string, and this talks to the store over HTTP.

With a store configured:

- every browser's working state lives in it, so any instance can answer any
  request;
- accounts registered on the sign-up page live in it too, instead of
  disappearing with the instance that created them;
- a store that stops answering falls back to the instance's own files rather
  than erroring, so the app bends instead of breaking.

`UPSTASH_REDIS_REST_URL` / `UPSTASH_REDIS_REST_TOKEN` work just as well, as do
`RFC_REDIS_REST_URL` / `RFC_REDIS_REST_TOKEN` for a store you set up yourself.

---

## A host that runs a server instead

The app was built as one long-running process, and that is still the simplest
way to run it: one process, state in memory, nothing to configure.

**Render** — `render.yaml` is in the repository. It installs the requirements,
starts `gunicorn wsgi:app`, generates `RFC_SECRET_KEY` for you and mounts a
1 GB disk at `/var/data` with `RFC_STATE_DIR` pointing at it, so accounts and
preferences survive a redeploy.

**Docker** — the `Dockerfile` does the same. Mount a volume on `/var/lib/rfc`
to keep the accounts:

```bash
docker build -t annual-fee .
docker run -p 8780:8780 -v rfc-state:/var/lib/rfc \
  -e RFC_SECRET_KEY=$(python -c "import secrets;print(secrets.token_hex(32))") \
  annual-fee
```

**Anything with a Procfile** — Railway, Heroku and the like read `Procfile`.

Keep `--workers 1 --threads 8`. Several worker processes each hold their own
copy of the working state, and a browser would see a different one on every
request — unless a key/value store is configured, which fixes that too.

---

## Every setting the app reads

| Variable | Default | What it does |
| --- | --- | --- |
| `RFC_SECRET_KEY` | generated | Signs the session cookie. Set it on any host |
| `RFC_STATE_DIR` | `data/`, or the temp folder | Where accounts, preferences and the signing key are written |
| `RFC_SESSION_BACKEND` | chosen from the host | `memory`, `files` or `redis`, to override the choice |
| `KV_REST_API_URL` + `KV_REST_API_TOKEN` | — | A key/value store for state and accounts |
| `RFC_PORT` | `8780` | The port `python web.py` listens on. Hosts that run a server pass `$PORT` to gunicorn instead |
| `RFC_PUBLIC` | — | `1` when the app is on a public URL: it says so, and refuses any login still on its shipped password |
| `RFC_NO_DEMO_ACCOUNTS` | — | `1` to stop the demo logins being created |
| `RFC_DEMO_URL` | — | Where the home page plays the product demo from, for a copy that does not carry the file |
| `RFC_SERVERLESS` | — | `1` to force the serverless path on a machine, which is how it is tested |

---

## The older Streamlit front end

`app.py` and `ui/` are the first version of this tool. They are not deployed —
`.vercelignore` leaves them out, and `requirements.txt` no longer installs
Streamlit. To run that one locally:

```bash
python -m pip install -r requirements-streamlit.txt
run_app.bat
```
