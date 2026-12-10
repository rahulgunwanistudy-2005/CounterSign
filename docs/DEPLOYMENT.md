# Deployment

Supabase runs the database. Render runs the API and worker, and the website on Render or Vercel. Do the steps in order. Nothing here uses a live Stripe key.

## Before you start

Make these once and keep them somewhere private:

```sh
make keygen          # master seed: signs the ledger, so never lose or share it
openssl rand -hex 24 # agent key
```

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
| `COUNTERSIGN_AGENT_KEYS` | `{"your-agent-key":"Countersign demo shopper"}` |
| `COUNTERSIGN_API_URL` | `https://your-service.onrender.com` |
| `COUNTERSIGN_WEB_URL` | `https://your-site.vercel.app` (fix after step 4 if it changes) |
| `STRIPE_SECRET_KEY` | from step 2 |
| `STRIPE_WEBHOOK_SECRET` | any text starting `whsec_` for now. Step 5 gives the real one |
| `GEMINI_API_KEY` | from Google AI Studio |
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

## Running the worker alone

Set `COUNTERSIGN_EMBEDDED_WORKER=false` and run the same image with `python -m apps.worker.main`.

## Changing the signing key

Put the old public key (from `/.well-known/countersign-keys.json`) in `COUNTERSIGN_RETIRED_PUBLIC_KEYS`, then set the new seed. Old receipts keep verifying.
