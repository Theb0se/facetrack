# FaceTrack — Face-Based Attendance Taking and Management System

> An **MCA 2nd-Year Project** that automates classroom attendance using **browser-side AI face recognition** (`@vladmandic/face-api`), **FastAPI**, and **SQLite** — with **zero C++ build dependencies**, **mobile front/back camera switching**, and one-click deployment on **Render**.

---

## Table of Contents

1. [Project Overview](#project-overview)
2. [Tech Stack & Why Each Tool Was Chosen](#tech-stack--why-each-tool-was-chosen)
3. [How Face Recognition Works (Step-by-Step)](#how-face-recognition-works-step-by-step)
4. [Complete Application Workflows](#complete-application-workflows)
5. [System Architecture](#system-architecture)
6. [Database Schema & ER Diagram](#database-schema--er-diagram)
7. [Data Flow Diagram (Level 1 DFD)](#data-flow-diagram-level-1-dfd)
8. [Predefined Classes & Subjects](#predefined-classes--subjects)
9. [Project Structure & File Guide](#project-structure--file-guide)
10. [Security & Quality Features](#security--quality-features)
11. [Local Setup Instructions](#local-setup-instructions)
12. [Running Automated Tests](#running-automated-tests)
13. [Deploying on Render](#deploying-on-render)
14. [Limitations & Future Scope](#limitations--future-scope)
15. [10 Viva Questions & Answers](#10-viva-questions--answers)

---

## Project Overview

Traditional roll-call attendance wastes class time and is vulnerable to proxy attendance. **FaceTrack** replaces manual sheets with a secure, responsive web app where:

- An **admin/faculty member** logs in using environment-configured credentials.
- Students are registered once with **3 webcam face samples** that are averaged into a single numeric face signature (**128 floating-point numbers**).
- During class, the camera automatically opens (supporting **front/back camera rotation** on mobile devices), recognizes faces in real time, and marks attendance **only after 3 consecutive matching frames** to prevent false positives.
- Attendance logs, student-wise percentages, deletion of mistaken entries, and **formula-safe CSV exports** are available instantly under **Reports**.

**Key Privacy Benefit:** Raw webcam photos and videos are **never uploaded or stored on the server**. All face detection and recognition runs locally inside the user's browser.

---

## Tech Stack & Why Each Tool Was Chosen

| Layer | Technology | Version / Source | Why It Is Used |
| --- | --- | --- | --- |
| **Backend Framework** | Python + FastAPI | `fastapi==0.115.6` | Fast, modern async-ready API framework with automatic Pydantic input validation and clean dependency injection. |
| **ASGI Server** | Uvicorn | `uvicorn[standard]==0.34.0` | Production-grade lightweight server to run FastAPI locally and on Render. |
| **Templating** | Jinja2 | `jinja2==3.1.5` | Server-side HTML rendering with automatic HTML escaping (helps prevent XSS). |
| **ORM** | SQLAlchemy | `sqlalchemy==2.0.37` | Clean database modeling, parameterized queries (prevents SQL injection), and cascade relationship handling. |
| **Database** | SQLite | Built into Python | Zero-setup file database stored at `SQLITE_PATH` (`./attendance.db`), running in **WAL mode** with **foreign keys enabled**. |
| **Validation** | Pydantic | `pydantic==2.10.5` | Strictly validates every form/API input on the server, including exact 128-number descriptor length and finite values. |
| **Session & Security** | `itsdangerous` + `secrets` | `itsdangerous==2.2.0` | Cryptographically signed `HttpOnly` admin session cookies, constant-time credential comparison, and CSRF token checks. |
| **Timezone Support** | `zoneinfo` + `tzdata` | `tzdata==2025.1` | Ensures consistent attendance dates/times in `APP_TIMEZONE` (`Asia/Kolkata` by default) on both Windows and Linux. |
| **Frontend UI** | HTML5 + Tailwind CSS + Vanilla JS | Tailwind CDN | Responsive desktop & mobile layout with **no npm/Node build step required**. |
| **Face Recognition** | `@vladmandic/face-api` | `1.7.14` (jsDelivr CDN) | Runs neural networks directly in the browser via TensorFlow.js — avoids installing heavy `dlib` / C++ compilers on the server. |
| **Testing** | Pytest + HTTPX | `pytest==8.3.4`, `httpx==0.28.1` | Automated tests using isolated temporary SQLite databases. |
| **Deployment** | Render | `render.yaml` Blueprint | Free HTTPS web hosting (required by browsers for camera access) with optional persistent disk for paid plans. |

---

## How Face Recognition Works (Step-by-Step)

FaceTrack uses three pre-trained deep learning models loaded directly from jsDelivr CDN (`@vladmandic/face-api@1.7.14`):

1. **Face Detection (`ssdMobilenetv1`)**
   - Scans each webcam frame and locates bounding boxes around every visible face.
2. **Facial Landmark Alignment (`faceLandmark68Net`)**
   - Identifies **68 key facial points** (eyes, eyebrows, nose bridge, jawline, mouth corners) so tilted or angled faces are aligned before encoding.
3. **Face Feature Extraction (`faceRecognitionNet`)**
   - Converts the aligned face into a **128-dimensional floating-point vector** (called a *face descriptor*). Two photos of the same person produce vectors close together in 128-d space; different people produce vectors far apart.
4. **3-Sample Registration Averaging**
   - When registering a student, the camera requires **exactly 1 face** in the frame for each of the 3 captures.
   - The 3 vectors are averaged element-by-element to create one more stable, lighting-tolerant profile:
     $$\bar{d}_i = \frac{d^{(1)}_i + d^{(2)}_i + d^{(3)}_i}{3} \quad \text{for } i = 1 \dots 128$$
   - The server rejects registration if the **roll number already exists** or if the averaged descriptor matches any existing student (Euclidean distance `< 0.5`).
5. **Real-Time Matching & Stability Check**
   - During attendance, the browser compares the live face descriptor $a$ against each stored student descriptor $b$ using **Euclidean (L2) distance**:
     $$\text{distance}(a, b) = \sqrt{\sum_{i=1}^{128}(a_i - b_i)^2}$$
   - If the closest distance is **strictly below `0.5`**, the face is a candidate match; otherwise it is drawn on the canvas as **`Unknown`**.
   - The system requires the **same student to match across 3 consecutive frames** before calling `POST /api/attendance/mark`, preventing accidental markings from motion blur or passing faces.
6. **Duplicate Prevention**
   - If the student was already marked for that `(student_id, date, subject)`, the server responds with **`Already marked today`** instead of creating a duplicate row. A SQLite `UNIQUE` constraint enforces this even under simultaneous requests.

---

## Complete Application Workflows

### 1. Admin Login & Session Flow
```mermaid
flowchart LR
    A["Open any page (e.g. /)"] --> B{"Valid session cookie?"}
    B -- No --> C["Redirect to /login"]
    C --> D["Submit username + password + CSRF token"]
    D --> E{"Credentials & CSRF valid?"}
    E -- No --> F["Show error message (401 / 403)"]
    E -- Yes --> G["Set signed HttpOnly session cookie"]
    G --> H["Redirect to Dashboard (/)"]
    B -- Yes --> H
```

### 2. Student Registration Workflow (`/register`)
1. Page opens and **automatically activates the webcam** (use **Rotate (Front/Back)** on mobile to flip cameras).
2. Models load from jsDelivr CDN with live status messages.
3. Admin clicks **Capture Sample** 3 times:
   - `0 faces` → warning shown, capture rejected.
   - `>1 face` → warning shown, capture rejected.
   - `1 face` → green bounding box drawn and descriptor saved in slot.
4. Frontend averages all 3 × 128-d descriptors into a single 128-d array.
5. Admin enters **Roll No**, **Name**, **Class / Department** (choose from predefined classes or type custom), and **Semester**, then submits.
6. Backend validates CSRF token, field lengths, descriptor length (`128` finite numbers), duplicate roll number, and duplicate face match (`distance < 0.5`).
7. On success, the student is saved to SQLite.

### 3. Live Attendance Workflow (`/attendance`)
1. Page opens and **automatically starts the live webcam preview** (with **Rotate (Front/Back)** button for mobile).
2. Admin picks a **predefined subject** from the dropdown (or chooses **`+ Custom subject…`**) and clicks **Start Session**.
3. Browser loads enrolled student descriptors via `GET /api/students?include_descriptors=true`.
4. Every ~450 ms, the app detects faces, matches against enrolled profiles (`distance < 0.5`), draws labeled boxes on the overlay canvas:
   - **Red box**: `Unknown`
   - **Indigo box**: `<Name> (Verifying 1/3 → 3/3)`
   - **Green box**: `<Name> — Marked`
   - **Amber box**: `<Name> — Already marked today`
5. Each confirmed check-in is logged on the right-hand **Session Log** panel and saved with the current date/time in `APP_TIMEZONE`.

### 4. Student Management Workflow (`/students`)
- Live search across **Roll No**, **Name**, and **Class / Department**.
- **Edit** modal updates metadata with predefined class autocomplete.
- **Delete** confirmation modal removes the student and **cascade-deletes** all their attendance records.

### 5. Reports & CSV Export Workflow (`/reports`)
- Filter by **Start Date**, **End Date**, **Subject**, and **Roll Number**.
- **Class counting rule:** One class is counted for each distinct `(date, subject)` pair that has at least one attendance record within the active filters.
- **Percentage formula:** `(classes_attended / total_classes) × 100` (rounded to 1 decimal).
- Delete individual wrong entries with confirmation.
- **Export Filtered CSV** downloads a spreadsheet-safe CSV matching the exact active filters (leading `=`, `+`, `-`, `@`, `\t`, `\r` characters are prefixed with `'` to block formula injection).

---

## System Architecture

```mermaid
flowchart LR
    Browser["Browser<br/>(HTML + Tailwind CDN + Vanilla JS)"]
    MobileCam["Webcam / Mobile Camera<br/>(Front ↔ Back Switch)"]
    FaceAPI["@vladmandic/face-api@1.7.14<br/>(jsDelivr CDN)<br/>ssdMobilenetv1 • faceLandmark68Net<br/>faceRecognitionNet"]
    FastAPI["FastAPI Backend<br/>(Uvicorn ASGI Server)"]
    Auth["Session Cookie + CSRF Middleware"]
    DB[("SQLite Database<br/>(WAL Mode + FK ON)<br/>students • attendance")]

    MobileCam -->|"Live video stream"| Browser
    Browser <-->|"Load models & extract<br/>128-d descriptor locally"| FaceAPI
    Browser <-->|"HTTPS JSON / HTML / CSV<br/>(No video uploaded)"| Auth
    Auth --> FastAPI
    FastAPI <--> DB
```

---

## Database Schema & ER Diagram

```mermaid
erDiagram
    STUDENTS {
        int id PK "Auto-increment primary key"
        string roll_no UK "Unique, stored uppercase"
        string name "Full student name"
        string department "Class/Dept (default: MCA)"
        int semester "1 to 10"
        json face_descriptor "JSON array of 128 floats"
        datetime created_at "Timezone-aware timestamp"
    }

    ATTENDANCE {
        int id PK "Auto-increment primary key"
        int student_id FK "References students.id (ON DELETE CASCADE)"
        string subject "Subject name"
        string date "YYYY-MM-DD (APP_TIMEZONE)"
        string time "HH:MM:SS (APP_TIMEZONE)"
        float distance "Euclidean distance (< 0.5)"
    }

    STUDENTS ||--o{ ATTENDANCE : "has (UNIQUE: student_id, date, subject)"
```

**Important SQLite PRAGMAs** (applied automatically on every connection in `app/database.py`):
- `PRAGMA foreign_keys=ON;` — enables `ON DELETE CASCADE` (SQLite disables foreign keys by default).
- `PRAGMA journal_mode=WAL;` — enables Write-Ahead Logging for smoother concurrent reads and writes.
- `PRAGMA busy_timeout=5000;` — waits up to 5 seconds instead of immediately failing on transient write locks.

---

## Data Flow Diagram (Level 1 DFD)

```mermaid
flowchart TD
    Admin(["Admin / Faculty"])
    P1["1.0 Authenticate & CSRF Guard"]
    P2["2.0 Register Student<br/>(3 samples → avg 128-d)"]
    P3["3.0 Take Attendance<br/>(d < 0.5 × 3 consecutive frames)"]
    P4["4.0 Manage Students & Reports<br/>(Search, edit, delete, %, CSV)"]
    D1[("D1: students")]
    D2[("D2: attendance")]

    Admin -->|"Username, Password"| P1
    P1 -->|"Signed Session + CSRF Cookie"| Admin
    Admin -->|"Student Info + 3 Webcam Samples"| P2
    P2 -->|"Validated Unique Profile"| D1
    Admin -->|"Subject + Live Camera"| P3
    D1 -->|"128-d Descriptors"| P3
    P3 -->|"Mark Present (Unique/Day/Subject)"| D2
    Admin -->|"Search / Filters / Edits"| P4
    D1 <--> P4
    D2 <--> P4
    P4 -->|"Dashboard, Logs & Safe CSV"| Admin
```

---

## Predefined Classes & Subjects

Defined centrally in [app/config.py](app/config.py) so they are easy to customize:

- **Predefined Classes / Departments** (`datalist` autocomplete — custom values also accepted):
  `MCA`, `BCA`, `B.Tech`, `M.Tech`, `B.Sc CS`, `M.Sc CS`, `BBA`, `MBA`, `B.Com`, `M.Com`
- **Predefined Subjects** (dropdown picker — plus `+ Custom subject…` option):
  `Artificial Intelligence`, `Cloud Computing`, `Computer Networks`, `Computer Organization`, `Cyber Security`, `Data Science`, `Data Structures & Algorithms`, `Database Management Systems`, `Java Programming`, `Machine Learning`, `Mobile App Development`, `Operating Systems`, `Python Programming`, `Software Engineering`, `Web Technologies`

Any custom subject recorded in the database is automatically merged into the dropdowns on `/attendance` and `/reports`.

---

## Project Structure & File Guide

```text
facetrack/
├── app/
│   ├── __init__.py
│   ├── main.py              # FastAPI entrypoint, startup DB init, security headers, static mount
│   ├── config.py            # Env vars, timezone helpers, thresholds, predefined classes & subjects
│   ├── database.py          # SQLAlchemy engine, PRAGMA foreign_keys=ON & WAL mode, get_db()
│   ├── models.py            # Student & Attendance ORM tables with UNIQUE & CASCADE constraints
│   ├── schemas.py           # Pydantic validation (including 128-d finite float descriptor checks)
│   ├── auth.py              # Signed sessions, constant-time password check, CSRF validation
│   ├── routes/
│   │   ├── __init__.py
│   │   ├── pages.py         # Jinja2 routes: /login, /logout, /, /register, /attendance, /students, /reports
│   │   └── api.py           # REST API, /health, duplicate face/attendance guards, formula-safe CSV export
│   ├── templates/
│   │   ├── base.html        # Shared sidebar layout, mobile menu toggle, Tailwind CDN, CSRF meta tag
│   │   ├── login.html       # Admin login page
│   │   ├── dashboard.html   # KPI cards (Total, Present, Absent, %) + last 10 check-ins
│   │   ├── register.html    # Live webcam (auto-open + rotate) & 3-sample capture UI
│   │   ├── attendance.html  # Subject dropdown, live webcam (auto-open + rotate), session log
│   │   ├── students.html    # Live search, edit modal, delete confirmation modal
│   │   └── reports.html     # Date/subject/roll filters, percentages, daily log, CSV download
│   └── static/js/
│       ├── common.js        # CSRF-aware fetch(), escapeHtml(), toasts, face-api loader, webcam helper
│       ├── register.js      # Auto-open & rotate camera, single-face enforcement, 3-sample averaging
│       ├── attendance.js    # Auto-open & rotate camera, Euclidean match (<0.5), 3-frame stability
│       ├── students.js      # Debounced search, edit & delete modal handlers
│       └── reports.js       # Filtering, summary & log rendering, delete entry, CSV export
├── tests/
│   ├── __init__.py
│   ├── conftest.py          # Isolated temp SQLite database fixture & login helper
│   └── test_app.py          # 7 automated tests covering auth, CSRF, registration, duplicates, CSV
├── requirements.txt         # Pinned, mutually compatible Python dependencies
├── render.yaml              # Render Blueprint configuration
├── .env.example             # Sample environment variables
├── .gitignore               # Ignores .venv, .env, *.db, caches
└── README.md                # Full project documentation (this file)
```

---

## Security & Quality Features

- **Authentication**: Every page and API route except `/login` and `/health` requires a valid signed `HttpOnly` session cookie. Credentials are compared using `secrets.compare_digest()` to resist timing attacks.
- **CSRF Protection**: A random CSRF token is stored in an `HttpOnly`, `SameSite=Lax` cookie and embedded in the DOM (`<meta name="csrf-token">`) and hidden form inputs. All `POST`, `PUT`, and `DELETE` requests must submit the matching token via `X-CSRF-Token` header or form field.
- **Server-Side Input Validation**: Pydantic enforces field lengths, semester bounds, finite numeric distance (`0 <= d < 0.5`), and exact **128-element** descriptor arrays.
- **XSS Prevention**: Jinja2 auto-escapes HTML on the server; `escapeHtml()` escapes dynamic values rendered in JavaScript.
- **CSV Formula Injection Prevention**: `sanitize_csv_cell()` prefixes values starting with `=`, `+`, `-`, `@`, `\t`, or `\r` with a single quote (`'`) so Excel/Google Sheets never execute them as formulas.
- **Security Headers**: Adds `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, and `Referrer-Policy: strict-origin-when-cross-origin`.
- **Clean Error Handling**: Clear UI messages for model loading progress, denied camera permissions, missing webcams, network failures, and server errors (never leaks raw stack traces).

---

## Local Setup Instructions

1. **Clone or open the project folder**:
   ```bash
   cd facetrack
   ```

2. **Create and activate a virtual environment** (Python 3.12 recommended):
   ```powershell
   # Windows PowerShell
   python -m venv .venv
   .\.venv\Scripts\Activate.ps1
   ```
   ```bash
   # macOS / Linux
   python3 -m venv .venv
   source .venv/bin/activate
   ```

3. **Install pinned dependencies**:
   ```bash
   pip install -r requirements.txt
   ```

4. **Create `.env` from `.env.example`**:
   ```powershell
   copy .env.example .env   # Windows (use `cp` on macOS/Linux)
   ```
   Open `.env` and update `ADMIN_PASSWORD` and `SECRET_KEY`.

   | Variable | Default | Description |
   | --- | --- | --- |
   | `SQLITE_PATH` | `./attendance.db` | Path to SQLite DB file (parent folder is created automatically). |
   | `ADMIN_USERNAME` | `admin` | Admin login username. |
   | `ADMIN_PASSWORD` | `admin123` | Admin login password (change in production!). |
   | `SECRET_KEY` | dev default | Long random secret used to sign session cookies. |
   | `APP_TIMEZONE` | `Asia/Kolkata` | IANA timezone used for attendance date and time. |
   | `SESSION_COOKIE_SECURE` | `false` | Set `true` in production over HTTPS (Render sets this automatically). |

5. **Start the development server**:
   ```bash
   uvicorn app.main:app --reload --port 8000
   ```
   Open **http://127.0.0.1:8000** in Chrome, Edge, or Firefox and sign in.

---

## Running Automated Tests

```bash
pytest -v
```

What is tested in [tests/test_app.py](file:///c:/Users/risha/Desktop/facetrack/tests/test_app.py):
- `test_health_is_public` — `/health` returns `200 OK` without auth.
- `test_protected_routes_require_login` — unauthenticated requests redirect (`/login`) or return `401`.
- `test_login_invalid_and_valid` — rejects bad credentials (`401`), accepts valid login (`303`).
- `test_csrf_required_on_mutations` — blocks `POST` without `X-CSRF-Token` (`403`).
- `test_register_student_validation_and_duplicates` — enforces 128-d vector length, rejects duplicate roll number and duplicate face (`distance < 0.5`).
- `test_duplicate_attendance_is_prevented` — returns `Marked` once, then `Already marked today`; allows a different subject on the same day; verifies class counting.
- `test_csv_export_filters_and_formula_injection` — verifies filtered rows and neutralizes leading `=` with `'`.

---

## Deploying on Render

### Option A — Free Plan (using `render.yaml`)

1. Push the project to a GitHub repository:
   ```bash
   git init
   git add .
   git commit -m "Initial commit: FaceTrack"
   git remote add origin https://github.com/<your-username>/<your-repo>.git
   git branch -M main
   git push -u origin main
   ```
2. On [Render](https://dashboard.render.com), click **New + → Blueprint** and select your repository.
3. Render automatically reads `render.yaml`:
   - **Runtime**: Python `3.12.10`
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `uvicorn app.main:app --host 0.0.0.0 --port $PORT`
   - **Health Check**: `/health`
4. Enter a strong **`ADMIN_PASSWORD`** when prompted (`SECRET_KEY` is auto-generated).
5. Click **Apply**. Once live, open the HTTPS URL (HTTPS is required for webcam access on mobile and desktop).

> **Important (Free Plan Storage Limitation):** Render's free web service uses an **ephemeral filesystem**. Any data written to `./attendance.db` will be **reset whenever the service restarts, spins down due to inactivity, or redeploys**.

### Option B — Paid Plan (Persistent SQLite Disk)

To keep student profiles and attendance records permanently across restarts and deploys:

1. Upgrade your Render service to a **Starter (or higher)** plan.
2. Open **Disks → Add Disk**:
   - **Mount Path**: `/var/data`
   - **Size**: `1 GB`
3. Under **Environment**, change:
   ```text
   SQLITE_PATH=/var/data/attendance.db
   ```
4. Redeploy. FaceTrack automatically creates the directory and initializes the SQLite tables on startup.

---

## Limitations & Future Scope

- **Photo / Screen Spoofing**: Because recognition runs on 2D RGB webcam frames, holding up a clear printed photo or smartphone screen of a registered student can fool the matcher.
  - *Future Scope*: Add **liveness detection** using eye-blink ratio (EAR via `faceLandmark68Net`), random head-turn challenges, or a texture-based anti-spoofing neural network.
- **Lighting & Occlusion Sensitivity**: Strong backlighting, shadows, masks, or sunglasses can push Euclidean distance above `0.5`.
- **Single Admin Role**: Uses one admin account via environment variables.
  - *Future Scope*: Multi-faculty RBAC with per-subject permissions and student self-view portal.
- **Database Scale**: SQLite works well for classrooms and departments.
  - *Future Scope*: Switch SQLAlchemy URL to PostgreSQL for university-wide concurrent kiosks.

---

## 10 Viva Questions & Answers

1. **Why run face recognition in the browser instead of on the server with `dlib`?**
   `dlib` needs heavy C++ compilation and high RAM, which often fails on free cloud tiers. Running `@vladmandic/face-api` in the browser uses the client's CPU/WebGL, keeps raw video private (only 128 numbers travel to the server), and keeps the backend lightweight.

2. **What do the three `face-api` models do?**
   - `ssdMobilenetv1`: detects face bounding boxes.
   - `faceLandmark68Net`: locates 68 facial landmarks for alignment.
   - `faceRecognitionNet`: extracts a 128-number embedding vector uniquely representing the face.

3. **Why capture 3 samples and average them during registration?**
   A single frame may suffer from blur, lighting bias, or angle. Averaging 3 descriptors creates a more reliable centroid vector, lowering false rejections.

4. **How is a live face matched against stored students?**
   By computing the **Euclidean (L2) distance** between the live 128-d descriptor and each stored descriptor. The closest student with `distance < 0.5` is matched; otherwise it displays `Unknown`.

5. **Why require 3 consecutive matching frames before marking attendance?**
   It filters out one-off glitches caused by motion blur, shadows, or someone walking past the camera.

6. **How are duplicate attendance entries prevented?**
   With two layers: an application-level check returning `Already marked today` for `(student_id, date, subject)` and a SQLite `UNIQUE(student_id, date, subject)` constraint that blocks race conditions.

7. **Why execute `PRAGMA foreign_keys=ON` and `PRAGMA journal_mode=WAL` on every SQLite connection?**
   SQLite disables foreign keys by default; turning them on enables `ON DELETE CASCADE` when a student is deleted. `WAL` (Write-Ahead Logging) improves read/write concurrency for web traffic.

8. **How does CSRF protection work in this project?**
   The server sets a random token in an `HttpOnly`, `SameSite=Lax` cookie and passes it into the template `<meta>` tag and hidden form inputs. Every `POST`, `PUT`, and `DELETE` request must echo the matching token, verified using constant-time `secrets.compare_digest`.

9. **What is CSV formula injection and how do you prevent it?**
   Spreadsheet apps like Excel execute cells starting with `=`, `+`, `-`, or `@` as formulas. `sanitize_csv_cell()` prefixes such cells with a single quote (`'`) so they open safely as plain text.

10. **How is student attendance percentage calculated in Reports?**
    One class is counted per distinct `(date, subject)` pair that has at least one attendance record under the active filters. Percentage is `(classes_attended / total_classes) × 100`, rounded to 1 decimal place.
