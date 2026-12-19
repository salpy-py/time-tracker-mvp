"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  clearToken,
  createProject,
  createTeamUser,
  fetchMe,
  fetchProjects,
  fetchUsers,
  getToken,
  updateProject,
  type ProjectItem,
  type UserProfile,
} from "@/lib/api";
import Navbar from "@/components/Navbar";

export default function SettingsPage() {
  const router = useRouter();
  const [me, setMe] = useState<UserProfile | null>(null);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  // New project form
  const [projName, setProjName] = useState("");
  const [clientName, setClientName] = useState("");
  const [hourlyRate, setHourlyRate] = useState("45.00");

  // New user form
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("password123");
  const [role, setRole] = useState<"worker" | "manager" | "admin">("worker");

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
        hourly_rate: parseFloat(hourlyRate) || 0,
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
    try {
      const created = await createTeamUser({
        full_name: fullName.trim(),
        email: email.trim(),
        password,
        role,
      });
      setUsers((prev) => [...prev, created]);
      setFullName("");
      setEmail("");
      setNotice(`Team member "${created.full_name}" (${created.role}) created.`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to add user");
    }
  }

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar me={me} />
      <main className="mx-auto max-w-6xl p-6 space-y-8">
        <header className="border-b border-slate-200 pb-4">
          <h1 className="text-2xl font-bold text-slate-900">Team & Project Settings</h1>
          <p className="text-sm text-slate-500">
            Manage billable projects, hourly rates, and team member access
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
              <h2 className="text-lg font-semibold text-slate-900">Projects</h2>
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

              <ul className="divide-y divide-slate-100 border-t border-slate-100">
                {projects.map((p) => (
                  <li key={p.id} className="flex items-center justify-between py-2.5 text-sm">
                    <div>
                      <span
                        className={`font-medium ${
                          p.is_active ? "text-slate-900" : "text-slate-400 line-through"
                        }`}
                      >
                        {p.name}
                      </span>
                      <span className="ml-2 text-xs text-slate-500">
                        {p.client_name ? `${p.client_name} · ` : ""}$
                        {parseFloat(p.hourly_rate).toFixed(2)}/hr
                      </span>
                    </div>
                    <button
                      type="button"
                      onClick={() => handleToggleProject(p)}
                      className="rounded border border-slate-300 px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                    >
                      {p.is_active ? "Archive" : "Activate"}
                    </button>
                  </li>
                ))}
              </ul>
            </section>

            {/* Team Members Panel */}
            <section className="space-y-4 rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
              <h2 className="text-lg font-semibold text-slate-900">Team Members</h2>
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
                  type="text"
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
                    {me?.role === "admin" && <option value="admin">admin</option>}
                  </select>
                  <button
                    type="submit"
                    className="flex-1 rounded-lg bg-slate-900 px-3 py-2 text-sm font-medium text-white hover:bg-slate-800"
                  >
                    Add User
                  </button>
                </div>
              </form>

              <ul className="divide-y divide-slate-100 border-t border-slate-100">
                {users.map((u) => (
                  <li key={u.id} className="flex items-center justify-between py-2.5 text-sm">
                    <div>
                      <div className="font-medium text-slate-900">{u.full_name}</div>
                      <div className="text-xs text-slate-500">{u.email}</div>
                    </div>
                    <span className="rounded-full bg-slate-100 px-2.5 py-0.5 text-xs font-medium text-slate-700">
                      {u.role}
                    </span>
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