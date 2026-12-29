"""Application configuration loaded from environment variables."""

import os
from datetime import datetime
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

load_dotenv()

SQLITE_PATH: str = os.getenv("SQLITE_PATH", "./attendance.db")
ADMIN_USERNAME: str = os.getenv("ADMIN_USERNAME", "admin")
ADMIN_PASSWORD: str = os.getenv("ADMIN_PASSWORD", "admin123")
SECRET_KEY: str = os.getenv("SECRET_KEY", "dev-only-insecure-secret-change-in-production")
APP_TIMEZONE: str = os.getenv("APP_TIMEZONE", "Asia/Kolkata")
SESSION_COOKIE_SECURE: bool = os.getenv("SESSION_COOKIE_SECURE", "false").lower() in (
    "1",
    "true",
    "yes",
)

# Matching threshold shared between client and server (Euclidean distance in 128-d space).
FACE_MATCH_THRESHOLD: float = 0.5
DESCRIPTOR_LENGTH: int = 128
CONSECUTIVE_FRAMES_REQUIRED: int = 3
DEFAULT_DEPARTMENT: str = "MCA"

# Predefined academic classes / departments shown in registration and edit forms.
PREDEFINED_DEPARTMENTS: list[str] = [
    "MCA",
    "BCA",
    "B.Tech",
    "M.Tech",
    "B.Sc CS",
    "M.Sc CS",
    "BBA",
    "MBA",
    "B.Com",
    "M.Com",
]

# Predefined subjects available immediately when taking attendance or filtering reports.
PREDEFINED_SUBJECTS: list[str] = [
    "Artificial Intelligence",
    "Cloud Computing",
    "Computer Networks",
    "Computer Organization",
    "Cyber Security",
    "Data Science",
    "Data Structures & Algorithms",
    "Database Management Systems",
    "Java Programming",
    "Machine Learning",
    "Mobile App Development",
    "Operating Systems",
    "Python Programming",
    "Software Engineering",
    "Web Technologies",
]

SESSION_COOKIE_NAME: str = "facetrack_session"
CSRF_COOKIE_NAME: str = "facetrack_csrf"
CSRF_HEADER_NAME: str = "X-CSRF-Token"
SESSION_MAX_AGE_SECONDS: int = 60 * 60 * 8  # 8 hours


def get_timezone() -> ZoneInfo:
    """Return the configured ZoneInfo object."""
    return ZoneInfo(APP_TIMEZONE)


def now_local() -> datetime:
    """Return the current timezone-aware datetime in APP_TIMEZONE."""
    return datetime.now(get_timezone())


def today_str() -> str:
    """Return today's date string (YYYY-MM-DD) in APP_TIMEZONE."""
    return now_local().strftime("%Y-%m-%d")


def time_str() -> str:
    """Return the current time string (HH:MM:SS) in APP_TIMEZONE."""
    return now_local().strftime("%H:%M:%S")
