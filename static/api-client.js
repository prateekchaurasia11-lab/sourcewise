let deployment;
const isLoopback = () =>
  ["localhost", "127.0.0.1", "[::1]", "::1"].includes(
    globalThis.location?.hostname,
  );

export async function deploymentConfig() {
  if (!deployment) {
    deployment = fetch("/deployment.json", { cache: "no-store" }).then(
      async (response) => {
        if (!response.ok) {
          if (isLoopback()) return { hosted: false, backend: "" };
          throw new Error(
            "Deployment configuration is missing. Uploads are disabled.",
          );
        }
        const config = await response.json();
        if (
          typeof config.hosted !== "boolean" ||
          typeof config.backend !== "string" ||
          (!config.hosted && !isLoopback())
        ) {
          throw new Error(
            "Deployment configuration is invalid. Uploads are disabled.",
          );
        }
        if (
          config.backend &&
          (new URL(config.backend).protocol !== "https:" ||
            new URL(config.backend).origin !== config.backend)
        ) {
          throw new Error("Backend configuration must be an HTTPS origin.");
        }
        return config;
      },
    );
  }
  return deployment;
}

export async function backendConfig() {
  const response = await apiRequest("/api/config");
  if (!response.ok)
    throw new Error("Python backend is unavailable. Uploads are disabled.");
  const config = await response.json();
  if (
    typeof config.auth_required !== "boolean" ||
    typeof config.key_configured !== "boolean"
  ) {
    throw new Error(
      "Python backend returned invalid configuration. Uploads are disabled.",
    );
  }
  return config;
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
