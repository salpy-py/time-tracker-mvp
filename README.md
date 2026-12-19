# Time Tracker MVP (Upwork-Style Work Diary)

A complete, self-hosted MVP of an Upwork-style time tracking system consisting of:
1. **Desktop Client (`desktop-client/`)** — Python app with a PySide6 system tray UI (plus CLI mode), randomized 10-minute WebP screenshot capture (`mss` + `Pillow`), privacy-safe 1-minute keyboard/mouse frequency counting (`pynput`), active window detection, local SQLite WAL offline queue, and background S3/R2 sync.
2. **Backend API (`backend/`)** — FastAPI + PostgreSQL + S3/Cloudflare R2 pre-signed upload/download URLs, JWT authentication, idempotent 10-minute segment upserts, and CSV timesheet export.
3. **Web Dashboard (`web-dashboard/`)** — Next.js (App Router, TypeScript, Tailwind CSS) Work Diary grid showing 10-minute screenshot thumbnails, 10-bar activity meters, full-screen lightbox viewer, slot deletion, and CSV export.

---

## Quick Start (Local Development)

### 1. Start PostgreSQL and Local S3 (MinIO)
```bash
cp .env.example .env
docker compose up -d
```
This automatically creates the database tables (`backend/sql/schema.sql`), seeds a demo account, and creates the `tracker-screenshots` MinIO bucket.

**Seeded Demo Account:**
- Email: `demo@tracker.local`
- Password: `password123`

### 2. Start the FastAPI Backend
```bash
cd backend
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
```
API docs are available at `http://localhost:8000/docs`.

### 3. Run the Desktop Tracker
Open a second terminal:
```bash
cd desktop-client
python -m venv .venv
# Windows: .venv\Scripts\activate
# macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

# Launch PySide6 Desktop & System Tray UI (1-minute blocks for fast testing):
python -m src.main --gui --block-minutes 1

# Or run headless CLI mode:
python -m src.main --cli --email demo@tracker.local --password password123 --block-minutes 1
```
> Change `--block-minutes 1` to `--block-minutes 10` for standard Upwork-style 10-minute segments.

### 4. Start the Web Work Diary Dashboard
Open a third terminal:
```bash
cd web-dashboard
npm install
npm run dev
```
Visit `http://localhost:3000`, sign in with `demo@tracker.local` / `password123`, and inspect your live Work Diary.

---

## Switching to Cloudflare R2 in Production
Update the `STORAGE_*` variables in `.env` (see `.env.example` for the exact Cloudflare R2 format). No code changes are needed because `backend/app/services/storage.py` uses standard SigV4 S3 pre-signed URLs.

## OS Permission Notes
- **macOS:** Grant **Screen Recording** and **Input Monitoring** in *System Settings -> Privacy & Security* to your terminal or packaged app.
- **Windows:** Works out of the box. For commercial distribution, sign the binary (e.g., Azure Trusted Signing) to prevent SmartScreen warnings.
- **Linux:** Works out of the box on X11 (install `xdotool` for active window titles). Wayland requires `xdg-desktop-portal` integration.
