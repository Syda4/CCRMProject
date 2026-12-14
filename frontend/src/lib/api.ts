const TOKEN_STORAGE_KEY = "ccrm_access_token";
export const AUTH_EXPIRED_EVENT = "ccrm:unauthorized";

export class ApiError extends Error {
  status: number;
  detail?: unknown;
  constructor(status: number, message: string, detail?: unknown) {
    super(message);
    this.status = status;
    this.detail = detail;
  }
}

export function getStoredToken(): string | null {
  return localStorage.getItem(TOKEN_STORAGE_KEY);
}

export function setStoredToken(token: string | null): void {
  if (token) {
    localStorage.setItem(TOKEN_STORAGE_KEY, token);
  } else {
    localStorage.removeItem(TOKEN_STORAGE_KEY);
  }
}

export async function apiFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredToken();
  const headers = new Headers(init.headers);
  if (token && !headers.has("Authorization")) {
    headers.set("Authorization", `Bearer ${token}`);
  }
  if (!(init.body instanceof FormData) && !(init.body instanceof URLSearchParams) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }

  const response = await fetch(`/api/v1${path}`, { ...init, headers });
  if (response.status === 204) {
    return undefined as T;
  }
  if (!response.ok) {
    if (response.status === 401 && path !== "/auth/login" && getStoredToken()) {
      setStoredToken(null);
      window.dispatchEvent(new CustomEvent(AUTH_EXPIRED_EVENT));
    }
    let message = `Request failed (${response.status})`;
    let rawDetail: unknown;
    try {
      const data = (await response.json()) as { detail?: unknown };
      if (data.detail !== undefined) {
        rawDetail = data.detail;
        if (typeof data.detail === "string") {
          message = data.detail;
        } else if (
          typeof data.detail === "object" &&
          data.detail !== null &&
          "message" in data.detail &&
          typeof (data.detail as { message: unknown }).message === "string"
        ) {
          message = (data.detail as { message: string }).message;
        } else {
          message = JSON.stringify(data.detail);
        }
      }
    } catch {
      // keep fallback message
    }
    throw new ApiError(response.status, message, rawDetail);
  }
  return (await response.json()) as T;
}
