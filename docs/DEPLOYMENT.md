# Public Sourcewise demo: Netlify UI and Render Python backend

Repository: https://github.com/prateekchaurasia11-lab/sourcewise.
Frontend: https://sourcewise-prateekworks11.netlify.app .

Backend: https://sourcewise-api-9g44.onrender.com . The existing service is managed directly in Render's dashboard, on the free plan in Singapore. `render.yaml` is a template for a new installation; do not apply it to create a duplicate service.

The resume demo uses `SOURCEWISE_PUBLIC=1` and `SOURCEWISE_DEMO=1`: no login or access code is required. Six scan attempts per hour are shared across visitors, and only one scan runs at a time. Visitors can supply their own optional Tavily key for general web discovery; academic-only checks do not require one. No shared paid provider key is supplied by the host.

Setting `SOURCEWISE_DEMO=0` restores the private access-code gate. Its existing token remains in Render and the Git-ignored local `.deployment-secrets.json`; never commit or publish either value.

The frontend is deployed separately from the Python scanner. If SOURCEWISE_API_URL is not configured at build time, it explicitly says backend setup is incomplete and disables scanning. A static deployment by itself is not a working deployed scanner.

## Python backend on Render's free plan

1. Sign in at https://dashboard.render.com/ . Connect GitHub and grant access to the private sourcewise repository.
2. Create a Blueprint from this repository using render.yaml. It declares a free Python web service, installs requirements.txt, starts app.py on PORT/0.0.0.0 and checks /health. Do not choose a paid plan.
3. SOURCEWISE_PUBLIC=1 enables hosted controls. SOURCEWISE_DEMO=1 enables anonymous resume-demo scans. SOURCEWISE_ALLOWED_ORIGINS must include the exact Netlify HTTPS origin. RENDER_EXTERNAL_HOSTNAME supplies the allowed backend hostname. SOURCEWISE_ACCESS_TOKEN is retained for private mode; never commit it or paste it in chat.
4. After the service becomes healthy, copy its https://...onrender.com origin. Set SOURCEWISE_API_URL to that value in Netlify build environment and redeploy the frontend.
5. Open the Netlify site. Public demo mode needs no sign-in or access code. For general web discovery, enter your own Tavily API key; academic routes can be used without a Tavily key, subject to their availability.

If automation is preferred, configure RENDER_API_KEY locally for the deployment agent. Do not put that key in the frontend or repository. No Render account, authorization, API key or payment setup has been created automatically.

## Boundaries and limits

- The laptop's Tavily CLI OAuth credentials are never uploaded. Hosted mode ignores TAVILY_API_KEY for scans and expects the request's own optional Tavily key. Do not configure shared paid academic/provider keys for this preview.
- Hosted scans require exact configured HTTPS origins/hosts. Private mode additionally requires the access code. Six scan attempts per hour are allowed per running backend instance, shared by visitors. This is a preview limit, not a durable distributed rate/spend ledger. Limits reset on restart. The existing one-scan-at-a-time lock and per-scan query/time/size caps remain.
- Render free services sleep after inactivity and may take roughly a minute to wake. Its free tier is intended for previews/hobby use, not a production availability guarantee. No database or persistent disk is created.
- Direct browser-to-backend HTTPS/CORS avoids Netlify's function upload/timeout restrictions. User documents and API/access keys are transmitted to the configured Python host for processing; selected excerpts then go to providers. No document repository is created, but hosting/provider retention remains outside this app's deletion control.
- Netlify publishes only dist built from static plus public deployment configuration. It does not publish project root, Python files, .env files, credentials, .git or evaluation/private. The private benchmark remains ignored by Git and absent from deployments.
- The matching engine files pinned by the held-out settings lock are unchanged by this hosting adapter. Hosted evaluation outcomes have not been run against the private held-out cases.

## Build and checks

`npm run build` builds the Netlify frontend. Set SOURCEWISE_API_URL to an HTTPS backend origin to connect it. No npm dependencies are required.

For a CLI publish, build the connected assets first, then deploy that exact output, including its generated CSP headers:

```powershell
$env:SOURCEWISE_API_URL = 'https://sourcewise-api-9g44.onrender.com'
npm run build
netlify deploy --prod --no-build --dir dist --site cd09bf4e-6b16-4b39-9473-bebe18943a64
```

`python -m unittest discover -s tests -q`

`npm test`

`node tests/test_api_client.mjs`

Local Python startup remains `./Start.ps1` or `python app.py` on http://127.0.0.1:8765 . Public hosting is opt-in; without SOURCEWISE_PUBLIC the server retains local host/origin checks and existing Tavily sign-in behavior.
