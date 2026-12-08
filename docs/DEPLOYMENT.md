# Deployment

## Single-server V2

Run the [production setup](../README.md#getting-started) from the repository root. Build React before starting Uvicorn. FastAPI serves `frontend/dist` and same-origin API requests. Keep `NEUROROUTE_V2_LIVE=0` for a public demo. Published evidence, planning, and replay require no Gemini credentials.

For a hosted environment, set `NEUROROUTE_PUBLIC_HOSTS` in the process environment to a comma-separated list of exact hostnames. Set the reverse proxy to preserve the approved public Host header and terminate HTTPS. Keep the backend private behind the proxy. For local live NDJSON testing, keep response buffering disabled. The Uvicorn command disables trust in forwarded client headers.

Verify the hosted homepage, compiled assets, `/api/health`, Route Preview, Recorded Replay, and Benchmark from a signed-out browser before referencing a hosted URL. Fresh hosted installations have no private history. Local production has been verified. Public V2 hosting remains pending.

## Docker

```bash
docker build -t neuroroute-v2 .
docker run --rm -p 127.0.0.1:8000:8000 neuroroute-v2
```

The multi-stage Dockerfile builds the React bundle with Node and packages it with Python and FastAPI. It runs as an unprivileged user and defaults to read-only. The Docker build remains unverified because Docker was unavailable in the release workspace.

## Streamlit fallback

Run `python -m streamlit run app.py` with the project virtual environment. For a Streamlit Community Cloud read-only demo, select `app.py` as the entry point, use Python 3.12, and set the app secrets as follows.

```toml
[neuroroute]
NEUROROUTE_ENABLE_LIVE = false
```

Check that the UI shows read-only mode and that the published CSV downloads. The V1 source checkpoint is preserved at [v1.0-stable](https://github.com/LakshayChakravarti/NeuroRoute/tree/v1.0-stable).
