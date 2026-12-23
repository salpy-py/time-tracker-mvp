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

interface EditUserDraft {
  full_name: string;
  email: string;
  role: "worker" | "manager" | "admin";
  hourly_rate: string;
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

  // Inline editable project rate buffers (admin only)
  const [projectRates, setProjectRates] = useState<Record<string, string>>({});

  // Inline user editor state (admin only)
  const [editingUserId, setEditingUserId] = useState<string | null>(null);
  const [editDraft, setEditDraft] = useState<EditUserDraft | null>(null);
  const [savingUser, setSavingUser] = useState(false);

  // New project form
  const [projName, setProjName] = useState("");
  const [clientName, setClientName] = useState("");
  const [hourlyRate, setHourlyRate] = useState("45.00");

  // New user form
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<"worker" | "manager" | "admin">("worker");
  const [newUserRate, setNewUserRate] = useState("");

  const isAdmin = me?.role === "admin";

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

      const pMap: Record<string, string> = {};
      for (const p of projectList) {
        pMap[p.id] = parseFloat(p.hourly_rate).toFixed(2);
      }
      setProjectRates(pMap);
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
    const parsedRate = parseFloat(hourlyRate);
    if (Number.isNaN(parsedRate) || parsedRate < 0) {
      setError("Please enter a valid hourly rate (0 or higher).");
      return;
    }
    try {
      const created = await createProject({
        name: projName.trim(),
        client_name: clientName.trim() || null,
        hourly_rate: parsedRate,
      });
      setProjects((prev) => [...prev, created]);
      setProjectRates((prev) => ({
        ...prev,
        [created.id]: parseFloat(created.hourly_rate).toFixed(2),
      }));
      setProjName("");
      setClientName("");
      setNotice(`Project "${created.name}" created.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add project");
    }
  }

  async function handleSaveProjectRate(project: ProjectItem) {
    setError("");
    setNotice("");
    const parsed = parseFloat(projectRates[project.id] ?? "");
    if (Number.isNaN(parsed) || parsed < 0) {
      setError("Please enter a valid project hourly rate (0 or higher).");
      return;
    }
    try {
      const updated = await updateProject(project.id, { hourly_rate: parsed });
      setProjects((prev) => prev.map((p) => (p.id === updated.id ? updated : p)));
      setProjectRates((prev) => ({
        ...prev,
        [updated.id]: parseFloat(updated.hourly_rate).toFixed(2),
      }));
      setNotice(
        `Updated "${updated.name}" rate to $${parseFloat(updated.hourly_rate).toFixed(2)}/hr.`
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update project rate");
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
        setError("Please enter a valid employee payroll rate (0 or higher).");
        return;
      }
      ratePayload = parsed;
    }

    try {
      const created = await createTeamUser({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        role,
        ...(isAdmin && ratePayload !== undefined ? { hourly_rate: ratePayload } : {}),
      });
      setUsers((prev) => [...prev, created]);
      setFullName("");
      setEmail("");
      setPassword("");
      setNewUserRate("");
      setNotice(`Team member "${created.full_name}" (${created.role}) created.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add user");
    }
  }

  function startEditingUser(u: UserProfile) {
    setError("");
    setNotice("");
    setEditingUserId(u.id);
    setEditDraft({
      full_name: u.full_name,
      email: u.email,
      role: u.role,
      hourly_rate: u.hourly_rate !== null ? parseFloat(u.hourly_rate).toFixed(2) : "",
      password: "",
    });
  }

  function cancelEditingUser() {
    setEditingUserId(null);
    setEditDraft(null);
  }

