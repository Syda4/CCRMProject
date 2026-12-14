# CCRM — Centralized College Corporate Relationship Management System

Centralized College Corporate Relationship Management (CCRM) is a Python full-stack platform built for the Object Automation Open Challenge to manage institutional partnerships, Academic Pulse tracking, academic calendar blackout windows, MoU obligation pacing, corporate enquiries, campus events, batch student rosters, and certificate verification.

## 1. Tech Stack

- Backend (`backend`): Python 3.12, FastAPI, async SQLAlchemy 2, PostgreSQL 16 (`asyncpg`), Alembic, JWT authentication (`HS256`), Pydantic v2, Celery, Redis 7
- Frontend (`frontend`): React 19, TypeScript, Vite 6, Tailwind CSS v4, TanStack React Query, React Router 7, Lucide React
- Database: PostgreSQL 16 on `localhost:5432` (database `ccrm`)

## 2. Architecture and Project Documentation

- [Architecture, PostgreSQL 16 Schema, ER & Class Diagrams](./CCRM_ARCHITECTURE_AND_SCHEMA.md)
- [4-Day Delivery Plan](./CCRM_4_DAY_PLAN.md)
- Milestone Overviews: [Day 1](./docs/DAY_1_FUNCTIONALITIES_OVERVIEW.md) | [Day 2](./docs/DAY_2_FUNCTIONALITIES_OVERVIEW.md) | [Day 3](./docs/DAY_3_FUNCTIONALITIES_OVERVIEW.md) | [Day 4](./docs/DAY_4_FUNCTIONALITIES_OVERVIEW.md)

## 3. Prerequisites

Make sure the following tools are installed on your machine:

1. Python 3.12+ with `backend/.venv` virtual environment
2. PostgreSQL 16 running locally on port `5432` with database `ccrm`
3. Node.js 20+ and npm (used inside `frontend`)
4. Redis 7 or Memurai on port `6379` for Celery background jobs and short-TTL dashboard caching (the API falls back gracefully if Redis is stopped)

## 4. Environment Configuration

Review [backend/.env.example](./backend/.env.example) and configure `backend/.env`:

```env
APP_NAME=CCRM API
APP_ENV=development
DEBUG=true
DATABASE_URL=postgresql+asyncpg://postgres:postgres@localhost:5432/ccrm
REDIS_URL=redis://localhost:6379/0
CELERY_BROKER_URL=redis://localhost:6379/1
CELERY_RESULT_BACKEND=redis://localhost:6379/2
JWT_SECRET_KEY=change-this-dev-secret-key-at-least-32-chars
JWT_ALGORITHM=HS256
ACCESS_TOKEN_EXPIRE_MINUTES=60
CORS_ORIGINS=["http://localhost:5173"]
```

Replace the PostgreSQL password in `DATABASE_URL` with your local `postgres` user password. Container orchestration definitions are also available in [docker-compose.yml](./docker-compose.yml).

## 5. Running Locally on Windows

### Apply Database Schema and Seed Demo Data

From `backend`:

```powershell
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m app.scripts.seed
```

The seed script in [backend/app/scripts/seed.py](./backend/app/scripts/seed.py) is idempotent and populates four role-based demo accounts alongside six partner colleges across South and West regions, academic blackout windows, MoUs spanning every MUQ tier (including a Zombie MoU), enquiries across all five Kanban stages with wait-day tracking, follow-up activities, events with sessions and engagements, student records, verifiable certificates (`CCRM-VIT2026-0001`, `CCRM-IITB2026-0001`, `CCRM-MSRIT-0001`), a sample roster import job, notifications, and audit log entries.

### Start the FastAPI Backend (`http://localhost:8000`)

From `backend`:

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Make sure no stale global Python process is occupying port `8000` before launching uvicorn from `.venv`. Useful endpoints once started:

- Health check: `http://localhost:8000/health`
- Interactive OpenAPI documentation: `http://localhost:8000/docs`

### Start the Celery Worker and Beat Scheduler (Optional, requires Redis)

From `backend` in separate terminals:

