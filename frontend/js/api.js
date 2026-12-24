let token;
async function api(path, method = "GET", data, extra = {}) {
  const headers = { "Content-Type": "application/json", ...extra };
  if (method !== "GET") {
    if (!token) token = (await api("/auth/csrf")).csrf_token;
    headers["X-CSRF-Token"] = token;
  }
  let response;
  try {
    response = await fetch("/api" + path, {
      method,
      headers,
      credentials: "same-origin",
      body: JSON.stringify(data),
    });
  } catch {
    throw Error("Network unavailable");
  }
  const payload = await response
    .json()
    .catch(() => ({ message: "Service unavailable" }));
  if (!response.ok) {
    if (response.status === 401 || response.status === 403) token = null;
    if (response.status === 401 && path !== "/auth/login") {
      user = null;
      orders = [];
      favorites = [];
      recent = [];
      cart = { items: [] };
      location.hash = "login";
    }
    if (
      response.status === 403 &&
      payload.message === "Invalid or missing CSRF token"
    ) {
      // Do not replay a write after a possible account change in a different tab.
      await sessionState();
      await render();
    }
    throw Error(payload.message || "Service unavailable");
  }
  if (path === "/auth/logout" || path === "/users/password") token = null;
  if (payload.data?.csrf_token) token = payload.data.csrf_token;
  return payload.data;
}
