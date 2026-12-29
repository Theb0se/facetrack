"""JSON API, CSV export, and health check routes."""

import csv
import io
import math
from typing import Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.config as config
from app.auth import require_api_admin, require_api_csrf
from app.database import get_db
from app.models import Attendance, Student
from app.schemas import AttendanceMark, StudentCreate, StudentUpdate

router = APIRouter()


def euclidean_distance(vec_a: List[float], vec_b: List[float]) -> float:
    """Compute Euclidean (L2) distance between two 128-d face descriptors."""
    return math.sqrt(sum((a - b) ** 2 for a, b in zip(vec_a, vec_b)))


def sanitize_csv_cell(value: object) -> str:
    """Prevent CSV formula injection in spreadsheet apps (Excel, Sheets, Calc).

    Any value starting with '=', '+', '-', '@', tab, or carriage return is
    prefixed with a single quote so it is treated strictly as literal text.
    """
    text = "" if value is None else str(value)
    if text and text[0] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + text
    return text


def _serialize_student(student: Student, include_descriptor: bool = False) -> dict:
    data = {
        "id": student.id,
        "roll_no": student.roll_no,
        "name": student.name,
        "department": student.department,
        "semester": student.semester,
        "created_at": student.created_at.isoformat() if student.created_at else None,
    }
    if include_descriptor:
        data["face_descriptor"] = student.face_descriptor
    return data


def _build_filtered_attendance_query(
    db: Session,
    start_date: Optional[str],
    end_date: Optional[str],
    subject: Optional[str],
    roll_no: Optional[str],
):
    query = db.query(Attendance, Student).join(Student, Attendance.student_id == Student.id)
    if start_date:
        query = query.filter(Attendance.date >= start_date)
    if end_date:
        query = query.filter(Attendance.date <= end_date)
    if subject:
        query = query.filter(Attendance.subject == subject.strip())
    if roll_no:
        pattern = f"%{roll_no.strip().upper()}%"
        query = query.filter(func.upper(Student.roll_no).like(pattern))
    return query


@router.get("/health")
def health_check():
    """Public health check endpoint used by Render."""
    return {"status": "ok", "timezone": config.APP_TIMEZONE}


@router.get("/api/dashboard")
def get_dashboard(
    _admin: str = Depends(require_api_admin),
    db: Session = Depends(get_db),
):
    """Return live dashboard KPIs and the 10 most recent check-ins."""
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

    recent_rows = (
        db.query(Attendance, Student)
        .join(Student, Attendance.student_id == Student.id)
        .order_by(Attendance.date.desc(), Attendance.time.desc(), Attendance.id.desc())
        .limit(10)
        .all()
    )
    recent = [
        {
            "id": att.id,
            "roll_no": stu.roll_no,
            "name": stu.name,
            "subject": att.subject,
            "date": att.date,
            "time": att.time,
            "distance": round(att.distance, 4),
        }
        for att, stu in recent_rows
    ]
    return {
        "date": today,
        "total_students": total_students,
        "present_today": present_today,
        "absent_today": absent_today,
        "percentage": percentage,
        "recent": recent,
    }


@router.get("/api/students")
def list_students(
    q: Optional[str] = Query(default=None, max_length=120),
    include_descriptors: bool = Query(default=False),
    _admin: str = Depends(require_api_admin),
    db: Session = Depends(get_db),
):
    """List registered students with optional search query."""
    query = db.query(Student)
    if q and q.strip():
        term = f"%{q.strip()}%"
        query = query.filter(
            or_(
                Student.roll_no.ilike(term),
                Student.name.ilike(term),
                Student.department.ilike(term),
            )
        )
    students = query.order_by(Student.roll_no.asc()).all()
    return [_serialize_student(s, include_descriptor=include_descriptors) for s in students]


@router.post("/api/students", status_code=status.HTTP_201_CREATED)
def register_student(
    payload: StudentCreate,
    _admin: str = Depends(require_api_admin),
    _csrf: None = Depends(require_api_csrf),
    db: Session = Depends(get_db),
):
    """Register a new student after checking duplicate roll number and face match."""
    existing_roll = db.query(Student).filter(Student.roll_no == payload.roll_no).first()
    if existing_roll:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Roll number '{payload.roll_no}' is already registered.",
        )

    # Compare the new averaged 128-d descriptor against every stored student face.
    # A distance strictly below 0.5 indicates the same person is already enrolled.
    for student in db.query(Student).all():
        dist = euclidean_distance(payload.face_descriptor, student.face_descriptor)
        if dist < config.FACE_MATCH_THRESHOLD:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=(
                    f"This face matches an already registered student: "
                    f"{student.name} ({student.roll_no}), distance {dist:.3f}."
                ),
            )

    new_student = Student(
        roll_no=payload.roll_no,
        name=payload.name,
        department=payload.department,
        semester=payload.semester,
        face_descriptor=payload.face_descriptor,
        created_at=config.now_local(),
    )
    db.add(new_student)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Roll number '{payload.roll_no}' is already registered.",
        )
    db.refresh(new_student)
    return _serialize_student(new_student)