```powershell
.\.venv\Scripts\python.exe -m celery -A app.workers.celery_app worker --loglevel=info --pool=solo
.\.venv\Scripts\python.exe -m celery -A app.workers.celery_app beat --loglevel=info
```

### Start the React Frontend (`http://localhost:5173`)

From the project root in PowerShell (or inside `frontend`):

```powershell
cd frontend
npm install
npm run dev
```

Vite proxies `/api` and `/health` requests to `http://localhost:8000` as configured in [frontend/vite.config.ts](./frontend/vite.config.ts). Open `http://localhost:5173` in your browser.

## 6. Automated Tests and Production Build

Run the full backend pytest suite from `backend`:

```powershell
.\.venv\Scripts\python.exe -m pytest -v
```

Run the frontend TypeScript check and production Vite bundle from `frontend`:

```powershell
npm run build
```

## 7. Glossary for First-Time Testers

Academic Pulse is a 30-day relationship freshness countdown on each partner college. Status displays `ACTIVE` above 12 days remaining, `COOLING` at 1 to 12 days, `DORMANT` at 0 days, and `BLACKOUT PAUSED` when an exam or vacation window covers today.

Blackout Window is a date range on a college academic calendar marked `exam` or `vacation`. Scheduling an event that overlaps a blackout window triggers a `409 Conflict` warning guard unless the organizer checks the override acknowledgment.

MoU Utilization Quotient (MUQ) compares completed deliverable count against elapsed days of an active agreement, classifying agreements into `OVER PERFORMING`, `ON PULSE`, `UNDER UTILIZED`, `ZOMBIE MOU`, or `NOT STARTED`. Agreements active for at least 60 days with zero completed units are flagged as Zombie MoUs.

Ball In Court tracks whether an open enquiry is waiting on `corporate` or `college` and accumulates Corporate Wait Days alongside College Wait Days inside `Enquiry.custom_fields`.

Skill Resonance measures the percentage of corporate-demanded skills already covered by campus offered skills and student skills across the visible portfolio.

## 8. Seeded Demo Accounts

| Role Label | Email | Password | Region Scope and Capabilities |
| :--- | :--- | :--- | :--- |
| `admin` | `admin@ccrm.org` | `ChangeMe123!` | National global read and write, user governance, audit logs, permanent soft deletes across entities. |
| `partnership_manager` | `pm@ccrm.org` | `ManagerPass123!` | South region scope (`NITK-02`, `PSG-04`, `VIT-03`, `MSRIT-06`, `IITM-001`), MoU status transitions, signal recalculation, primary contact management, enquiry closing and conversion to MoU. |
| `coordinator` | `coord@ccrm.org` | `CoordPass123!` | South region scope (`NITK-02`, `PSG-04`, `VIT-03`, `MSRIT-06`, `IITM-001`), departments, non-primary contacts, deliverable progress updates, enquiries, activities, events, students, engagements, and batch rosters. |
| `viewer` | `viewer@ccrm.org` | `ViewerPass123!` | National executive read-only access across Dashboard, Colleges, MoUs, Enquiries, Events, Students, and Notifications without write controls or Audit Logs. |

## 9. End-to-End UI QA Scenarios

### Scenario 1: Authentication, Theme Toggle, and Certificate Link

1. Open `http://localhost:5173` while signed out and confirm redirection to `/login`.
2. Enter `admin@ccrm.org` with an incorrect password and click **Sign In**. Confirm a clear error alert displays without navigating away.
3. Click **Verify a certificate** on `/login` to verify the public credential lookup page at `/verify-certificate` opens cleanly without authentication. Return to `/login`.
4. Sign in with `admin@ccrm.org` and `ChangeMe123!`. Confirm navigation lands on `/` (**Relationship Observatory**).
5. Click the Dark or Light theme toggle in the top header, refresh the browser, and confirm the selected theme remains active across reloads.

### Scenario 2: Relationship Observatory Dashboard and Analytics Drawer

