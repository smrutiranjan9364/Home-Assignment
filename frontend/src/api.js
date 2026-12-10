export const token = () => sessionStorage.getItem("trackpoint-token");
export function saveToken(value) {
  value
    ? sessionStorage.setItem("trackpoint-token", value)
    : sessionStorage.removeItem("trackpoint-token");
}
export function errorMessage(data) {
  if (typeof data === "string") return data;
  if (Array.isArray(data)) return data.map(errorMessage).join(" ");
  return Object.entries(data || {})
    .map(([k, v]) => `${k === "detail" ? "" : k + ": "}${errorMessage(v)}`)
    .join(" · ");
}
export async function api(path, options = {}) {
  const form = options.body instanceof FormData;
  const response = await fetch(`/api/${path}`, {
    ...options,
    headers: {
      ...(token() ? { Authorization: `Token ${token()}` } : {}),
      ...(!form && options.body ? { "Content-Type": "application/json" } : {}),
      ...options.headers,
    },
    body: options.body && !form ? JSON.stringify(options.body) : options.body,
  });
  if (!response.ok) {
    let data;
    try {
      data = await response.json();
    } catch {
      data = { detail: `Request failed (${response.status})` };
    }
    const error = new Error(errorMessage(data));
    error.status = response.status;
    if (response.status === 401 && !path.startsWith("login"))
      window.dispatchEvent(new Event("session-expired"));
    throw error;
  }
  return response.status === 204 ? null : response.json();
}
export const items = (data) => data?.results || data || [];
export const timeAgo = (value) => {
  if (!value) return "Never seen";
  const seconds = Math.max(
    0,
    Math.floor((Date.now() - new Date(value)) / 1000),
  );
  if (seconds < 60) return "Just now";
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`;
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`;
  return `${Math.floor(seconds / 86400)}d ago`;
};
