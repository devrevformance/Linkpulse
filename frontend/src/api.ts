export type Link = { id: number; code: string; url: string; created_at: string };
export type Analytics = {
  total_clicks: number;
  per_link: Record<string, number>;
  daily: { date: string; count: number }[];
  recent: { code: string; browser: string; timestamp: string }[];
};
export type Auth = { access_token: string; email: string };
export type Health = { status: string; services: Record<string, string> };

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

export async function api<T>(path: string, token?: string, init?: RequestInit): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body) headers.set('Content-Type', 'application/json');
  if (token) headers.set('Authorization', 'Bearer ' + token);
  const response = await fetch('/api' + path, { ...init, headers });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data.detail;
    const message = typeof detail === 'string'
      ? detail : Array.isArray(detail) ? detail.map((item: {msg: string}) => item.msg).join('; ')
      : 'Something went wrong. Please try again.';
    throw new ApiError(response.status, message);
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export const shortUrl = (code: string) => location.origin + '/r/' + encodeURIComponent(code);
