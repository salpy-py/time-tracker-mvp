"use client";

import type { DiarySegment, DiaryScreenshot } from "@/lib/api";

interface Props {
  segment: DiarySegment;
  onSelectScreenshot: (shot: DiaryScreenshot, segment: DiarySegment) => void;
  onDelete?: (segmentId: string) => void;
}

export default function SegmentCard({ segment, onSelectScreenshot, onDelete }: Props) {
  const primaryShot = segment.screenshots[0];
  const screenCount = segment.screenshots.length;
  const timeLabel = new Date(segment.segment_start).toLocaleTimeString([], {
    hour: "2-digit",
    minute: "2-digit",
  });

  return (
    <div className="rounded-xl border border-slate-200 bg-white p-3 shadow-sm flex flex-col gap-2">
      <div className="flex items-center justify-between text-xs text-slate-500">
        <span className="font-semibold text-slate-800">{timeLabel}</span>
        <span>
          {segment.active_minutes}/{segment.duration_minutes ?? 10} min active
        </span>
      </div>

      <button
        type="button"
        disabled={!primaryShot?.full_url}
        onClick={() => primaryShot && onSelectScreenshot(primaryShot, segment)}
        className="relative aspect-video w-full overflow-hidden rounded-lg bg-slate-100 border border-slate-200 hover:opacity-90 transition"
      >
        {primaryShot?.thumb_url ? (
          <>
            <img
              src={primaryShot.thumb_url}
              alt={`Capture at ${timeLabel}`}
              className="h-full w-full object-cover"
            />
            {screenCount > 1 && (
              <span className="absolute bottom-1.5 right-1.5 rounded bg-slate-900/80 px-2 py-0.5 text-[11px] font-medium text-white">
                {screenCount} screens
              </span>
            )}
          </>
        ) : (
          <div className="flex h-full items-center justify-center text-xs text-slate-400">
            Uploading screenshot...
          </div>
        )}
      </button>

      {screenCount > 1 && (
        <div className="flex gap-1.5">
          {segment.screenshots.map((shot) => (
            <button
              key={shot.id}
              type="button"
              disabled={!shot.full_url}
              onClick={() => onSelectScreenshot(shot, segment)}
              className="rounded border border-slate-200 bg-slate-50 px-2 py-0.5 text-[11px] font-medium text-slate-700 hover:bg-slate-100 disabled:opacity-50"
            >
              Screen {shot.monitor_index + 1}
            </button>
          ))}
        </div>
      )}

      {/* 10-bar per-minute activity meter */}
      <div className="grid grid-cols-10 gap-1 pt-1" title="1-minute activity bars">
        {segment.minute_activity.map((b) => {
          const score = b.keys + b.mouse;
          const color =
            score === 0
              ? "bg-slate-200"
              : score < 15
              ? "bg-emerald-300"
              : "bg-emerald-600";
          return (
            <div
              key={b.m}
              className={`h-2 rounded-sm ${color}`}
              title={`Min +${b.m}: ${b.keys} keys, ${b.mouse} mouse`}
            />
          );
        })}
      </div>

      <div className="text-xs text-slate-700 truncate" title={segment.window_title || ""}>
        <span className="font-medium">{segment.active_app || "Desktop"}</span>
        {segment.memo ? ` — ${segment.memo}` : ""}
      </div>

      <div className="flex items-center justify-between pt-1 border-t border-slate-100 text-xs">
        <span className="text-slate-400 truncate max-w-[160px]">{segment.project_name}</span>
        {onDelete && (
          <button
            type="button"
            onClick={() => onDelete(segment.id)}
            className="text-rose-600 hover:underline"
          >
            Delete
          </button>
        )}
      </div>
    </div>
  );
}