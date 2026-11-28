"""跨所续学路由：可续学班次筛选、凭据、报名受理、免修与成绩更正。"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.services import continuation

router = APIRouter(prefix="/api/continuation", tags=["跨所续学"])


class ScoreCorrectionPayload(BaseModel):
    apprentice_id: int
    process: str
    original_class_id: int
    corrected_conclusion: str = "待补考"
    master_name: str = ""
    reason: str = ""


class EnrollmentPayload(BaseModel):
    apprentice_id: int
    class_id: int
    credential_id: int | None = None
    remark: str = ""


class ReasonPayload(BaseModel):
    reason: str = ""


def _raise_if_failed(result: dict[str, Any]) -> dict[str, Any]:
    if not result.get("ok"):
        raise HTTPException(status_code=400, detail=result.get("message", "操作失败"))
    return result


@router.get("/apprentice/{apprentice_id}/progress")
def apprentice_progress(apprentice_id: int) -> dict[str, Any]:
    """学徒已结课工序、未计入免修的考核和可用续学凭据。"""
    return _raise_if_failed(continuation.apprentice_progress(apprentice_id))


@router.get("/candidates")
def continuation_candidates(
    apprentice_id: int,
    workshop_id: int | None = Query(default=None),
    process: str | None = Query(default=None),
) -> dict[str, Any]:
    """按已结课工序筛出可直报名课程和可兑取的跨所续学凭据。"""
    return _raise_if_failed(
        continuation.continuation_candidates(
            apprentice_id=apprentice_id, workshop_id=workshop_id, process=process)
    )


@router.get("/classes/{class_id}/seats")
def class_seats(class_id: int) -> dict[str, Any]:
    """班次正式/候补席位快照。"""
    return continuation.seat_snapshot(class_id)


@router.get("/enrollments")
def list_enrollments(
    apprentice_id: int | None = Query(default=None),
    class_id: int | None = Query(default=None),
) -> dict[str, Any]:
    """报名、免修记录与成绩更正台账。"""
    return continuation.enrollments_for(apprentice_id=apprentice_id, class_id=class_id)


@router.post("/score-corrections")
def submit_score_correction(payload: ScoreCorrectionPayload) -> dict[str, Any]:
    """原班师傅递交成绩更正。"""
    return _raise_if_failed(continuation.submit_score_correction(
        apprentice_id=payload.apprentice_id,
        process=payload.process,
        original_class_id=payload.original_class_id,
        corrected_conclusion=payload.corrected_conclusion,
        master_name=payload.master_name,
        reason=payload.reason,
    ))


@router.post("/enrollments")
def submit_enrollment(payload: EnrollmentPayload) -> dict[str, Any]:
    """提交报名请求（凭据续学或直接报名）。"""
    return _raise_if_failed(continuation.submit_enrollment(
        apprentice_id=payload.apprentice_id,
        class_id=payload.class_id,
        credential_id=payload.credential_id,
        remark=payload.remark,
    ))


@router.post("/enrollments/{enrollment_id}/confirm")
def confirm_enrollment(enrollment_id: int) -> dict[str, Any]:
    """开课方确认报名并占用正式/候补席位。"""
    return _raise_if_failed(continuation.confirm_enrollment(enrollment_id))


@router.post("/enrollments/{enrollment_id}/cancel")
def cancel_enrollment(enrollment_id: int, payload: ReasonPayload | None = None) -> dict[str, Any]:
    """撤回或退班，释放席位并恢复凭据。"""
    return _raise_if_failed(
        continuation.cancel_enrollment(enrollment_id, (payload.reason if payload else ""))
    )


@router.post("/enrollments/{enrollment_id}/exemption")
def apply_exemption(enrollment_id: int) -> dict[str, Any]:
    """按续学凭据登记免修工序与下一段实操席位。

    免修失败属于业务结果（附带剩余席位供重新选择），因此返回 200 + ok=false。
    """
    return continuation.apply_exemption(enrollment_id)


@router.post("/classes/{class_id}/cancel")
def cancel_class(class_id: int, payload: ReasonPayload | None = None) -> dict[str, Any]:
    """取消班次，作废该班次续学凭据并释放席位。"""
    return _raise_if_failed(
        continuation.cancel_class(class_id, (payload.reason if payload else ""))
    )
