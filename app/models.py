"""SQLAlchemy ORM models for students and attendance records."""

from datetime import datetime
from typing import List

from sqlalchemy import (
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.config import DEFAULT_DEPARTMENT, now_local
from app.database import Base


class Student(Base):
    """Registered student profile with an averaged 128-d face descriptor."""

    __tablename__ = "students"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    # Roll number uniquely identifies a student across the system.
    roll_no: Mapped[str] = mapped_column(String(50), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    department: Mapped[str] = mapped_column(String(80), nullable=False, default=DEFAULT_DEPARTMENT)
    semester: Mapped[int] = mapped_column(Integer, nullable=False)
    # JSON array of 128 floating-point values averaged from 3 webcam face captures.
    face_descriptor: Mapped[List[float]] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=now_local,
    )

    # Cascade delete removes all attendance rows when a student is deleted.
    # Requires PRAGMA foreign_keys=ON in SQLite (configured in database.py).
    attendance_records: Mapped[List["Attendance"]] = relationship(
        "Attendance",
        back_populates="student",
        cascade="all, delete-orphan",
        passive_deletes=True,
    )


class Attendance(Base):
    """Single attendance check-in for a student, subject, and calendar date."""

    __tablename__ = "attendance"
    # Prevents duplicate check-ins for the same student in the same subject on the same day.
    __table_args__ = (
        UniqueConstraint(
            "student_id",
            "date",
            "subject",
            name="uq_attendance_student_date_subject",
        ),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    student_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("students.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    subject: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    date: Mapped[str] = mapped_column(String(10), nullable=False, index=True)  # YYYY-MM-DD
    time: Mapped[str] = mapped_column(String(8), nullable=False)  # HH:MM:SS
    # Euclidean distance between the live frame descriptor and the stored descriptor (< 0.5).
    distance: Mapped[float] = mapped_column(Float, nullable=False)

    student: Mapped["Student"] = relationship("Student", back_populates="attendance_records")
