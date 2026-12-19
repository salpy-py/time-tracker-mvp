"use client";

import { useEffect, useState } from "react";
import type { DiaryScreenshot, DiarySegment } from "@/lib/api";

interface Props {
  screenshot: DiaryScreenshot | null;
  segment: DiarySegment | null;
  onClose: () => void;
}

export default function ScreenshotModal({ screenshot, segment, onClose }: Props) {
  const [activeShotId, setActiveShotId] = useState<string | null>(screenshot?.id ?? null);

  useEffect(() => {
    setActiveShotId(screenshot?.id ?? null);
  }, [screenshot]);

  if (!screenshot || !segment) return null;

  const currentShot =
    segment.screenshots.find((s) => s.id === activeShotId) ?? screenshot;

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/75 p-4"
      onClick={onClose}
    >
      <div
        className="max-w-5xl w-full rounded-xl bg-white p-4 shadow-xl"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex flex-wrap items-center justify-between gap-3 pb-3 border-b border-slate-200">
          <div>
            <h3 className="font-semibold text-slate-900">
              {segment.active_app || "Desktop"} — {segment.window_title || "No window title"}
            </h3>
            <p className="text-xs text-slate-500">
              Captured {new Date(currentShot.captured_at).toLocaleString()} | Screen{" "}
              {currentShot.monitor_index + 1} ({currentShot.width}×{currentShot.height})
            </p>
          </div>

          <div className="flex items-center gap-2">
            {segment.screenshots.length > 1 && (
              <div className="flex rounded-lg bg-slate-100 p-1">
                {segment.screenshots.map((shot) => {
                  const isActive = shot.id === currentShot.id;
                  return (
                    <button
                      key={shot.id}
                      type="button"
                      onClick={() => setActiveShotId(shot.id)}
                      className={`rounded-md px-3 py-1 text-xs font-medium transition ${
                        isActive
                          ? "bg-white text-slate-900 shadow-sm"
                          : "text-slate-600 hover:text-slate-900"
                      }`}
                    >
                      Screen {shot.monitor_index + 1}
                    </button>
                  );
                })}
              </div>
            )}

            <button
              type="button"
              onClick={onClose}
              className="rounded-md bg-slate-100 px-3 py-1 text-sm font-medium hover:bg-slate-200"
            >
              Close
            </button>
          </div>
        </div>

        <div className="mt-3 max-h-[75vh] overflow-auto">
          {currentShot.full_url && (
            <img
              src={currentShot.full_url}
              alt={`Full-resolution capture — Screen ${currentShot.monitor_index + 1}`}
              className="w-full rounded-lg border border-slate-200"
            />
          )}
        </div>
      </div>
    </div>
  );
}