"use client";

import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { clearToken, type UserProfile } from "@/lib/api";

interface Props {
  me: UserProfile | null;
}

export default function Navbar({ me }: Props) {
  const pathname = usePathname();
  const router = useRouter();
  const isManagerOrAdmin = me?.role === "manager" || me?.role === "admin";

  const navItems = [
    { href: "/diary", label: "Work Diary" },
    { href: "/reports", label: "Reports" },
    ...(isManagerOrAdmin ? [{ href: "/settings", label: "Settings" }] : []),
  ];

  return (
    <nav className="border-b border-slate-200 bg-white">
      <div className="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-4 px-6 py-3">
        <div className="flex items-center gap-6">
          <span className="text-base font-bold tracking-tight text-slate-900">
            TimeTracker
          </span>
          <div className="flex items-center gap-1">
            {navItems.map((item) => {
              const active = pathname === item.href;
              return (
                <Link
                  key={item.href}
                  href={item.href}
                  className={`rounded-lg px-3 py-1.5 text-sm font-medium transition ${
                    active
                      ? "bg-slate-900 text-white"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                  }`}
                >
                  {item.label}
                </Link>
              );
            })}
          </div>
        </div>

        <div className="flex items-center gap-3 text-sm">
          {me && (
            <span className="text-slate-500">
              {me.full_name}{" "}
              <span className="rounded bg-slate-100 px-1.5 py-0.5 text-xs font-medium text-slate-700">
                {me.role}
              </span>
            </span>
          )}
          <button
            type="button"
            onClick={() => {
              clearToken();
              router.push("/login");
            }}
            className="rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            Sign Out
          </button>
        </div>
      </div>
    </nav>
  );
}