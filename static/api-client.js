let deployment;

export async function deploymentConfig() {
  if (!deployment) {
    deployment = fetch("/deployment.json", { cache: "no-store" })
      .then(async (response) =>
        response.ok ? response.json() : { hosted: false, backend: "" },
      )
      .catch(() => ({ hosted: false, backend: "" }));
  }
  return deployment;
}

export async function apiRequest(path, options = {}) {
  const config = await deploymentConfig();
  if (config.hosted && !config.backend) {
    throw new Error(
      "Python backend is not connected yet. Deployment setup is incomplete.",
    );
  }
  const headers = new Headers(options.headers || {});
  const accessCode = document.getElementById("access-code")?.value.trim();
  if (accessCode) headers.set("Authorization", `Bearer ${accessCode}`);
  return fetch(`${config.backend || ""}${path}`, { ...options, headers });
}