@router.put("/api/students/{student_id}")
def update_student(
    student_id: int,
    payload: StudentUpdate,
    _admin: str = Depends(require_api_admin),
    _csrf: None = Depends(require_api_csrf),
    db: Session = Depends(get_db),
):
    """Update a student's metadata (roll number, name, department, semester)."""
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    conflict = (
        db.query(Student)
        .filter(Student.roll_no == payload.roll_no, Student.id != student_id)
        .first()
    )
    if conflict:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Roll number '{payload.roll_no}' is already assigned to another student.",
        )

    student.roll_no = payload.roll_no
    student.name = payload.name
    student.department = payload.department
    student.semester = payload.semester
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Roll number '{payload.roll_no}' is already in use.",
        )
    db.refresh(student)
    return _serialize_student(student)


@router.delete("/api/students/{student_id}")
def delete_student(
    student_id: int,
    _admin: str = Depends(require_api_admin),
    _csrf: None = Depends(require_api_csrf),
    db: Session = Depends(get_db),
):
    """Delete a student and cascade-delete all their attendance records."""
    student = db.query(Student).filter(Student.id == student_id).first()
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")
    db.delete(student)
    db.commit()
    return {"deleted": True, "id": student_id}


@router.post("/api/attendance/mark")
def mark_attendance(
    payload: AttendanceMark,
    _admin: str = Depends(require_api_admin),
    _csrf: None = Depends(require_api_csrf),
    db: Session = Depends(get_db),
):
    """Mark attendance for a recognized student using APP_TIMEZONE date and time."""
    student = db.query(Student).filter(Student.id == payload.student_id).first()
    if not student:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Student not found.")

    today = config.today_str()
    now_time = config.time_str()

    # Check if already marked for (student_id, date, subject).
    existing = (
        db.query(Attendance)
        .filter(
            Attendance.student_id == student.id,
            Attendance.date == today,
            Attendance.subject == payload.subject,
        )
        .first()
    )
    if existing:
        return {
            "status": "already_marked",
            "message": f"{student.name} ({student.roll_no}) — Already marked today",
            "student": _serialize_student(student),
            "record": {
                "id": existing.id,
                "subject": existing.subject,
                "date": existing.date,
                "time": existing.time,
                "distance": round(existing.distance, 4),
            },
        }

    record = Attendance(
        student_id=student.id,
        subject=payload.subject,
        date=today,
        time=now_time,
        distance=round(payload.distance, 6),
    )
    db.add(record)
    try:
        db.commit()
    except IntegrityError:
        # Handles race conditions when two requests arrive simultaneously.
        db.rollback()
        existing = (
            db.query(Attendance)
            .filter(
                Attendance.student_id == student.id,
                Attendance.date == today,
                Attendance.subject == payload.subject,
            )
            .first()
        )
        return {
            "status": "already_marked",
            "message": f"{student.name} ({student.roll_no}) — Already marked today",
            "student": _serialize_student(student),
            "record": {
                "id": existing.id if existing else None,
                "subject": payload.subject,
                "date": today,
                "time": existing.time if existing else now_time,
                "distance": round(existing.distance if existing else payload.distance, 4),
            },
        }
    db.refresh(record)
    return {
        "status": "marked",
        "message": f"{student.name} ({student.roll_no}) — Marked",
        "student": _serialize_student(student),
        "record": {
            "id": record.id,
            "subject": record.subject,
            "date": record.date,
            "time": record.time,
            "distance": round(record.distance, 4),
        },
    }


