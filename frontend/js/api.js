// Thin fetch wrapper for the PawTrack JSON API.

export class ApiError extends Error {
  constructor(status, message) {
    super(message);
    this.status = status;
  }
}

function describeError(body, status) {
  if (!body) return `שגיאה (${status})`;
  if (typeof body.detail === "string") return body.detail;
  if (Array.isArray(body.detail) && body.detail.length) {
    // Pydantic validation errors: [{loc, msg}, ...]
    return body.detail.map((d) => `${(d.loc || []).slice(1).join(".")}: ${d.msg}`).join(" · ");
  }
  return `שגיאה (${status})`;
}

async function request(method, path, data) {
  const init = { method, headers: { Accept: "application/json" } };
  if (data !== undefined) {
    init.headers["Content-Type"] = "application/json";
    init.body = JSON.stringify(data);
  }
  const res = await fetch(`/api${path}`, init);
  if (res.status === 204) return null;
  const body = await res.json().catch(() => null);
  if (!res.ok) throw new ApiError(res.status, describeError(body, res.status));
  return body;
}

// Drop empty strings / nulls so optional fields fall back to server defaults.
export function clean(obj) {
  return Object.fromEntries(
    Object.entries(obj).filter(([, v]) => v !== "" && v !== null && v !== undefined),
  );
}

export const api = {
  config: () => request("GET", "/config"),
  dogs: () => request("GET", "/dogs"),
  dog: (id) => request("GET", `/dogs/${id}`),
  createDog: (data) => request("POST", "/dogs", data),
  updateDog: (id, data) => request("PATCH", `/dogs/${id}`, data),
  deleteDog: (id) => request("DELETE", `/dogs/${id}`),

  logWalk: (id, data) => request("POST", `/dogs/${id}/walks`, data),
  logMeal: (id, data) => request("POST", `/dogs/${id}/meals`, data),
  addWeight: (id, data) => request("POST", `/dogs/${id}/weights`, data),
  addHealthRecord: (id, data) => request("POST", `/dogs/${id}/health-records`, data),
  addAppointment: (id, data) => request("POST", `/dogs/${id}/appointments`, data),
  addFeedingSchedule: (id, data) => request("POST", `/dogs/${id}/feeding-schedules`, data),

  updateHealthRecord: (id, data) => request("PATCH", `/health-records/${id}`, data),
  deleteHealthRecord: (id) => request("DELETE", `/health-records/${id}`),
  updateAppointment: (id, data) => request("PATCH", `/appointments/${id}`, data),
  deleteAppointment: (id) => request("DELETE", `/appointments/${id}`),
  deleteFeedingSchedule: (id) => request("DELETE", `/feeding-schedules/${id}`),

  vapidKey: () => request("GET", "/push/vapid-public-key"),
  subscribePush: (sub) => request("POST", "/push/subscribe", sub),
  unsubscribePush: (endpoint) => request("POST", "/push/unsubscribe", { endpoint }),
  runCheck: () => request("POST", "/notifications/check"),
};
