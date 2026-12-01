# Deploying the signals explorer

The container serves the leadership page and the Excel export. It holds code only: at start-up it
reads the latest model run from `propensity_analytics` and names from `re_data` (read-only), keeps
them in memory, and builds each export in memory for the browser to download. Nothing personal is
written to the image or the disk.

## On the server

1. Copy this repository (code only; no data folders) to the server.
2. `cp .env.example .env` and fill in the two database logins and `EXPLORER_PASSWORD`.
   - Postgres on the same machine as Docker: set `PGHOST=host.docker.internal`.
3. `docker compose up -d --build`
4. Wait for `docker compose logs -f` to print `open http://0.0.0.0:8765` (loading takes a few
   minutes). Then open `http://<server>:8765`; the browser asks for `EXPLORER_USER` / `EXPLORER_PASSWORD`.

## After a new model run

The page loads the run once at start-up. After the v2 notebook writes a new run:
`docker compose restart`.

## Security (DPDP Act 2023)

- The server will not start on a network address without `EXPLORER_PASSWORD`.
- The login is HTTP basic auth: on plain HTTP the password crosses the network readable. Put the
  page behind an HTTPS reverse proxy (or the institute's VPN), and set
  `EXPLORER_PUBLISH=127.0.0.1:8765` so only the proxy can reach it.
- One shared password: everyone who has it can export names. Change it when someone leaves DRF.
- If the scikit-learn or LightGBM version in `requirements-server.txt` differs from the one that ran
  the notebook, the "Inside the model" tab cannot load the saved models. Bump them together.
