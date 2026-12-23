"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  clearToken,
  createProject,
  createTeamUser,
  deleteTeamUser,
  fetchMe,
  fetchProjects,
  fetchUsers,
  getToken,
  updateProject,
  updateTeamUser,
  type ProjectItem,
  type UserProfile,
} from "@/lib/api";
import Navbar from "@/components/Navbar";

interface EditProfileDraft {
  full_name: string;
  email: string;
  password: string;
}

export default function SettingsPage() {
  const router = useRouter();
  const [me, setMe] = useState<UserProfile | null>(null);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // Direct inline Role & Payrate buffers per employee (admin only)
  const [rowRoles, setRowRoles] = useState<Record<string, "worker" | "manager" | "admin">>({});
  const [rowRates, setRowRates] = useState<Record<string, string>>({});
  const [savingRowId, setSavingRowId] = useState<string | null>(null);

  // Secondary inline editor for name/email/password reset (admin only)
  const [editingUserId, setEditingUserId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<EditProfileDraft | null>(null);

  // New project form (work category only — no payrate)
  const [projName, setProjName] = useState("");
  const [clientName, setClientName] = useState("");

  // New user form
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"worker" | "manager" | "admin">("worker");
  const [newUserRate, setNewUserRate] = useState("");

  const isAdmin = me?.role === "admin";

  const syncRowBuffers = (teamUsers: UserProfile[]) => {
    const rolesMap: Record<string, "worker" | "manager" | "admin"> = {};
    const ratesMap: Record<string, string> = {};
    for (const u of teamUsers) {
      rolesMap[u.id] = u.role;
      ratesMap[u.id] = u.hourly_rate !== null ? parseFloat(u.hourly_rate).toFixed(2) : "";
    }
    setRowRoles(rolesMap);
    setRowRates(ratesMap);
  };

  const loadAll = useCallback(async () => {
    setLoading(true);
    try {
      const [profile, teamUsers, projectList] = await Promise.all([
        fetchMe(),
        fetchUsers(),
        fetchProjects(true),
      ]);
      if (profile.role === "worker") {
        router.push("/diary");
        return;
      }
      setMe(profile);
      setUsers(teamUsers);
      setProjects(projectList);
      syncRowBuffers(teamUsers);
    } catch {
      clearToken();
      router.push("/login");
    } finally {
      setLoading(false);
    }
  }, [router]);

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }
    loadAll();
  }, [loadAll, router]);

  async function handleAddProject(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const created = await createProject({
        name: projName.trim(),
        client_name: clientName.trim() || null,
        hourly_rate: 0,
      });
      setProjects((prev) => [...prev, created]);
      setProjName("");
      setClientName("");
      setNotice(`Project "${created.name}" created.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add project");
    }
  }

  async function handleToggleProject(project: ProjectItem) {
    setError("");
    setNotice("");
    try {
      const updated = await updateProject(project.id, { is_active: !project.is_active });
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      setNotice(
        `Project "${updated.name}" marked ${updated.is_active ? "active" : "archived"}.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update project");
    }
  }

  async function handleAddUser(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");

    let ratePayload: number | null | undefined = undefined;
    if (isAdmin && newUserRate.trim() !== "") {
      const parsed = parseFloat(newUserRate);
      if (Number.isNaN(parsed) || parsed < 0) {
        setError("Please enter a valid employee payrate (0 or higher).");
        return;
      }
      ratePayload = parsed;
    }

    try {
      const created = await createTeamUser({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        role: isAdmin ? role : "worker",
        ...(isAdmin && ratePayload !== undefined ? { hourly_rate: ratePayload } : {}),
      });
      const updatedUsers = [...users, created];
      setUsers(updatedUsers);
      setRowRoles((prev) => ({ ...prev, [created.id]: created.role }));
      setRowRates((prev) => ({
        ...prev,
        [created.id]:
          created.hourly_rate !== null ? parseFloat(created.hourly_rate).toFixed(2) : "",
      }));
      setFullName("");
      setEmail("");
      setPassword("");
      setRole("worker");
      setNewUserRate("");
      setNotice(`Team member "${created.full_name}" (${created.role}) created.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add user");
    }
  }

  async function handleSaveRoleAndRate(u: UserProfile) {
    setError("");
    setNotice("");

    const selectedRole = rowRoles[u.id] ?? u.role;
    const rawRate = (rowRates[u.id] ?? "").trim();
    let parsedRate: number | null = null;
    if (rawRate !== "") {
      const num = parseFloat(rawRate);
      if (Number.isNaN(num) || num < 0) {
        setError("Enter a valid payrate (0 or higher), or leave blank to unset.");
        return;
      }
      parsedRate = num;
    }

    setSavingRowId(u.id);
    try {
      const updated = await updateTeamUser(u.id, {
        role: selectedRole,
        hourly_rate: parsedRate,
      });
      setUsers((prev) => prev.map((item) => (item.id === updated.id ? updated : item)));
      setRowRoles((prev) => ({ ...prev, [updated.id]: updated.role }));
      setRowRates((prev) => ({
        ...prev,
        [updated.id]:
          updated.hourly_rate !== null ? parseFloat(updated.hourly_rate).toFixed(2) : "",
      }));
      if (me && updated.id === me.id) {
        setMe(updated);
      }
      const rateMsg =
        updated.hourly_rate !== null
          ? `$${parseFloat(updated.hourly_rate).toFixed(2)}/hr`
          : "$0.00/hr (not set)";
      setNotice(`Saved ${updated.full_name}: role = ${updated.role}, payrate = ${rateMsg}.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save role/payrate");
    } finally {
      setSavingRowId(null);
    }
  }

  function startEditingProfile(u: UserProfile) {
    setError("");
    setNotice("");
    setEditingUserId(u.id);
    setEditDraft({
      full_name: u.full_name,
      email: u.email,
      password: "",
    });
  }

  function cancelEditingProfile() {
    setEditingUserId(null);
    setEditDraft(null);
  }

  async function handleSaveProfileEdit(userId: string) {
    if (!editDraft) return;
    setError("");
    setNotice("");

    if (editDraft.password.trim() !== "" && editDraft.password.length < 8) {
      setError("New password must be at least 8 characters long.");
      return;
    }

    setSavingRowId(userId);
    try {
      const updated = await updateTeamUser(userId, {
        full_name: editDraft.full_name.trim(),
        email: editDraft.email.trim(),
        ...(editDraft.password.trim() !== "" ? { password: editDraft.password } : {}),
      });
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      if (me && updated.id === me.id) {
        setMe(updated);
      }
      cancelEditingProfile();
      setNotice(`Updated profile details for "${updated.full_name}".`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update profile details");
    } finally {
      setSavingRowId(null);
    }
  }

  async function handleDeleteUser(u: UserProfile) {
    setError("");
    setNotice("");
    const confirmed = window.confirm(
      `Delete "${u.full_name}" (${u.email})? This permanently removes their account and tracked segments.`
    );
    if (!confirmed) return;

    try {
      await deleteTeamUser(u.id);
      setUsers((prev) => prev.filter((item) => item.id !== u.id));
      if (editingUserId === u.id) {
        cancelEditingProfile();
      }
      setNotice(`Deleted "${u.full_name}" (${u.email}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to delete team member");
    }
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar me={me} />
      <main className="mx-auto max-w-6xl p-6 space-y-8">
        <header className="border-b border-slate-200 pb-4">
          <h1 className="text-2xl font-bold text-slate-900">Team, Roles & Employee Payroll</h1>
          <p className="text-sm text-slate-500">
            Only admins can change roles (admin / manager / worker) or assign employee payrates. Switching projects never changes an employee&apos;s payrate.
          </p>
        </header>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-4 py-2 text-sm text-rose-700">
            {error}
          </div>
        )}
        {notice && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50 px-4 py-2 text-sm text-emerald-700">
            {notice}
          </div>
        )}

        {loading ? (
          <p className="text-sm text-slate-500">Loading settings...</p>
        ) : (
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-12">
            {/* Team Members, Roles & Exact Payrates (wider panel) */}
            <section className="lg:col-span-8 space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-slate-900">
                  Team Members &amp; Payrates
                </h2>
                {!isAdmin && (
                  <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 border border-amber-200">
                    Roles &amp; Payrates: Admin only
                  </span>
                )}
              </div>

              <form onSubmit={handleAddUser} className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <input
                  type="text"
                  required
                  placeholder="Full name"
                  value={fullName}
                  onChange={(e) => setFullName(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="email"
                  required
                  placeholder="Email address"
                  value={email}
                  onChange={(e) => setEmail(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <input
                  type="password"
                  required
                  minLength={8}
                  placeholder="Initial password (min 8 chars)"
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                />
                <div className="flex gap-2">
                  <select
                    aria-label="New member role"
                    value={role}
                    onChange={(e) =>
                      setRole(e.target.value as "worker" | "manager" | "admin")
                    }
                    className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm"
                  >
                    <option value="worker">worker</option>
                    <option value="manager">manager</option>
                    {isAdmin && <option value="admin">admin</option>}
                  </select>
                  {isAdmin && (
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      placeholder="$/hr"
                      title="Exact employee hourly payrate"
                      value={newUserRate}
                      onChange={(e) => setNewUserRate(e.target.value)}
                      className="w-24 rounded-lg border border-slate-300 px-2 py-2 text-sm"
                    />
                  )}
                  <button
                    type="submit"
                    className="flex-1 rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800"
                  >
                    Add
                  </button>
                </div>
              </form>

              <ul className="divide-y divide-slate-100 border-t border-slate-100">
                {users.map((u) => {
                  const isEditing = editingUserId === u.id && editDraft !== null;
                  const isSelf = me?.id === u.id;
                  const isSaving = savingRowId === u.id;

                  return (
                    <li key={u.id} className="py-3 text-sm space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-3">
                        <div className="min-w-[180px]">
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-slate-900">{u.full_name}</span>
                            <span
                              className={`rounded-full px-2 py-0.5 text-[11px] font-medium ${
                                u.role === "admin"
                                  ? "bg-indigo-100 text-indigo-800"
                                  : u.role === "manager"
                                    ? "bg-amber-100 text-amber-800"
                                    : "bg-slate-100 text-slate-600"
                              }`}
                            >
                              {u.role}
                            </span>
                            {isSelf && (
                              <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-[11px] font-medium text-emerald-700">
                                You
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-slate-500">
                            {u.email} ·{" "}
                            {u.hourly_rate !== null
                              ? `$${parseFloat(u.hourly_rate).toFixed(2)}/hr`
                              : "Payrate not set ($0.00/hr)"}
                          </div>
                        </div>

                        {isAdmin ? (
                          <div className="flex flex-wrap items-center gap-2">
                            <select
                              aria-label={`${u.full_name} role`}
                              value={rowRoles[u.id] ?? u.role}
                              onChange={(e) =>
                                setRowRoles((prev) => ({
                                  ...prev,
                                  [u.id]: e.target.value as "worker" | "manager" | "admin",
                                }))
                              }
                              className="rounded border border-slate-300 bg-white px-2 py-1 text-xs font-medium text-slate-800"
                            >
                              <option value="worker">worker</option>
                              <option value="manager">manager</option>
                              <option value="admin">admin</option>
                            </select>

                            <div className="flex items-center rounded border border-slate-300 bg-white px-2 py-1">
                              <span className="text-xs text-slate-400 mr-1">$</span>
                              <input
                                type="number"
                                step="0.01"
                                min="0"
                                placeholder="0.00"
                                aria-label={`${u.full_name} payrate`}
                                value={rowRates[u.id] ?? ""}
                                onChange={(e) =>
                                  setRowRates((prev) => ({
                                    ...prev,
                                    [u.id]: e.target.value,
                                  }))
                                }
                                className="w-16 text-xs outline-none"
                              />
                              <span className="text-[11px] text-slate-400">/hr</span>
                            </div>

                            <button
                              type="button"
                              disabled={isSaving}
                              onClick={() => handleSaveRoleAndRate(u)}
                              className="rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                            >
                              {isSaving ? "Saving..." : "Save"}
                            </button>

                            <button
                              type="button"
                              onClick={() =>
                                isEditing ? cancelEditingProfile() : startEditingProfile(u)
                              }
                              className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                            >
                              {isEditing ? "Cancel" : "Edit"}
                            </button>

                            <button
                              type="button"
                              disabled={isSelf}
                              title={
                                isSelf
                                  ? "You cannot delete your own signed-in account"
                                  : `Delete ${u.full_name}`
                              }
                              onClick={() => handleDeleteUser(u)}
                              className="rounded border border-rose-200 bg-rose-50 px-2.5 py-1 text-xs font-medium text-rose-700 hover:bg-rose-100 disabled:cursor-not-allowed disabled:opacity-40"
                            >
                              Delete
                            </button>
                          </div>
                        ) : (
                          <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500">
                            Admin only
                          </span>
                        )}
                      </div>

                      {isAdmin && isEditing && editDraft && (
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 flex flex-wrap items-center gap-2">
                          <input
                            type="text"
                            value={editDraft.full_name}
                            onChange={(e) =>
                              setEditDraft({ ...editDraft, full_name: e.target.value })
                            }
                            placeholder="Full name"
                            className="flex-1 min-w-[140px] rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                          />
                          <input
                            type="email"
                            value={editDraft.email}
                            onChange={(e) =>
                              setEditDraft({ ...editDraft, email: e.target.value })
                            }
                            placeholder="Email address"
                            className="flex-1 min-w-[160px] rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                          />
                          <input
                            type="password"
                            value={editDraft.password}
                            onChange={(e) =>
                              setEditDraft({ ...editDraft, password: e.target.value })
                            }
                            placeholder="New password (optional, min 8 chars)"
                            className="flex-1 min-w-[170px] rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                          />
                          <button
                            type="button"
                            disabled={isSaving}
                            onClick={() => handleSaveProfileEdit(u.id)}
                            className="rounded bg-slate-900 px-3 py-1.5 text-xs font-medium text-white hover:bg-slate-800 disabled:opacity-50"
                          >
                            Update Details
                          </button>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>

            {/* Projects Panel (Work Categories Only — No Payrates) */}
            <section className="lg:col-span-4 space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div>
                <h2 className="text-lg font-semibold text-slate-900">Projects</h2>
                <p className="text-xs text-slate-500 mt-0.5">
                  Work categories only — projects do not set or alter employee payrates.
                </p>
              </div>

              {isAdmin ? (
                <form onSubmit={handleAddProject} className="space-y-2.5">
                  <input
                    type="text"
                    required
                    placeholder="Project name"
                    value={projName}
                    onChange={(e) => setProjName(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <div className="flex gap-2">
                    <input
                      type="text"
                      placeholder="Client (optional)"
                      value={clientName}
                      onChange={(e) => setClientName(e.target.value)}
                      className="flex-1 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <button
                      type="submit"
                      className="rounded-lg bg-slate-900 px-4 py-2 text-sm font-medium text-white hover:bg-slate-800"
                    >
                      Add
                    </button>
                  </div>
                </form>
              ) : (
                <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  Only admins can create new projects.
                </p>
              )}

              <ul className="divide-y divide-slate-100 border-t border-slate-100">
                {projects.map((p) => (
                  <li key={p.id} className="flex items-center justify-between gap-2 py-2.5 text-sm">
                    <div className="min-w-0">
                      <div
                        className={`font-medium truncate ${
                          p.is_active ? "text-slate-900" : "text-slate-400 line-through"
                        }`}
                      >
                        {p.name}
                      </div>
                      {p.client_name && (
                        <div className="text-xs text-slate-500 truncate">{p.client_name}</div>
                      )}
                    </div>

                    <button
                      type="button"
                      onClick={() => handleToggleProject(p)}
                      className="shrink-0 rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {p.is_active ? "Archive" : "Activate"}
                    </button>
                  </li>
                ))}
              </ul>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}