@router.get("/api/reports")
def get_reports(
    start_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    subject: Optional[str] = Query(default=None, max_length=120),
    roll_no: Optional[str] = Query(default=None, max_length=50),
    _admin: str = Depends(require_api_admin),
    db: Session = Depends(get_db),
):
    """Return filtered daily attendance logs and student-wise percentages."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date cannot be after end date.",
        )

    rows = (
        _build_filtered_attendance_query(db, start_date, end_date, subject, roll_no)
        .order_by(Attendance.date.desc(), Attendance.time.desc(), Attendance.id.desc())
        .all()
    )

    daily_log = [
        {
            "id": att.id,
            "student_id": stu.id,
            "roll_no": stu.roll_no,
            "name": stu.name,
            "department": stu.department,
            "semester": stu.semester,
            "subject": att.subject,
            "date": att.date,
            "time": att.time,
            "distance": round(att.distance, 4),
        }
        for att, stu in rows
    ]

    # Count one class for each distinct (date, subject) with at least one attendance record.
    distinct_class_query = db.query(Attendance.date, Attendance.subject)
    if start_date:
        distinct_class_query = distinct_class_query.filter(Attendance.date >= start_date)
    if end_date:
        distinct_class_query = distinct_class_query.filter(Attendance.date <= end_date)
    if subject:
        distinct_class_query = distinct_class_query.filter(Attendance.subject == subject.strip())
    total_classes = len(distinct_class_query.distinct().all())

    # Map student_id -> set of (date, subject) attended in the filtered set.
    attended_map: Dict[int, set] = {}
    for att, _stu in rows:
        attended_map.setdefault(att.student_id, set()).add((att.date, att.subject))

    students_query = db.query(Student)
    if roll_no:
        students_query = students_query.filter(
            func.upper(Student.roll_no).like(f"%{roll_no.strip().upper()}%")
        )
    students = students_query.order_by(Student.roll_no.asc()).all()

    summary = []
    for stu in students:
        attended = len(attended_map.get(stu.id, set()))
        pct = round((attended / total_classes) * 100, 1) if total_classes > 0 else 0.0
        summary.append(
            {
                "student_id": stu.id,
                "roll_no": stu.roll_no,
                "name": stu.name,
                "department": stu.department,
                "semester": stu.semester,
                "classes_attended": attended,
                "total_classes": total_classes,
                "percentage": pct,
            }
        )

    db_subjects = [
        r[0]
        for r in db.query(Attendance.subject).distinct().order_by(Attendance.subject.asc()).all()
    ]
    subjects_list = sorted(set(config.PREDEFINED_SUBJECTS) | set(db_subjects))

    return {
        "total_classes": total_classes,
        "daily_log": daily_log,
        "student_summary": summary,
        "subjects": subjects_list,
    }


@router.delete("/api/attendance/{attendance_id}")
def delete_attendance_entry(
    attendance_id: int,
    _admin: str = Depends(require_api_admin),
    _csrf: None = Depends(require_api_csrf),
    db: Session = Depends(get_db),
):
    """Delete a single erroneous attendance entry."""
    record = db.query(Attendance).filter(Attendance.id == attendance_id).first()
    if not record:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Attendance record not found."
        )
    db.delete(record)
    db.commit()
    return {"deleted": True, "id": attendance_id}


@router.get("/api/reports/export")
def export_reports_csv(
    start_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    end_date: Optional[str] = Query(default=None, pattern=r"^\d{4}-\d{2}-\d{2}$"),
    subject: Optional[str] = Query(default=None, max_length=120),
    roll_no: Optional[str] = Query(default=None, max_length=50),
    _admin: str = Depends(require_api_admin),
    db: Session = Depends(get_db),
):
    """Export filtered attendance logs as a formula-safe CSV file."""
    if start_date and end_date and start_date > end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Start date cannot be after end date.",
        )

    rows = (
        _build_filtered_attendance_query(db, start_date, end_date, subject, roll_no)
        .order_by(Attendance.date.desc(), Attendance.time.desc(), Attendance.id.desc())
        .all()
    )

    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(["Date", "Time", "Roll No", "Name", "Department", "Semester", "Subject", "Distance"])
    for att, stu in rows:
        writer.writerow(
            [
                sanitize_csv_cell(att.date),
                sanitize_csv_cell(att.time),
                sanitize_csv_cell(stu.roll_no),
                sanitize_csv_cell(stu.name),
                sanitize_csv_cell(stu.department),
                sanitize_csv_cell(stu.semester),
                sanitize_csv_cell(att.subject),
                sanitize_csv_cell(f"{att.distance:.4f}"),
            ]
        )

    filename = f"attendance_report_{config.today_str()}.csv"
    return StreamingResponse(
        iter([buffer.getvalue()]),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )
