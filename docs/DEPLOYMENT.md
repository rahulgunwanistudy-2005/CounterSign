# Deployment

Supabase runs the database. Render runs the API and worker, and the website on Render or Vercel. Do the steps in order. Nothing here uses a live Stripe key.

## Before you start

Run `make keygen` once. It prints two lines, `COUNTERSIGN_MASTER_SEED` and `COUNTERSIGN_AGENT_KEYS`, ready to paste into Render. Keep them somewhere private. The master seed signs the ledger, so never lose or share it.

## 1. Database (Supabase)

1. Create a project named `countersign`. Save the database password.
2. Open **Connect**, choose **Session pooler**, and copy the URI (port 5432).
3. Put your password in it, with special characters URL-encoded, and add `?sslmode=require`. This is `DATABASE_URL`.

## 2. Stripe (a sandbox)

1. In a Stripe sandbox for a United States account, open **Developers, API keys** and copy the secret key. It starts with `sk_test_`.
2. Open **Connect** in the sandbox and turn it on as a platform.

## 3. API and worker (Render)

1. Choose **New, Blueprint**, pick this repository, and accept `render.yaml`.
2. Fill in the secrets:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | from step 1 |
| `COUNTERSIGN_MASTER_SEED` | from `make keygen` |
| `COUNTERSIGN_AGENT_KEYS` | from `make keygen` |
| `COUNTERSIGN_API_URL` | `https://your-service.onrender.com` |
| `COUNTERSIGN_WEB_URL` | `https://your-site.vercel.app` (fix after step 4 if it changes) |
| `STRIPE_SECRET_KEY` | from step 2 |
| `STRIPE_WEBHOOK_SECRET` | any text starting `whsec_` for now. Step 5 gives the real one |
| `LLM_API_KEY` | optional, see [Language model](#language-model) |
| `RESEND_API_KEY` | optional |

The first start creates the tables and the demo shops.

## 4. Website

On Render: a new web service from this repository with runtime Docker, Dockerfile `infra/web.Dockerfile`, and `NEXT_PUBLIC_API_URL` set to the API address. Render passes it to the build.

On Vercel instead: import the repository, set the root directory to `apps/web`, and add the same variable.

The address is read when the site builds, so redeploy the site if the API address changes. Then set `COUNTERSIGN_WEB_URL` on the API to the site's address.

## 5. Connect Stripe to the API

Run this on your computer. It makes a test account for each demo shop and creates the webhook:

```sh
DATABASE_URL='...' STRIPE_SECRET_KEY='sk_test_...' STRIPE_API_BASE=https://api.stripe.com \
  uv run python -m tools.stripe_bootstrap --webhook https://your-service.onrender.com/webhooks/stripe
```

Copy the printed `STRIPE_WEBHOOK_SECRET` into Render.

## 6. Check it

```sh
curl https://your-service.onrender.com/ready
E2E_BASE_URL=https://your-site.vercel.app NEXT_PUBLIC_API_URL=https://your-service.onrender.com make e2e
uv run python -m tools.demo_sales --api https://your-service.onrender.com
```

Then measure the hosted site: `SITE_URL=... API_URL=... uv run python -m evals lighthouse`.

## 7. Keep it awake through judging

Render's free plan sleeps after 15 quiet minutes and takes about a minute to wake. Two ways to avoid that:

- Free: set the GitHub repository variable `API_URL`. The **Demo upkeep** workflow then calls the API every 10 minutes and makes sample sales daily. GitHub sometimes runs these late.
- Paid: the Starter plan on Render does not sleep. Check the price on the plan page first.

## Language model

Optional. Without one, the fixed path runs and the packet has facts but no drafted story. Any one of these works. Put the key in `LLM_API_KEY` on the API, never on the website.

| Provider | Get a free key | What to set |
| --- | --- | --- |
| Groq (recommended) | [console.groq.com/keys](https://console.groq.com/keys) | `LLM_API_KEY` only. Keys start `gsk_` |
| OpenRouter | [openrouter.ai/settings/keys](https://openrouter.ai/settings/keys) | `LLM_API_KEY` only. Keys start `sk-or-`. Uses free models |
| Google Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `LLM_API_KEY` only. Keys start `AIza` |
| Mistral | [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys) | `LLM_API_KEY` and `COUNTERSIGN_LLM_PROVIDER=mistral` |
| Ollama on your own machine | [ollama.com/download](https://ollama.com/download) | `COUNTERSIGN_LLM_BASE_URL=http://localhost:11434/v1` and `COUNTERSIGN_LLM_FAST_MODEL` set to a model you pulled. No key |
| Any other OpenAI-compatible API | its own site | `LLM_API_KEY`, `COUNTERSIGN_LLM_BASE_URL` and `COUNTERSIGN_LLM_FAST_MODEL` |

`COUNTERSIGN_LLM_FAST_MODEL` and `COUNTERSIGN_LLM_STRONG_MODEL` replace the default models. The strong one writes dispute stories. The service sends at most `COUNTERSIGN_LLM_REQUESTS_PER_MINUTE` calls a minute (8 by default), well under free limits. Groq's free plan allows 1,000 requests a day per model ([limits](https://console.groq.com/docs/rate-limits)). A dispute uses two calls.

If a key cannot be matched to a provider, the API refuses to start and names the setting to add.

## Running the worker alone

Set `COUNTERSIGN_EMBEDDED_WORKER=false` and run the same image with `python -m apps.worker.main`.

## Changing the signing key

Put the old public key (from `/.well-known/countersign-keys.json`) in `COUNTERSIGN_RETIRED_PUBLIC_KEYS`, then set the new seed. Old receipts keep verifying.
