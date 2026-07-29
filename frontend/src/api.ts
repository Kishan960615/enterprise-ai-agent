import { z } from "zod";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8010/api/v1";

export type Session = {
  accessToken: string;
  refreshToken: string;
  workspaceId: string;
  role: string;
};

const tokenSchema = z.object({
  access_token: z.string(),
  refresh_token: z.string(),
});

const meSchema = z.object({
  id: z.string(),
  display_name: z.string(),
  workspaces: z.array(
    z.object({ id: z.string(), name: z.string(), role: z.string() }),
  ),
});

export async function login(email: string, password: string): Promise<Session> {
  const tokenResponse = await fetch(`${API_URL}/auth/login`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ email, password }),
  });
  if (!tokenResponse.ok)
    throw new Error("Unable to sign in with those credentials.");
  const tokens = tokenSchema.parse(await tokenResponse.json());
  const meResponse = await fetch(`${API_URL}/auth/me`, {
    headers: { Authorization: `Bearer ${tokens.access_token}` },
  });
  if (!meResponse.ok) throw new Error("Unable to load your workspace.");
  const me = meSchema.parse(await meResponse.json());
  const workspace = me.workspaces[0];
  if (!workspace) throw new Error("No workspace membership found.");
  return {
    accessToken: tokens.access_token,
    refreshToken: tokens.refresh_token,
    workspaceId: workspace.id,
    role: workspace.role,
  };
}

export async function api<T>(
  session: Session,
  path: string,
  init?: RequestInit,
): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      "Content-Type": "application/json",
      Authorization: `Bearer ${session.accessToken}`,
      "X-Workspace-ID": session.workspaceId,
      ...init?.headers,
    },
  });
  if (!response.ok) {
    const payload = await response.json().catch(() => null);
    throw new Error(
      payload?.error?.message ?? payload?.detail ?? "Request failed.",
    );
  }
  if (response.status === 204) return undefined as T;
  return response.json() as Promise<T>;
}

export async function download(
  session: Session,
  path: string,
  filename: string,
): Promise<void> {
  const response = await fetch(`${API_URL}${path}`, {
    headers: {
      Authorization: `Bearer ${session.accessToken}`,
      "X-Workspace-ID": session.workspaceId,
    },
  });
  if (!response.ok) throw new Error("Unable to download this file.");
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = filename;
  anchor.click();
  URL.revokeObjectURL(url);
}

export { API_URL };
