"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  clearToken,
  downloadCsv,
  fetchMe,
  fetchProjects,
  fetchReportSummary,
  fetchUsers,
  getToken,
  type ProjectItem,
  type ReportSummaryRow,
  type UserProfile,
} from "@/lib/api";
import Navbar from "@/components/Navbar";

function formatHours(totalMinutes: number): string {
  const hrs = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;
  return `${hrs}h ${mins}m`;
}

function defaultWeekStart(): string {
  const d = new Date();
  d.setUTCDate(d.getUTCDate() - 6);
  return d.toISOString().slice(0, 10);
}

export default function ReportsPage() {
  const router = useRouter();
  const [startDate, setStartDate] = useState(defaultWeekStart);
  const [endDate, setEndDate] = useState(() => new Date().toISOString().slice(0, 10));
  const [me, setMe] = useState<UserProfile | null>(null);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<string>("");
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");

  const [rows, setRows] = useState<ReportSummaryRow[]>([]);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    if (!getToken()) {
      router.push("/login");
      return;
    }

    async function initMeta() {
      try {
        const [profile, teamUsers, projectList] = await Promise.all([
          fetchMe(),
          fetchUsers(),
          fetchProjects(true),
        ]);
        setMe(profile);
        setUsers(teamUsers);
        setProjects(projectList);
        if (profile.role === "worker") {
          setSelectedUserId(profile.id);
        }
      } catch {
        clearToken();
        router.push("/login");
      }
    }

    initMeta();
  }, [router]);

  const loadSummary = useCallback(async () => {
    if (!me) return;
    setLoading(true);
    try {
      const data = await fetchReportSummary(
        startDate,
        endDate,
        selectedUserId || undefined,
        selectedProjectId || undefined
      );
      setRows(data);
    } catch {
      router.push("/login");
    } finally {
      setLoading(false);
    }
  }, [me, startDate, endDate, selectedUserId, selectedProjectId, router]);

  useEffect(() => {
    loadSummary();
  }, [loadSummary]);

  const isManagerOrAdmin = me?.role === "manager" || me?.role === "admin";
  const totalLoggedMinutes = rows.reduce((acc, r) => acc + r.logged_minutes, 0);
  const totalActiveMinutes = rows.reduce((acc, r) => acc + r.active_minutes, 0);
  const avgActivity =
    totalLoggedMinutes > 0
      ? Math.round((totalActiveMinutes / totalLoggedMinutes) * 100)
      : 0;
  const totalBillable = rows.reduce(
    (acc, r) => acc + parseFloat(r.billable_amount || "0"),
    0
  );

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar me={me} />
      <main className="mx-auto max-w-6xl p-6 space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Weekly & Billable Reports</h1>
            <p className="text-sm text-slate-500">
              Hours, activity levels, and earnings based strictly on each employee's admin-assigned payrate
            </p>
          </div>

          <div className="flex flex-wrap items-center gap-3">
            {isManagerOrAdmin && users.length > 0 && (
              <select
                aria-label="Team Member"
                value={selectedUserId}
                onChange={(e) => setSelectedUserId(e.target.value)}
                className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm font-medium text-slate-800"
              >
                <option value="">All Team Members</option>
                {users.map((u) => (
                  <option key={u.id} value={u.id}>
                    {u.full_name} ({u.role})
                  </option>
                ))}
              </select>
            )}

            <select
              aria-label="Project Filter"
              value={selectedProjectId}
              onChange={(e) => setSelectedProjectId(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm text-slate-800"
            >
              <option value="">All Projects</option>
              {projects.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>

            <input
              type="date"
              aria-label="Start Date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
            />
            <span className="text-xs text-slate-400">to</span>
            <input
              type="date"
              aria-label="End Date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
            />

            <button
              type="button"
              onClick={() =>
                downloadCsv(
                  startDate,
                  endDate,
                  selectedUserId || undefined,
                  selectedProjectId || undefined
                )
              }
              className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700"
            >
              Export CSV
            </button>
          </div>
        </header>

        {/* KPI Cards */}
        <section className="grid grid-cols-1 gap-4 sm:grid-cols-3">
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Total Logged Time
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              {formatHours(totalLoggedMinutes)}
            </p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Average Activity
            </p>
            <p className="mt-1 text-2xl font-bold text-emerald-700">{avgActivity}%</p>
          </div>
          <div className="rounded-xl border border-slate-200 bg-white p-4 shadow-sm">
            <p className="text-xs font-medium uppercase tracking-wide text-slate-500">
              Estimated Billable
            </p>
            <p className="mt-1 text-2xl font-bold text-slate-900">
              ${totalBillable.toFixed(2)}
            </p>
          </div>
        </section>

        {/* Breakdown Table */}
        {loading ? (
          <p className="text-sm text-slate-500">Loading report summary...</p>
        ) : rows.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
            No logged blocks found between {startDate} and {endDate}.
          </div>
        ) : (
          <div className="overflow-x-auto rounded-xl border border-slate-200 bg-white shadow-sm">
            <table className="w-full text-left text-sm">
              <thead className="border-b border-slate-200 bg-slate-50 text-xs font-semibold uppercase text-slate-600">
                <tr>
                  <th className="px-4 py-3">Team Member</th>
                  <th className="px-4 py-3">Project</th>
                  <th className="px-4 py-3 text-right">Blocks</th>
                  <th className="px-4 py-3 text-right">Logged Time</th>
                  <th className="px-4 py-3 text-right">Activity</th>
                  <th className="px-4 py-3 text-right">Employee Payrate</th>
                  <th className="px-4 py-3 text-right">Billable</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {rows.map((r) => (
                  <tr key={`${r.user_id}-${r.project_id}`} className="hover:bg-slate-50">
                    <td className="px-4 py-3">
                      <div className="font-medium text-slate-900">{r.worker_name}</div>
                      <div className="text-xs text-slate-500">{r.worker_email}</div>
                    </td>
                    <td className="px-4 py-3 text-slate-800">{r.project_name}</td>
                    <td className="px-4 py-3 text-right text-slate-600">{r.blocks_count}</td>
                    <td className="px-4 py-3 text-right font-medium text-slate-900">
                      {formatHours(r.logged_minutes)}
                    </td>
                    <td className="px-4 py-3 text-right">
                      <span className="rounded-full bg-emerald-50 px-2 py-0.5 text-xs font-medium text-emerald-700">
                        {r.activity_percent}%
                      </span>
                    </td>
                    <td className="px-4 py-3 text-right text-slate-600">
                      ${parseFloat(r.hourly_rate).toFixed(2)}/hr
                    </td>
                    <td className="px-4 py-3 text-right font-semibold text-slate-900">
                      ${parseFloat(r.billable_amount).toFixed(2)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </main>
    </div>
  );
}