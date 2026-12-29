"""Pydantic schemas for strict server-side request and payload validation."""

import math
from typing import List

from pydantic import BaseModel, Field, field_validator

from app.config import DEFAULT_DEPARTMENT, DESCRIPTOR_LENGTH, FACE_MATCH_THRESHOLD


def validate_descriptor(values: List[float]) -> List[float]:
    """Ensure a face descriptor has exactly 128 finite numeric elements."""
    if not isinstance(values, list) or len(values) != DESCRIPTOR_LENGTH:
        raise ValueError(f"Face descriptor must contain exactly {DESCRIPTOR_LENGTH} numbers.")
    cleaned: List[float] = []
    for item in values:
        if isinstance(item, bool) or not isinstance(item, (int, float)):
            raise ValueError("Face descriptor must contain only numeric values.")
        num = float(item)
        if not math.isfinite(num):
            raise ValueError("Face descriptor values must be finite numbers.")
        cleaned.append(num)
    return cleaned


class StudentCreate(BaseModel):
    roll_no: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=120)
    department: str = Field(default=DEFAULT_DEPARTMENT, min_length=1, max_length=80)
    semester: int = Field(..., ge=1, le=10)
    face_descriptor: List[float]

    @field_validator("roll_no", "name", "department")
    @classmethod
    def strip_and_require(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace only.")
        return stripped

    @field_validator("roll_no")
    @classmethod
    def normalize_roll(cls, value: str) -> str:
        return value.upper()

    @field_validator("face_descriptor")
    @classmethod
    def check_descriptor(cls, value: List[float]) -> List[float]:
        return validate_descriptor(value)


class StudentUpdate(BaseModel):
    roll_no: str = Field(..., min_length=1, max_length=50)
    name: str = Field(..., min_length=1, max_length=120)
    department: str = Field(..., min_length=1, max_length=80)
    semester: int = Field(..., ge=1, le=10)

    @field_validator("roll_no", "name", "department")
    @classmethod
    def strip_and_require(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Field cannot be empty or whitespace only.")
        return stripped

    @field_validator("roll_no")
    @classmethod
    def normalize_roll(cls, value: str) -> str:
        return value.upper()


class AttendanceMark(BaseModel):
    student_id: int = Field(..., gt=0)
    subject: str = Field(..., min_length=1, max_length=120)
    distance: float = Field(..., ge=0.0, lt=FACE_MATCH_THRESHOLD)

    @field_validator("subject")
    @classmethod
    def strip_subject(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Subject cannot be empty.")
        return stripped

    @field_validator("distance")
    @classmethod
    def check_finite_distance(cls, value: float) -> float:
        if not math.isfinite(value):
            raise ValueError("Distance must be a finite number.")
        return float(value)