  async function handleSaveUserEdit(userId: string) {
    if (!editDraft) return;
    setError("");
    setNotice("");

    const trimmedRate = editDraft.hourly_rate.trim();
    let parsedRate: number | null = null;
    if (trimmedRate !== "") {
      const num = parseFloat(trimmedRate);
      if (Number.isNaN(num) || num < 0) {
        setError("Enter a valid payroll rate (0 or higher), or leave blank for project default.");
        return;
      }
      parsedRate = num;
    }

    if (editDraft.password.trim() !== "" && editDraft.password.length < 8) {
      setError("New password must be at least 8 characters long.");
      return;
    }

    setSavingUser(true);
    try {
      const updated = await updateTeamUser(userId, {
        full_name: editDraft.full_name.trim(),
        email: editDraft.email.trim(),
        role: editDraft.role,
        hourly_rate: parsedRate,
        ...(editDraft.password.trim() !== "" ? { password: editDraft.password } : {}),
      });
      setUsers((prev) => prev.map((u) => (u.id === updated.id ? updated : u)));
      if (me && updated.id === me.id) {
        setMe(updated);
      }
      cancelEditingUser();
      setNotice(`Updated "${updated.full_name}" (${updated.role}).`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to update team member");
    } finally {
      setSavingUser(false);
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
        cancelEditingUser();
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
          <h1 className="text-2xl font-bold text-slate-900">Team, Projects & Payroll</h1>
          <p className="text-sm text-slate-500">
            Only the CEO/admin can modify team profiles, change roles, delete accounts, or set payroll rates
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
          <div className="grid grid-cols-1 gap-8 lg:grid-cols-2">
            {/* Projects Panel */}
            <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-slate-900">Projects</h2>
                {!isAdmin && (
                  <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 border border-amber-200">
                    Rates: Admin only
                  </span>
                )}
              </div>

              {isAdmin ? (
                <form onSubmit={handleAddProject} className="grid grid-cols-1 gap-3 sm:grid-cols-3">
                  <input
                    type="text"
                    required
                    placeholder="Project name"
                    value={projName}
                    onChange={(e) => setProjName(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <input
                    type="text"
                    placeholder="Client (optional)"
                    value={clientName}
                    onChange={(e) => setClientName(e.target.value)}
                    className="rounded-lg border border-slate-300 px-3 py-2 text-sm"
                  />
                  <div className="flex gap-2">
                    <input
                      type="number"
                      step="0.01"
                      min="0"
                      required
                      placeholder="Rate/hr"
                      value={hourlyRate}
                      onChange={(e) => setHourlyRate(e.target.value)}
                      className="w-24 rounded-lg border border-slate-300 px-3 py-2 text-sm"
                    />
                    <button
                      type="submit"
                      className="flex-1 rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800"
                    >
                      Add
                    </button>
                  </div>
                </form>
              ) : (
                <p className="rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-600">
                  Only the CEO/admin can create projects or modify hourly billing rates.
                </p>
              )}

              <ul className="divide-y divide-slate-100 border-t border-slate-100">
                {projects.map((p) => (
                  <li key={p.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5 text-sm">
                    <div className="min-w-[140px]">
                      <div
                        className={`font-medium ${
                          p.is_active ? "text-slate-900" : "text-slate-400 line-through"
                        }`}
                      >
                        {p.name}
                      </div>
                      <div className="text-xs text-slate-500">
                        {p.client_name ? `${p.client_name} · ` : ""}
                        ${parseFloat(p.hourly_rate).toFixed(2)}/hr
                      </div>
                    </div>

                    <div className="flex items-center gap-2">
                      {isAdmin ? (
                        <>
                          <input
                            type="number"
                            step="0.01"
                            min="0"
                            aria-label={`${p.name} hourly rate`}
                            value={projectRates[p.id] ?? ""}
                            onChange={(e) =>
                              setProjectRates((prev) => ({
                                ...prev,
                                [p.id]: e.target.value,
                              }))
                            }
                            className="w-24 rounded border border-slate-300 px-2 py-1 text-xs"
                          />
                          <button
                            type="button"
                            onClick={() => handleSaveProjectRate(p)}
                            className="rounded bg-indigo-600 px-2.5 py-1 text-xs font-medium text-white hover:bg-indigo-700"
                          >
                            Save Rate
                          </button>
                        </>
                      ) : (
                        <span className="rounded bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-500">
                          Locked
                        </span>
                      )}

                      <button
                        type="button"
                        onClick={() => handleToggleProject(p)}
                        className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        {p.is_active ? "Archive" : "Activate"}
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            </section>

            {/* Team Members & Employee Payroll Panel */}
            <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <div className="flex items-center justify-between">
                <h2 className="text-lg font-semibold text-slate-900">Team Members</h2>
                {!isAdmin && (
                  <span className="rounded-full bg-amber-50 px-2.5 py-0.5 text-xs font-medium text-amber-800 border border-amber-200">
                    Edits: Admin only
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
                      title="Optional employee payroll rate (blank uses project rate)"
                      value={newUserRate}
                      onChange={(e) => setNewUserRate(e.target.value)}
                      className="w-20 rounded-lg border border-slate-300 px-2 py-2 text-sm"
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

                  return (
                    <li key={u.id} className="py-3 text-sm space-y-2">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="min-w-[160px]">
                          <div className="flex items-center gap-2">
                            <span className="font-medium text-slate-900">{u.full_name}</span>
                            <span className="rounded-full bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600">
                              {u.role}
                            </span>
                            {isSelf && (
                              <span className="rounded-full bg-indigo-50 px-2 py-0.5 text-[11px] font-medium text-indigo-700">
                                You
                              </span>
                            )}
                          </div>
                          <div className="text-xs text-slate-500">
                            {u.email} ·{" "}
                            {u.hourly_rate !== null
                              ? `$${parseFloat(u.hourly_rate).toFixed(2)}/hr`
                              : "Project default"}
                          </div>
                        </div>

                        {isAdmin ? (
                          <div className="flex items-center gap-2">
                            <button
                              type="button"
                              onClick={() =>
                                isEditing ? cancelEditingUser() : startEditingUser(u)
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
                        <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 space-y-2.5">
                          <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
                            <input
                              type="text"
                              value={editDraft.full_name}
                              onChange={(e) =>
                                setEditDraft({ ...editDraft, full_name: e.target.value })
                              }
                              placeholder="Full name"
                              className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                            />
                            <input
                              type="email"
                              value={editDraft.email}
                              onChange={(e) =>
                                setEditDraft({ ...editDraft, email: e.target.value })
                              }
                              placeholder="Email address"
                              className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                            />
                            <select
                              value={editDraft.role}
                              onChange={(e) =>
                                setEditDraft({
                                  ...editDraft,
                                  role: e.target.value as "worker" | "manager" | "admin",
                                })
                              }
                              className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                            >
                              <option value="worker">worker</option>
                              <option value="manager">manager</option>
                              <option value="admin">admin</option>
                            </select>
                            <input
                              type="number"
                              step="0.01"
                              min="0"
                              value={editDraft.hourly_rate}
                              onChange={(e) =>
                                setEditDraft({ ...editDraft, hourly_rate: e.target.value })
                              }
                              placeholder="Rate $/hr (blank = project default)"
                              className="rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                            />
                          </div>
                          <div className="flex flex-wrap items-center gap-2">
                            <input
                              type="password"
                              value={editDraft.password}
                              onChange={(e) =>
                                setEditDraft({ ...editDraft, password: e.target.value })
                              }
                              placeholder="New password (optional, min 8 chars)"
                              className="flex-1 rounded border border-slate-300 bg-white px-2.5 py-1.5 text-xs"
                            />
                            <button
                              type="button"
                              disabled={savingUser}
                              onClick={() => handleSaveUserEdit(u.id)}
                              className="rounded bg-indigo-600 px-3 py-1.5 text-xs font-medium text-white hover:bg-indigo-700 disabled:opacity-50"
                            >
                              {savingUser ? "Saving..." : "Save Changes"}
                            </button>
                          </div>
                        </div>
                      )}
                    </li>
                  );
                })}
              </ul>
            </section>
          </div>
        )}
      </main>
    </div>
  );
}