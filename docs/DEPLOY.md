# Deploying the live demo

The public demo is the Streamlit dashboard, which includes the **Try it live** tab. It is built from `Dockerfile.deploy`.

The model tabs read the committed results. *Try it live* runs generation, validation, defect planting, perturbation and scoring locally on the server.

The only live model calls are in **Ask the models** (step 3 of *Try it live*, and again under *Stress it*). One click sends the image and the benchmark prompt to Gemini and to Qwen on Groq in parallel. Each answer appears in its own chat window, scored against the ground truth. Judges can then ask follow-up questions.

Without keys the rest of the demo works normally, and the chat windows show "no key".

## API keys

| Variable | Value |
|---|---|
| `GEMINI_API_KEY` | one key, or several separated by commas |
| `GROQ_API_KEY` | one key, or several separated by commas |

With several keys, a key that hits a rate limit (429) is rested for as long as the provider asks, and the next one is used. A key rejected as invalid is dropped. Gemini quota is counted **per Google Cloud project**, so extra Gemini keys add capacity only if they come from different projects.

- **Render:** the service's *Environment* tab. `render.yaml` declares both variables with `sync: false`, so the values are never committed.
- **Docker:** `docker run --env-file .env …`. `.env` is listed in `.dockerignore`, so keys are never baked into the image.
- **Local:** put them in `.env`; the dashboard loads it at start.

Guards for a public link:

| Guard | Default | Override |
|---|---|---|
| Asks per browser session | 12 | (constant in `dashboard/askmodels.py`) |
| Model calls per server per day | 300 | `VS_LIVE_DAILY_CAP` |
| Answer cache (same image + question replays instantly) | `/tmp/vstress_live_cache.jsonl` | `VS_LIVE_CACHE` |
| Gemini model used by the live chat | `gemini-3.5-flash-lite` | `VS_LIVE_GEMINI_MODEL` |

The demo cache is separate from the benchmark cache in `data/cache`, which it never touches.

Speed: the benchmark scored `gemini-3.5-flash`, but free-tier requests for it queue on Google's side for 15–90 s, even for a one-word reply (measured; lowering its thinking level did not help). The live chat therefore uses its Flash-Lite sibling, `gemini-3.5-flash-lite`: 1–9 s per chart question, 6/6 correct on a spot check of six tasks. The chat header says which model is live and which one the benchmark scored. Set `VS_LIVE_GEMINI_MODEL=gemini-3.5-flash` to use the benchmark model live instead. Qwen on Groq answers in about 1 s.

A key whose project has run out of prepaid credits (HTTP 402) is dropped for the run, like an invalid key.

Cost: free-tier keys are enough for judging. On paid tiers one ask (both models) costs roughly $0.01.

## Measured footprint

Measured with `docker run --memory=512m`, the size of the Render free instance:

| | Memory |
|---|---|
| Idle | ~55 MB |
| After repeated sessions (plateau) | ~285 MB |
| 3 judges using *Try it live* at the same time (peak) | ~370 MB |
| Full *Try it live* flow including live model chats | ~150 MB |

Two settings keep memory bounded:

- `MALLOC_ARENA_MAX=2`, set in the Dockerfile;
- `server.disconnectedSessionTTL = 30`, set in `.streamlit/config.toml`.

Other facts about the image:

- about 1.6 GB, mostly the pinned scientific Python stack;
- runs as a non-root user and honours `$PORT`.

## Option A: Render (primary)

1. Push the repository to GitHub.
2. Go to <https://dashboard.render.com>, then **New → Blueprint**, and select the repository.
   - Render reads `render.yaml`: one free web service, built from `Dockerfile.deploy`, with health check `/_stcore/health`.
3. When prompted, enter `GEMINI_API_KEY` and `GROQ_API_KEY` (see *API keys* above).
4. Wait for the first build to finish (about 5–8 minutes).
5. The link is `https://visionstress-XXXX.onrender.com`.

**Keeping it awake.** The free plan sleeps after 15 minutes without traffic, and the first visit after that takes about a minute to wake it.

- Create a free monitor at <https://uptimerobot.com>: an HTTP(s) monitor on `https://<your-app>.onrender.com/_stcore/health`, checked every 5 minutes.
- One always-on service is about 730 hours a month, which fits inside Render's 750 free instance hours.
- For guaranteed uptime during judging, switch the service to the **Starter** plan (about $7/month) and switch back afterwards.

## Option B: Hugging Face Spaces (backup link)

1. Go to <https://huggingface.co/new-space> and choose SDK **Docker**, hardware **CPU basic**.
2. Push this repository to the Space, with the deploy Dockerfile as the Space's `Dockerfile`:
   ```bash
   git clone https://huggingface.co/spaces/<user>/visionstress hf-space
   rsync -a --exclude .git --exclude evidence/harbor_validation/runs ./ hf-space/
   cp Dockerfile.deploy hf-space/Dockerfile
   ```
3. Add this front-matter block at the top of `hf-space/README.md`. Spaces route to `app_port`, and the CMD honours `$PORT`:
   ```yaml
   ---
   title: VisionStress
   sdk: docker
   app_port: 8501
   ---
   ```
4. Run `git add -A && git commit -m "Deploy" && git push` inside `hf-space/`.

Spaces on free hardware sleep after 48 hours without visitors and wake on the next visit.

## Local

```bash
docker build -f Dockerfile.deploy -t visionstress-demo .
docker run --env-file .env -p 8501:8501 visionstress-demo   # http://localhost:8501
# or, without Docker:
streamlit run dashboard/app.py
```

## Updating the demo after the full model evaluation

Run `vstress eval --online && vstress report`, commit `data/cache`, `data/results` and `data/reports`, then push. Render redeploys automatically.

The "Preliminary model results" banner disappears by itself once every planned prompt has a response.
