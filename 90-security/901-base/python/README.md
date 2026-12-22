# 901-base (Python)

Standalone **ResilienceBank** mock application on port **`:8910`**. Uses Python
3.12+ standard library only (`ThreadingHTTPServer` + `sqlite3`) — no LaunchDarkly
SDK or extra packages required.

## Run

```bash
cd 90-security/901-base/python
python3 server.py
```

Open [http://127.0.0.1:8910/](http://127.0.0.1:8910/).

Override the port if needed:

```bash
PORT=8911 python3 server.py
```

## Test

```bash
cd 90-security/901-base/python
python3 -m unittest test_app.py -v
```

## Branding

The bank name, icon, and account count come from
[../../bank.json](../../bank.json). Edit it and reload the page.

## Local storage

Synthetic events are stored in `python/data/resiliencebank.db` (git-ignored).
Use the **Reset** button on the dashboard (or `POST /api/reset`) to wipe the
database and restore the baseline offline.