1. On `/`, inspect the metric strip showing **Partner Colleges**, **Portfolio Avg MUQ**, **Active MoUs**, and **Student Engagements**, alongside **Summary Synthesis** on the right displaying **Skill Resonance** percentage and **Untapped Demanded Skills** (for example `Kubernetes`).
2. In **Action Queue**, inspect **MoUs Flagged** (`MOU-2025-PSG-03` tagged `ZOMBIE MOU` and `MOU-2025-VIT-04` tagged `UNDER UTILIZED`) and switch to **Cooling and Dormant** (`VIT Vellore` tagged `COOLING` and `PSG College of Technology` tagged `DORMANT`).
3. Click **Analytics Drawer** in the page header. Verify the slide-over panel renders **Academic Pulse Distribution** (`active`, `cooling`, `dormant`, `blackout_paused`) and **Enquiry Stage Volume**, then close the drawer.
4. Click **Recalculate Signals** in the header (visible to `admin` and `partnership_manager`, hidden from `coordinator` and `viewer`). Confirm the emerald confirmation banner reports updated colleges, evaluated MoUs, and overdue follow-ups.

### Scenario 3: Colleges 360, Academic Pulse, Blackout Windows, and Print Dossier

1. Open **Colleges 360** from the sidebar and select **NIT Surathkal** (`NITK-02`).
2. Confirm its header displays the `BLACKOUT PAUSED` status pill alongside `End-Sem Exams` inside **Academic Calendar Windows**. Click **VIT Vellore** (`VIT-03`) to verify `COOLING` pulse and **PSG College of Technology** (`PSG-04`) to verify `DORMANT` pulse.
3. On **NIT Surathkal**, create a new window (`Placement Season`, label `Campus Placement Week`, future dates) under **Academic Calendar Windows**, edit its label, save, and remove the test window.
4. On any college with two contacts (`IITM-001`, `NITK-02`, `PSG-04`, or `VIT-03`), test **Make primary** on the secondary contact, and click **Recompute pulse** to verify score recalculation.
5. Click **Print dossier** and verify browser print preview hides the sidebar and navigation chrome (`print:hidden`), then cancel the print dialog.
6. Switch selection between two colleges while typing in the **Institutional Contacts** form to confirm the form resets cleanly per selected college (`key` prop bound to `selectedCollege.id`).

### Scenario 4: MoU Agreements, MUQ Pacing, and One-Click Undo

1. Open **MoU Agreements** from the sidebar and test filtering the **MUQ Tier** dropdown across all seeded tiers: `Over Performing` (`MOU-2026-MSRIT-02`), `On Pulse` (`MOU-2026-NITK-05`), `Under Utilized` (`MOU-2025-VIT-04`), `Zombie MoU` (`MOU-2025-PSG-03`), and `Not Started` (`MOU-2026-IITB-01`). Reset to **All MUQ Tiers**.
2. Click **MOU-2026-MSRIT-02** (`MS Ramaiah Institute of Technology`) to inspect **Deliverables and MUQ Pacing** on the right, showing **Execution Progress** against **Time Elapsed**.
3. Click **Log completed unit** on **Capstone Architecture Reviews** (`1` of `2`). Verify the completed bar increments immediately and a dark bottom-right notification pops up with an **Undo** button.
4. Click **Undo** inside the notification before it expires and verify the deliverable completed count reverts back.
5. For `MOU-2026-IITB-01` (`draft`, visible to `admin`) or `MOU-2026-NITK-00` (`under_review`), test **Send to review** or **Activate** and verify clicking **Undo** restores its previous status via optimistic version bumping. Use **Renew** on `MOU-2025-VIT-04` (`expiring_soon`).

### Scenario 5: Enquiries Pipeline, Ball In Court, Follow-Up Completion, and Undo

