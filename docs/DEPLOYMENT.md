# Deployment

## Single-server V2

Run the [production setup](../README.md#getting-started) from the repository root. Build React before starting Uvicorn. FastAPI serves `frontend/dist` and same-origin API requests. Keep `NEUROROUTE_V2_LIVE=0` for a public demo. Published evidence, planning, and replay require no Gemini credentials.

For a hosted environment, set `NEUROROUTE_PUBLIC_HOSTS` in the process environment to a comma-separated list of exact hostnames. Set the reverse proxy to preserve the approved public Host header and terminate HTTPS. Keep the backend private behind the proxy. For local live NDJSON testing, keep response buffering disabled. The Uvicorn command disables trust in forwarded client headers.

Verify the hosted homepage, compiled assets, `/api/health`, Route Preview, Recorded Replay, and Benchmark from a signed-out browser before referencing a hosted URL. Fresh hosted installations have no private history.

### Opt in to the hosted live demo on Render

Set these runtime environment variables and redeploy the latest `main`.

```text
NEUROROUTE_PUBLIC_HOSTS=neuroroute-wea1.onrender.com
NEUROROUTE_V2_LIVE=1
NEUROROUTE_HOSTED_LIVE=1
NEUROROUTE_ENABLE_LIVE=true
GEMINI_API_KEY=<set privately in Render>
```

Check that `/api/system` returns `live_enabled: true`. Live requests must send the matching HTTPS Origin. The hosted endpoints share a rolling limit of 10 requests per hour per process, in addition to existing concurrency and model-call limits. Use one worker and one instance for this budget. It resets on process restart. Hosted prompts are excluded from local metrics files. The HTTPS Origin check protects browser traffic. It does not authenticate callers, so use a quota-limited Gemini key for the public demo.

With no model overrides, the provider discovers role IDs automatically. The previously verified role IDs were `gemini-3.5-flash-lite` for `GEMINI_FAST_MODEL`, `gemini-3-flash-preview` for `GEMINI_ADVANCED_MODEL`, and `gemini-3.1-flash-lite` for `GEMINI_VERIFIER_MODEL`. Set these optional overrides if those IDs are available to the Render key and you want to use the verified routing configuration.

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
