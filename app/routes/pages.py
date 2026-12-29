"""HTML page routes rendered with Jinja2 templates."""

from fastapi import APIRouter, Depends, Form, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import func
from sqlalchemy.orm import Session

import app.config as config
from app.auth import (
    clear_session_cookie,
    get_or_create_csrf_token,
    read_session_user,
    set_csrf_cookie,
    set_session_cookie,
    verify_admin_credentials,
    verify_csrf_token,
)
from app.database import get_db
from app.models import Attendance, Student

router = APIRouter()
templates = Jinja2Templates(directory="app/templates")


def _render_with_csrf(
    request: Request,
    template_name: str,
    context: dict,
    status_code: int = status.HTTP_200_OK,
) -> HTMLResponse:
    """Render a Jinja2 template and ensure the CSRF cookie is set."""
    csrf_token, is_new = get_or_create_csrf_token(request)
    merged_context = {
        "request": request,
        "csrf_token": csrf_token,
        "app_timezone": config.APP_TIMEZONE,
        "face_threshold": config.FACE_MATCH_THRESHOLD,
        "consecutive_frames": config.CONSECUTIVE_FRAMES_REQUIRED,
        "admin_user": read_session_user(request),
        **context,
    }
    response = templates.TemplateResponse(
        request=request,
        name=template_name,
        context=merged_context,
        status_code=status_code,
    )
    if is_new:
        set_csrf_cookie(response, csrf_token)
    return response


def _redirect_to_login() -> RedirectResponse:
    return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)


@router.get("/login", response_class=HTMLResponse)
def login_page(request: Request):
    """Render admin login page or redirect if already signed in."""
    if read_session_user(request):
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    return _render_with_csrf(request, "login.html", {"error": None, "username": ""})


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    username: str = Form(...),
    password: str = Form(...),
    csrf_token: str = Form(...),
):
    """Validate CSRF token and admin credentials, then issue a session cookie."""
    try:
        verify_csrf_token(request, submitted_token=csrf_token)
    except Exception:
        return _render_with_csrf(
            request,
            "login.html",
            {"error": "Security token expired. Please try signing in again.", "username": username},
            status_code=status.HTTP_403_FORBIDDEN,
        )

    if not verify_admin_credentials(username, password):
        return _render_with_csrf(
            request,
            "login.html",
            {"error": "Invalid username or password.", "username": username},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )

    response = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    set_session_cookie(response, config.ADMIN_USERNAME)
    new_csrf, _ = get_or_create_csrf_token(request)
    set_csrf_cookie(response, new_csrf)
    return response


@router.post("/logout")
def logout_submit(request: Request, csrf_token: str = Form(...)):
    """Clear the admin session cookie after validating the CSRF token."""
    verify_csrf_token(request, submitted_token=csrf_token)
    response = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    clear_session_cookie(response)
    return response


@router.get("/", response_class=HTMLResponse)
def dashboard_page(request: Request, db: Session = Depends(get_db)):
    """Dashboard showing today's attendance KPIs and the 10 most recent check-ins."""
    if not read_session_user(request):
        return _redirect_to_login()

    today = config.today_str()
    total_students = db.query(func.count(Student.id)).scalar() or 0
    present_today = (
        db.query(func.count(func.distinct(Attendance.student_id)))
        .filter(Attendance.date == today)
        .scalar()
        or 0
    )
    absent_today = max(total_students - present_today, 0)
    percentage = round((present_today / total_students) * 100, 1) if total_students > 0 else 0.0

    recent_checkins = (
        db.query(Attendance, Student)
        .join(Student, Attendance.student_id == Student.id)
        .order_by(Attendance.date.desc(), Attendance.time.desc(), Attendance.id.desc())
        .limit(10)
        .all()
    )

    return _render_with_csrf(
        request,
        "dashboard.html",
        {
            "active_page": "dashboard",
            "today": today,
            "total_students": total_students,
            "present_today": present_today,
            "absent_today": absent_today,
            "percentage": percentage,
            "recent_checkins": recent_checkins,
        },
    )


@router.get("/register", response_class=HTMLResponse)
def register_page(request: Request):
    """Student registration page with live webcam 3-sample capture."""
    if not read_session_user(request):
        return _redirect_to_login()
    return _render_with_csrf(
        request,
        "register.html",
        {
            "active_page": "register",
            "default_department": config.DEFAULT_DEPARTMENT,
            "departments": config.PREDEFINED_DEPARTMENTS,
        },
    )


@router.get("/attendance", response_class=HTMLResponse)
def attendance_page(request: Request, db: Session = Depends(get_db)):
    """Live webcam attendance marking page."""
    if not read_session_user(request):
        return _redirect_to_login()

    db_subjects = [
        row[0]
        for row in db.query(Attendance.subject).distinct().order_by(Attendance.subject.asc()).all()
    ]
    all_subjects = sorted(set(config.PREDEFINED_SUBJECTS) | set(db_subjects))
    return _render_with_csrf(
        request,
        "attendance.html",
        {
            "active_page": "attendance",
            "today": config.today_str(),
            "existing_subjects": all_subjects,
        },
    )


@router.get("/students", response_class=HTMLResponse)
def students_page(request: Request):
    """Student management page (search, edit, delete)."""
    if not read_session_user(request):
        return _redirect_to_login()
    return _render_with_csrf(
        request,
        "students.html",
        {
            "active_page": "students",
            "departments": config.PREDEFINED_DEPARTMENTS,
        },
    )


@router.get("/reports", response_class=HTMLResponse)
def reports_page(request: Request, db: Session = Depends(get_db)):
    """Attendance reports page with filters, percentages, deletion, and CSV export."""
    if not read_session_user(request):
        return _redirect_to_login()

    db_subjects = [
        row[0]
        for row in db.query(Attendance.subject).distinct().order_by(Attendance.subject.asc()).all()
    ]
    all_subjects = sorted(set(config.PREDEFINED_SUBJECTS) | set(db_subjects))
    return _render_with_csrf(
        request,
        "reports.html",
        {
            "active_page": "reports",
            "today": config.today_str(),
            "subjects": all_subjects,
        },
    )
