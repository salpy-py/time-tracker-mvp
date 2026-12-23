export async function updateTeamUser(
  userId: string,
  payload: Partial<{
    full_name: string;
    email: string;
    role: "worker" | "manager" | "admin";
    timezone: string;
    hourly_rate: number | null;
    password: string;
  }>
): Promise<UserProfile> {
  const res = await fetch(`${API_BASE}/api/v1/users/${userId}`, {
    method: "PATCH",
    headers: authHeaders(true),
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to update team member");
  }
  return res.json();
}

export async function deleteTeamUser(userId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/api/v1/users/${userId}`, {
    method: "DELETE",
    headers: authHeaders(),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({}));
    throw new Error(err.detail || "Failed to delete team member");
  }
}