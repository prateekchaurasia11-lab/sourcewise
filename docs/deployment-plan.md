# GitHub + Netlify frontend + Python backend

User authorized repository creation/upload and Netlify deployment, then selected a separate Python backend. Keep repository private and exclude credentials/private benchmark. Render free plan is the proposed backend; no Render credentials are available yet.

1. Prepare Netlify static build with explicit backend URL and a clear disconnected state. Never expose project root, benchmark, Python source or secrets as static assets.
2. Add opt-in hosted mode to existing Python server: bind PORT/0.0.0.0, allow only configured hosts/origins, require a private access code for scans, bound request frequency, disable server-held provider keys by default. Preserve local behavior and pinned matching engine.
3. Test CORS, authentication, rate limits and static build configuration; rerun existing checks.
4. Upload private GitHub repository, deploy static assets to Netlify, and connect the Python backend once authorized Render access is supplied. Free cold starts are a documented limitation.
5. Verify deployed HTTP behavior; if backend access remains unavailable, report the frontend as deployed but scanning incomplete, with concrete setup instructions.
