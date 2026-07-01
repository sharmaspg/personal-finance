# Deploying personal-financer (Docker)

The app ships as a **single container** that bundles the code and a **seed copy**
of your database and categorization rules. On first boot it copies the seed into
`/app/data`; after that your imports and rule edits live there and are never
overwritten.

> ⚠️ **Persistence:** mount a persistent disk at **`/app/data`**. Without one, the
> container filesystem is ephemeral — new statements and category edits are lost
> when the platform restarts or redeploys the container. The disk holds both the
> SQLite DB (`finance.db`) and your editable config (`config/*.yaml`).

---

## Build

```bash
docker build -t personal-financer:latest .
```

## Run locally

```bash
docker run -d --name personal-financer \
  -p 8501:8501 \
  -v financer_data:/app/data \
  personal-financer:latest
```

Open <http://localhost:8501>. Or use Compose (creates the named volume for you):

```bash
docker compose up -d --build
```

---

## Configuration (environment variables)

| Variable              | Default                  | Purpose                                             |
|-----------------------|--------------------------|-----------------------------------------------------|
| `PORT`                | `8501`                   | Port to listen on. Most PaaS inject this — respect it. |
| `APP_PASSWORD`        | *(unset)*                | If set, the dashboard asks for this password first. |
| `FINANCER_DATA_DIR`   | `/app/data`              | Where the DB lives.                                 |
| `FINANCER_CONFIG_DIR` | `/app/data/config`       | Where editable rules live (on the same volume).     |
| `FINANCER_DB`         | `/app/data/finance.db`   | SQLite file path.                                   |

The image reads `$PORT` at start, so it works on platforms that assign a port
(Cloud Run uses `8080`, others set `$PORT` too).

---

## Access control ("only me")

This app has **no built-in multi-user auth**. Restrict access with **one** of:

1. **Platform access control (recommended):** deploy as a *private* service and
   put it behind the platform's identity layer — e.g. Cloud Run + IAP / "require
   authentication", a Tailscale/WireGuard-only service, or an authenticating
   reverse proxy (Cloudflare Access, oauth2-proxy).
2. **The built-in password gate:** set `APP_PASSWORD=...`. This shows a password
   prompt before anything loads. It's a simple shared secret (no user accounts,
   no rate limiting) — a convenience layer, best combined with option 1 for
   financial data. Set it via the platform's **secret manager**, not plaintext.

---

## Persistent disk per platform

- **Fly.io** — `fly volumes create financer_data --size 1`, then mount it at
  `/app/data` in `fly.toml`.
- **Render** — add a **Disk** mounted at `/app/data`.
- **Railway** — add a **Volume** mounted at `/app/data`.
- **Google Cloud Run** — the local FS is ephemeral. Either mount a volume
  (2nd-gen: GCS FUSE / NFS) at `/app/data`, or migrate storage to a managed DB
  (see below). Also set "require authentication" so only you can reach it.

---

## Updating to a new image version

Because your data + rules live on the volume, redeploying a newer image keeps
them. The baked seed is only used to initialise an **empty** volume, so:

- New app code → just deploy the new image.
- Note: updates to the shipped `banks.yaml` / `sources.yaml` won't overwrite the
  copies already on your volume. To adopt them, edit the files on the volume (or
  delete a file so it re-seeds on next boot).

---

## Backups

The whole state is one folder. Back it up by copying the volume, e.g.:

```bash
docker run --rm -v financer_data:/data -v "$PWD":/backup alpine \
  tar czf /backup/financer-backup.tgz -C /data .
```

---

## Growing beyond one user / SQLite

For heavier use, point storage at Postgres — `financer/db.py` is the only storage
module. The `FINANCER_*` env vars and this container layout are designed to make
that swap isolated.
