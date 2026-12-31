# Deployment

Supabase runs the database. Render runs the API (with the job worker inside it) and the website. Nothing here uses a live Razorpay key, and every step after the database is optional: with no Razorpay keys the built-in simulator runs, and with no model key the fixed rules run.

Render deploys the repository's default branch. Merge this work into it before step 4.

## Before you start

Run `make keygen` once. It prints `COUNTERSIGN_MASTER_SEED` and `COUNTERSIGN_AGENT_KEYS`, ready to paste into Render. Keep them private. The master seed signs the ledger, so never lose or share it.

## 1. Database (Supabase)

1. Create a project named `countersign`. Save the database password.
2. Open **Connect**, choose **Session pooler**, and copy the URI (port 5432).
3. Put your password in it, with special characters URL-encoded, and add `?sslmode=require`. This is `DATABASE_URL`.

A role of its own is safer than `postgres`. As `postgres` in the SQL editor:

```sql
create role countersign_app with login password 'a-long-random-password' connection limit 20;
grant create, connect on database postgres to countersign_app;
```

Through the session pooler its user name is `countersign_app.<project-ref>`. It needs no rights on `public`: the migrations create the `countersign` schema and keep their version table there.

## 2. Razorpay test mode (optional)

Skip this to run on the simulator. Every page will then say "Razorpay simulator".

1. Sign in to the Razorpay Dashboard and switch to **Test Mode**.
2. **Account and Settings, API Keys**: generate a key. Copy the key id (`rzp_test_...`) and the secret. Live keys are refused at startup.
3. **Account and Settings, Webhooks**: add `https://your-api.onrender.com/webhooks/razorpay` with a secret of your choice and the events `payment.captured`, `order.paid`, `refund.processed` and `refund.failed`.
4. Route, if your account has it: **Route, Linked Accounts**, create a test linked account and copy its id (`acc_...`). Demo creators marked for Route then get their 90% as a transfer on hold. Without it, the hold lives in CounterSign's ledger.

## 3. Language model (optional)

Without one, the fixed rules and a template run and nothing is lost. A report makes at most three calls: the note reader, the listing reader's proposals, and the writer. Put the key on the API, never on the website.

| Provider | Get a free key | What to set |
| --- | --- | --- |
| Groq (recommended) | [console.groq.com/keys](https://console.groq.com/keys) | `LLM_API_KEY` only. Keys start `gsk_` |
| OpenRouter | [openrouter.ai/settings/keys](https://openrouter.ai/settings/keys) | `LLM_API_KEY` only. Keys start `sk-or-` |
| Google Gemini | [aistudio.google.com/apikey](https://aistudio.google.com/apikey) | `LLM_API_KEY` only. Keys start `AIza` |
| Mistral | [console.mistral.ai/api-keys](https://console.mistral.ai/api-keys) | `LLM_API_KEY` and `COUNTERSIGN_LLM_PROVIDER=mistral` |
| Ollama on your own machine | [ollama.com/download](https://ollama.com/download) | `COUNTERSIGN_LLM_BASE_URL=http://localhost:11434/v1` and `COUNTERSIGN_LLM_FAST_MODEL` |
| Any other OpenAI-compatible API | its own site | `LLM_API_KEY`, `COUNTERSIGN_LLM_BASE_URL` and `COUNTERSIGN_LLM_FAST_MODEL` |

`COUNTERSIGN_LLM_FAST_MODEL` and `COUNTERSIGN_LLM_STRONG_MODEL` replace the default models; the strong one writes explanations. The service sends at most `COUNTERSIGN_LLM_REQUESTS_PER_MINUTE` calls a minute (20 by default). If a key cannot be matched to a provider, the API refuses to start and names the setting to add.

## 4. API (Render)

1. Choose **New, Blueprint**, pick this repository, and accept `render.yaml`.
2. Fill in the secrets:

| Name | Value |
| --- | --- |
| `DATABASE_URL` | from step 1 |
| `COUNTERSIGN_MASTER_SEED` | from `make keygen` |
| `COUNTERSIGN_AGENT_KEYS` | from `make keygen` |
| `COUNTERSIGN_API_URL` | `https://your-api.onrender.com` |
| `COUNTERSIGN_WEB_URL` | `https://your-site.onrender.com` (fix after step 5 if it changes) |
| `RAZORPAY_KEY_ID`, `RAZORPAY_KEY_SECRET`, `RAZORPAY_WEBHOOK_SECRET` | from step 2, or leave empty for the simulator |
| `RAZORPAY_LINKED_ACCOUNT` | from step 2, or leave empty |
| `LLM_API_KEY` | from step 3, or leave empty |

The first start runs the migrations, seeds the four demo stores, and makes a few real purchases and reports so the console has cases. The worker runs inside the API (`COUNTERSIGN_EMBEDDED_WORKER=true`), which the simulator needs.

## 5. Website (Render)

A new web service from this repository with runtime Docker, Dockerfile `infra/web.Dockerfile`, and the build variable `NEXT_PUBLIC_API_URL` set to the API address. The address is read when the site builds, so redeploy the site if the API address changes. Then set `COUNTERSIGN_WEB_URL` on the API to the site's address.

## 6. Check it

```bash
curl https://your-api.onrender.com/ready
```

```bash
E2E_BASE_URL=https://your-site.onrender.com NEXT_PUBLIC_API_URL=https://your-api.onrender.com make e2e
```

Then open the site, buy the 50 template pack, report it, and check the receipt.

## 7. Keep it awake through judging

Render's free plan sleeps after 15 quiet minutes and takes about a minute to wake. Set the GitHub repository variable `API_URL` and the **Demo upkeep** workflow calls `/ready` every 10 minutes. GitHub sometimes runs these late. The simulator saves its state in Postgres, so waking from sleep loses nothing.

## Running the worker alone

Only with real Razorpay keys (the simulator must share the worker's process). Set `COUNTERSIGN_EMBEDDED_WORKER=false` and run the same image with `python -m apps.worker.main`.

## Changing the signing key

Put the old public key (from `/.well-known/countersign-keys.json`) in `COUNTERSIGN_RETIRED_PUBLIC_KEYS`, then set the new seed. Old receipts keep verifying.
