"use client";

import { useCallback, useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import {
  clearToken,
  deleteSegment,
  downloadCsv,
  fetchDiary,
  fetchMe,
  fetchProjects,
  fetchUsers,
  getToken,
  type DiaryScreenshot,
  type DiarySegment,
  type ProjectItem,
  type UserProfile,
} from "@/lib/api";
import Navbar from "@/components/Navbar";
import SegmentCard from "@/components/SegmentCard";
import ScreenshotModal from "@/components/ScreenshotModal";

export default function DiaryPage() {
  const router = useRouter();
  const [day, setDay] = useState(() => new Date().toISOString().slice(0, 10));
  const [me, setMe] = useState<UserProfile | null>(null);
  const [users, setUsers] = useState<UserProfile[]>([]);
  const [projects, setProjects] = useState<ProjectItem[]>([]);
  const [selectedUserId, setSelectedUserId] = useState<string>("");
  const [selectedProjectId, setSelectedProjectId] = useState<string>("");

  const [segments, setSegments] = useState<DiarySegment[]>([]);
  const [loading, setLoading] = useState(true);
  const [selectedShot, setSelectedShot] = useState<DiaryScreenshot | null>(null);
  const [selectedSeg, setSelectedSeg] = useState<DiarySegment | null>(null);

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
          fetchProjects(),
        ]);
        setMe(profile);
        setUsers(teamUsers);
        setProjects(projectList);
        setSelectedUserId(profile.id);
      } catch {
        clearToken();
        router.push("/login");
      }
    }

    initMeta();
  }, [router]);

  const loadDiary = useCallback(async () => {
    if (!selectedUserId) return;
    setLoading(true);
    try {
      const data = await fetchDiary(
        day,
        selectedUserId,
        selectedProjectId || undefined
      );
      setSegments(data);
    } catch {
      router.push("/login");
    } finally {
      setLoading(false);
    }
  }, [day, selectedUserId, selectedProjectId, router]);

  useEffect(() => {
    loadDiary();
  }, [loadDiary]);

  async function handleDelete(segmentId: string) {
    await deleteSegment(segmentId);
    setSegments((prev) => prev.filter((s) => s.id !== segmentId));
  }

  const isManagerOrAdmin = me?.role === "manager" || me?.role === "admin";
  const isOwnDiary = Boolean(me && selectedUserId === me.id);
  const activeWorker = users.find((u) => u.id === selectedUserId) ?? me;

  const totalMinutes = segments.reduce(
    (sum, seg) => sum + (seg.duration_minutes ?? 10),
    0
  );
  const hrs = Math.floor(totalMinutes / 60);
  const mins = totalMinutes % 60;

  return (
    <div className="min-h-screen bg-slate-50">
      <Navbar me={me} />
      <main className="mx-auto max-w-6xl p-6 space-y-6">
        <header className="flex flex-wrap items-center justify-between gap-4 border-b border-slate-200 pb-4">
          <div>
            <h1 className="text-2xl font-bold text-slate-900">Work Diary</h1>
            <p className="text-sm text-slate-500">
              {activeWorker ? `${activeWorker.full_name} — ` : ""}
              Logged time for {day}: <strong>{hrs}h {mins}m</strong> ({segments.length} blocks)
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
              value={day}
              onChange={(e) => setDay(e.target.value)}
              className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-sm"
            />

            <button
              type="button"
              onClick={() =>
                downloadCsv(day, day, selectedUserId, selectedProjectId || undefined)
              }
              className="rounded-lg bg-emerald-600 px-3 py-1.5 text-sm font-medium text-white hover:bg-emerald-700"
            >
              Export CSV
            </button>
          </div>
        </header>

        {loading ? (
          <p className="text-sm text-slate-500">Loading work segments...</p>
        ) : segments.length === 0 ? (
          <div className="rounded-xl border border-dashed border-slate-300 bg-white p-10 text-center text-sm text-slate-500">
            No segments recorded for {activeWorker?.full_name || "this user"} on {day}.
          </div>
        ) : (
          <section className="grid grid-cols-1 sm:grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-4">
            {segments.map((seg) => (
              <SegmentCard
                key={seg.id}
                segment={seg}
                onSelectScreenshot={(shot, segment) => {
                  setSelectedShot(shot);
                  setSelectedSeg(segment);
                }}
                onDelete={isOwnDiary ? handleDelete : undefined}
              />
            ))}
          </section>
        )}

        <ScreenshotModal
          screenshot={selectedShot}
          segment={selectedSeg}
          onClose={() => {
            setSelectedShot(null);
            setSelectedSeg(null);
          }}
        />
      </main>
    </div>
  );
}