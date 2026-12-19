import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "Work Diary | Time Tracker MVP",
  description: "10-minute screenshot and activity Work Diary dashboard",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body className="min-h-screen antialiased">{children}</body>
    </html>
  );
}
