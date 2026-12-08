# Streamlit Community Cloud

## Publish a public, read-only demo

1. In your Streamlit Community Cloud workspace, create an app from GitHub and select `LakshayChakravarti/NeuroRoute`, branch `main`, entry point `app.py`.
2. In **Advanced settings**, select Python **3.12** and add the following to **Secrets**.

   ```toml
   [neuroroute]
   NEUROROUTE_ENABLE_LIVE = false
   ```

3. Deploy and open the generated URL. Check that the sidebar says **Read-only mode**, Benchmark shows **12/12 completed prompt pairs**, and the benchmark CSV downloads. Verify the link from a signed-out window before submitting it.

All files needed to display benchmark evidence are in the repository. A fresh deployment has no local execution history for Overview and Analytics. Live inference and benchmarking require an explicit click and are disabled in read-only mode.

## Enable live use for a controlled audience

Use a private app or a controlled demo with a dedicated quota-limited Gemini key. Set `NEUROROUTE_ENABLE_LIVE = true` in the same `[neuroroute]` table and enter your key in the Cloud Secrets editor as `GEMINI_API_KEY`. The optional role IDs and timeout are listed in the [safe template](../.streamlit/secrets.toml.example). Process environment variables and local `.env` values take precedence over the nested Streamlit settings.

Keep `.env` and `.streamlit/secrets.toml` out of Git. The app has no per-visitor quota enforcement. Hosted runtime files can be lost when an instance restarts, while the published evidence is available from GitHub.

After deployment, test one factual prompt if you enabled live use. Then record the verified URL in [SUBMISSION.md](SUBMISSION.md).

[Streamlit deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/deploy) · [Streamlit secrets guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management)
