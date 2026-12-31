# Deploying the Streamlit page (M8)

Do this only after the real-API tests of M2 to M5 pass and the PR chain is merged into `main`.

## Steps (Streamlit Community Cloud)

1. Open share.streamlit.io, sign in with GitHub, choose **Create app**.
2. Repository `siddhantjain603/resume-guard`, branch `main`, main file `frontend/app.py`.
3. In **Advanced settings** choose Python 3.13 and paste the secret below.
4. Deploy and wait for the first build. Dependencies come from `pyproject.toml` and `uv.lock`.

```toml
GROQ_API_KEY = "your key here"
```

Use the key made for this project only. Never put it in the repository.

## Checks after the first deploy

- The page opens without a key error. Without a key it still shows guard and masking only.
- Upload `data/samples` files: a clean resume passes, an injection sample is blocked.
- Upload a file larger than 5 MB: it is refused (`.streamlit/config.toml`).
- Run the parse button more than the per-session limit: it stops cleanly.
- Open the app in a private window to see what a visitor sees.

## Limits to remember

- The Groq free tier is shared by everyone who uses the app. Many visitors can exhaust the
  daily token limit, and the page then reports a model error instead of crashing.
- The app only handles synthetic or consented text. Do not upload a real resume to a public demo.
- Do not run the evaluation scripts from the deployed app. They run locally or in CI.

## Release

After the checks pass: update the README status table (M8 done, live link), then create a
GitHub release `v1.0.0` on `main`.