1. Open **Enquiries** from the sidebar and confirm cards appear across all five Kanban columns (`First-Year Coding Readiness Series` in `NEW`, `Robotics & GenAI Revival Workshop` in `QUALIFIED`, `Campus Microservices & Placement Drive` in `PROPOSAL SENT`, `Annual Cloud & AI Conclave` in `CONVERTED`, and `Legacy ERP Training Batch` in `LOST`).
2. On **Robotics & GenAI Revival Workshop**, confirm it displays `COLLEGE`, corporate wait days (`Corp 2d`), and college wait days (`College 3.5d`). Click **Pull to corporate** (or **Pass to college**) on a card to toggle `ball_in_court` and confirm wait days update immediately.
3. Click **To event** on **Campus Microservices & Placement Drive** or **To MoU** (available to `partnership_manager` and `admin`) to test conversion.
4. Under **Follow-Up Activity Queue**, locate **On-campus faculty revival sync** (`PSG-04`, `SCHEDULED`) and **Send revised MoU addendum to Dean** (`MSRIT-06`, `OVERDUE`). Mark **On-campus faculty revival sync** completed and verify the bottom-right **Undo** notification confirms Academic Pulse was refreshed. Click **Undo** to revert it back to `SCHEDULED`.

### Scenario 6: Campus Events and Exam Blackout Conflict Guard

1. Open **Events & Rosters** from the sidebar and inspect **GenAI & Rust Campus Hackathon** (`VIT-03`, `REGISTRATION OPEN`, with 2 seeded sessions and 3 student engagements in `certified`, `attended`, and `registered` states) alongside completed events (`Distributed Systems Bootcamp` and `Backend FastAPI Intensive`) showing average rating and NPS.
2. Click **New Event**, select **NIT Surathkal** (`NITK-02`), choose `Workshop`, and pick start and end timestamps falling inside its `End-Sem Exams` window (today through the next 7 days). Submit **Create Event**.
3. Confirm the API rejects the request with `409 Conflict` and displays an amber **Academic Calendar Blackout Conflict** banner listing `End-Sem Exams` alongside the override checkbox.
4. Check **Acknowledge and override any exam or vacation blackout conflict** and click **Create Event** again. Verify the event saves cleanly under **Scheduled Events**.

### Scenario 7: Batch Student Rosters, Certificate Verification, and Notifications

1. On **Events & Rosters**, select **VIT Vellore** (`VIT-03`) and **GenAI & Rust Campus Hackathon**, select the `registered` student (`Rohan Kulkarni`), mark attendance, submit feedback, or issue a certificate, or upload a small `.csv` roster via **Upload & Process Roster**.
2. Test **Certificate Verification** on `/events` and `/verify-certificate` using any seeded certificate code (`CCRM-VIT2026-0001`, `CCRM-IITB2026-0001`, or `CCRM-MSRIT-0001`).
3. Sign in as `pm@ccrm.org` and open **Notifications** from the sidebar. Confirm the unread badge displays 3 alerts (`Zombie MoU Alert: MOU-2025-PSG-03`, `MoU Expiring Soon: MOU-2025-VIT-04`, `Academic Pulse Cooling: VIT Vellore`), mark one as read, and verify the unread counter drops.

### Scenario 8: RBAC Scoping, Governance, Breadcrumbs, and Mobile Layout

1. Sign in as `coord@ccrm.org` or `pm@ccrm.org`. Confirm **Colleges 360** shows only South region colleges (`NITK-02`, `PSG-04`, `VIT-03`, `MSRIT-06`, `IITM-001`) while `IIT Bombay` (`IITB-05`, Maharashtra in West region) is hidden from South users and visible only to `admin@ccrm.org` and `viewer@ccrm.org`. Confirm `coord@ccrm.org` does not see **Delete** buttons, **Recalculate Signals**, or **Governance** in the sidebar.
2. Sign in as `viewer@ccrm.org`. Confirm **Governance** is hidden and write buttons (**New College**, **New MoU**, **New Enquiry**, **New Event**, **Recalculate Signals**) are absent across pages.
3. Sign in as `admin@ccrm.org` and open **Governance** (`/admin`). Inspect the seeded **Audit Logs**, filter by entity type or action, create a user, and toggle user active state.
4. Test desktop sidebar collapse at the bottom of the dark rail and resize the viewport below `768px` to verify the mobile top menu button opens the slide-out navigation drawer.
