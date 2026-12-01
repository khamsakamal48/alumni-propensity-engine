# Deploying the signals explorer

The container serves the leadership page and the Excel export. It holds code only: at start-up it
reads the latest model run from `propensity_analytics` and names from `re_data` (read-only), keeps
them in memory, and builds each export in memory for the browser to download. Nothing personal is
written to the image or the disk.

## On the server

1. Copy this repository (code only; no data folders) to the server.
2. `cp .env.example .env` and fill in the two database logins.
   - Postgres on the same machine as Docker: set `PGHOST=host.docker.internal`.
3. `docker compose up -d --build`
4. Wait for `docker compose logs -f` to print `open http://0.0.0.0:8765` (loading takes a few
   minutes). Then open `http://<server>:8765`, or the nginx path (for example `/propensity-scoring/`).

## After a new model run

The page loads the run once at start-up. After the v2 notebook writes a new run:
`docker compose restart`.

## Security (DPDP Act 2023)

- There is no login (decided Dec 1: intranet only, few users). Anyone who can reach the page can
  see names and export them. Keep it off the internet, and set `EXPLORER_PUBLISH=127.0.0.1:8765` so
  only the nginx proxy can reach the container.
- Behind nginx at a sub-path, the location needs the trailing slash: `location /propensity-scoring/`
  with `proxy_pass http://127.0.0.1:8765/;`. The page uses relative URLs, so any sub-path works.
  Add `proxy_read_timeout 300s;` there too: a large Excel export takes longer than nginx's 60 s
  default, and nginx then drops the request (the container logs `BrokenPipeError`).
- If the scikit-learn or LightGBM version in `requirements-server.txt` differs from the one that ran
  the notebook, the "Inside the model" tab cannot load the saved models. Bump them together.
