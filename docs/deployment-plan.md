# GitHub + Netlify frontend + Python backend

User authorized repository creation/upload and Netlify deployment, then selected a separate Python backend. Keep repository private and exclude credentials/private benchmark. Sourcewise is now deployed directly to Render's free plan in the confirmed workspace, with the Netlify build configured to use its HTTPS origin.

Backend: https://sourcewise-api-9g44.onrender.com . Service `srv-dcd8mj3m8hqs7386dhj0`, initial live deploy `dep-dcd8mjrm8hqs7386djrg`, source commit `0b274f9e49875e899a373872f76bed64598d84a2`. Health/config requests succeeded with exact Netlify CORS; an unauthenticated scan returned 401. An authenticated streaming smoke test using the public Scramjet tuning fixture returned progress and a final result matching 18/18 words. This smoke check is not a held-out accuracy evaluation.

1. Prepare Netlify static build with explicit backend URL and a clear disconnected state. Never expose project root, benchmark, Python source or secrets as static assets.
2. Add opt-in hosted mode to existing Python server: bind PORT/0.0.0.0, allow only configured hosts/origins, require a private access code for scans, bound request frequency, disable server-held provider keys by default. Preserve local behavior and pinned matching engine.
3. Test CORS, authentication, rate limits and static build configuration; rerun existing checks.
4. Upload private GitHub repository, deploy static assets to Netlify, and connect the Python backend once authorized Render access is supplied. Free cold starts are a documented limitation.
5. Verify deployed HTTP behavior; if backend access remains unavailable, report the frontend as deployed but scanning incomplete, with concrete setup instructions.
