"""跨所续学服务：可续学班次筛选、续学凭据兑取、报名受理、免修登记与成绩更正。

业务约束集中在这里：
- 只有原班次「已完成」且「合格」的工序才计入免修条件；
- 一张续学凭据只能兑取对应学徒在指定班次的一席；
- 报名受理未确认前可以撤回，确认后才占用正式/候补席位；
- 班次取消后不再接受该班次的续学凭据，退回的席位自动回到候选池。
"""
from __future__ import annotations

from typing import Any

from app.store import store

PROCESS = "apprentice_process"
CREDENTIAL = "continuation_credential"
ENROLLMENT = "continuation_enrollment"
EXEMPTION = "exemption_record"
CORRECTION = "score_correction"

PLAN = "training_plan"
CLASS_CANCELED = "已取消"

ENROLL_PENDING = "受理中"
ENROLL_CONFIRMED = "已确认"
ENROLL_CANCELED = "已取消"
ENROLL_VOID = "已失效"

SEAT_FORMAL = "正式"
SEAT_WAIT = "候补"


# ── 基础读取 ────────────────────────────────────────────────────

def _int(value: Any, default: int = 0) -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def _process_list(value: Any) -> list[str]:
    """工序字段既可能是顿号分隔的字符串，也可能是列表。"""
    if isinstance(value, list):
        raw = value
    else:
        raw = str(value or "").replace("，", "、").replace(",", "、").replace("/", "、").split("、")
    return [str(item).strip() for item in raw if str(item).strip()]


def _plan(class_id: int) -> dict[str, Any] | None:
    return store.find(PLAN, class_id)


def _apprentice(apprentice_id: int) -> dict[str, Any] | None:
    return store.find("apprentice", apprentice_id)


def _credential(credential_id: int) -> dict[str, Any] | None:
    return store.domain_find(CREDENTIAL, credential_id)


def _enrollment(enrollment_id: int) -> dict[str, Any] | None:
    return store.domain_find(ENROLLMENT, enrollment_id)


def _is_class_canceled(plan: dict[str, Any] | None) -> bool:
    return bool(plan) and str(plan.get("班次状态") or "") == CLASS_CANCELED


def seat_snapshot(class_id: int) -> dict[str, Any]:
    """返回班次席位快照；正式席位与候补席位分开统计。"""
    plan = _plan(class_id)
    if plan is None:
        return {
            "班次ID": class_id, "班次名称": "", "存在": False, "班次状态": "不存在",
            "席位总数": 0, "已占席位": 0, "正式剩余": 0,
            "候补上限": 0, "候补已占": 0, "候补剩余": 0,
        }
    total = _int(plan.get("席位总数"))
    occupied = _int(plan.get("已占席位"))
    wait_cap = _int(plan.get("候补上限"))
    wait_used = _int(plan.get("候补已占"))
    return {
        "班次ID": class_id,
        "班次名称": plan.get("课程名称", ""),
        "传习所ID": plan.get("传习所ID"),
        "传习所名称": plan.get("传习所名称", ""),
        "存在": True,
        "班次状态": plan.get("班次状态") or "开放",
        "席位总数": total,
        "已占席位": occupied,
        "正式剩余": max(total - occupied, 0),
        "候补上限": wait_cap,
        "候补已占": wait_used,
        "候补剩余": max(wait_cap - wait_used, 0),
    }


# ── 已结课工序与免修资格 ────────────────────────────────────────

def completed_processes(apprentice_id: int, original_class_id: int | None = None) -> list[dict[str, Any]]:
    """学徒在原班次已完成且合格的工序，才算计入免修条件。"""
    rows = []
    for row in store.domain_rows(PROCESS):
        if _int(row.get("学徒ID")) != apprentice_id:
            continue
        if original_class_id is not None and _int(row.get("原班次ID")) != original_class_id:
            continue
        rows.append(row)
    return rows


def exemptible_processes(apprentice_id: int, original_class_id: int | None = None) -> list[str]:
    """真正能计入免修的工序：已完成 + 结论合格 + 计入免修标记。"""
    names: list[str] = []
    for row in completed_processes(apprentice_id, original_class_id):
        if str(row.get("考核状态")) != "已完成":
            continue
        if str(row.get("考核结论")) != "合格":
            continue
        if not row.get("计入免修"):
            continue
        name = str(row.get("工序") or "")
        if name and name not in names:
            names.append(name)
    return names


def apprentice_progress(apprentice_id: int) -> dict[str, Any]:
    """学徒培养页的工序进度：哪些已结课、哪些还在复核、哪些不能免修。"""
    apprentice = _apprentice(apprentice_id)
    if apprentice is None:
        return {"ok": False, "message": f"学徒 {apprentice_id} 不存在"}

    processes = []
    for row in completed_processes(apprentice_id):
        qualified = (
            str(row.get("考核状态")) == "已完成"
            and str(row.get("考核结论")) == "合格"
            and bool(row.get("计入免修"))
        )
        if qualified:
            reason = "已完成考核，可计入免修"
        elif str(row.get("考核状态")) == "待复核":
            reason = "考核仍在复核，暂不计入免修"
        elif str(row.get("考核状态")) == "待补考":
            reason = "考核结论为待补考，不计入免修"
        else:
            reason = "考核未完成，不计入免修"
        processes.append({**row, "可免修": qualified, "说明": reason})

    credentials = []
    for cred in store.domain_rows(CREDENTIAL):
        if _int(cred.get("学徒ID")) != apprentice_id:
            continue
        credentials.append({
            "凭据ID": cred.get("id"),
            "凭据编号": cred.get("凭据编号"),
            "原班次ID": cred.get("原班次ID"),
            "原班次名称": cred.get("原班次名称"),
            "指定班次ID": cred.get("指定班次ID"),
            "指定班次名称": cred.get("指定班次名称"),
            "开课传习所名称": cred.get("开课传习所名称"),
            "可兑工序": list(cred.get("可兑工序") or []),
            "签发状态": cred.get("签发状态"),
            "兑取状态": cred.get("兑取状态"),
        })

    return {
        "ok": True,
        "学徒ID": apprentice_id,
        "学徒姓名": apprentice.get("学徒姓名", ""),
        "原班次": apprentice.get("学习阶段", ""),
        "已结课工序": exemptible_processes(apprentice_id),
        "工序": processes,
        "续学凭据": credentials,
    }


# ── 可续学班次筛选 ──────────────────────────────────────────────

def _credential_option(cred: dict[str, Any], plan: dict[str, Any], exemptible: list[str]) -> dict[str, Any]:
    """把一张凭据折算成开课方看到的候选席位。

    凭据能不能兑取，只看凭据本身和席位；可兑工序是否已达到免修条件单独提示，
    因为报名受理与免修登记是两个环节：先受理报名，确认席位后再核免修。
    """
    cred_processes = _process_list(cred.get("可兑工序"))
    matched = [name for name in cred_processes if name in exemptible]
    blockers: list[str] = []

    if _is_class_canceled(plan):
        blockers.append("班次已取消，不再接受该班次的续学凭据")
    if str(cred.get("签发状态")) != "已签发":
        blockers.append("凭据已作废")
    if str(cred.get("兑取状态")) == "已兑取":
        blockers.append("凭据已兑取，不能重复占用席位")
    if _int(cred.get("指定班次ID")) != _int(plan.get("id")):
        blockers.append("凭据指定班次与当前班次不符")

    seats = seat_snapshot(_int(plan.get("id")))
    if seats["正式剩余"] <= 0 and seats["候补剩余"] <= 0:
        blockers.append(f"{plan.get('课程名称', '班次')}正式席位与候补席位均已占满")

    unqualified = [name for name in cred_processes if name not in exemptible]
    exemption_note = ""
    if unqualified:
        exemption_note = (
            f"可兑工序（{'、'.join(unqualified)}）尚未在原班次完成合格考核，"
            "可先报名，但登记免修会失败"
        )

    return {
        "凭据ID": cred.get("id"),
        "凭据编号": cred.get("凭据编号"),
        "学徒ID": cred.get("学徒ID"),
        "学徒姓名": cred.get("学徒姓名"),
        "原班次名称": cred.get("原班次名称"),
        "原传习所名称": cred.get("原传习所名称"),
        "开课传习所名称": cred.get("开课传习所名称"),
        "指定班次ID": cred.get("指定班次ID"),
        "指定班次名称": cred.get("指定班次名称"),
        "可兑工序": cred_processes,
        "达到免修条件的工序": matched,
        "未达免修条件的工序": unqualified,
        "免修提示": exemption_note,
        "签发状态": cred.get("签发状态"),
        "兑取状态": cred.get("兑取状态"),
        "可兑取": not blockers,
        "不可兑原因": "；".join(blockers),
        "席位": seats,
    }


def continuation_candidates(
    apprentice_id: int,
    workshop_id: int | None = None,
    process: str | None = None,
) -> dict[str, Any]:
    """按学徒已结课工序筛出可续学班次。

    返回值把「可直报名的课程」和「跨所续学凭据」分成两组交给开课方：
    前者不需要凭据，后者只能兑取对应学徒在指定班次的一席。
    """
    apprentice = _apprentice(apprentice_id)
    if apprentice is None:
        return {"ok": False, "message": f"学徒 {apprentice_id} 不存在"}

    exemptible = exemptible_processes(apprentice_id)
    if process:
        if process not in exemptible:
            return {
                "ok": False,
                "message": f"工序「{process}」未在原班次完成合格考核，不能作为续学筛选条件",
                "已结课工序": exemptible,
            }
        exemptible = [process]

    direct_courses: list[dict[str, Any]] = []
    credential_options: list[dict[str, Any]] = []
    skipped: list[dict[str, Any]] = []

    for plan in store.rows(PLAN):
        if str(plan.get("班次状态") or "") == CLASS_CANCELED:
            continue
        if workshop_id is not None and _int(plan.get("传习所ID")) != workshop_id:
            continue

        class_processes = _process_list(plan.get("工序"))
        matched = [name for name in class_processes if name in exemptible]

        seats = seat_snapshot(_int(plan.get("id")))
        direct = str(plan.get("可直报名") or "") == "是"
        direct_open = direct and seats["正式剩余"] > 0

        options = [
            _credential_option(cred, plan, exemptible)
            for cred in store.domain_rows(CREDENTIAL)
            if _int(cred.get("学徒ID")) == apprentice_id
            and _int(cred.get("指定班次ID")) == _int(plan.get("id"))
        ]
        if process:
            # 按工序筛选时，只保留真的能兑该工序的凭据。
            options = [option for option in options if process in option["可兑工序"]]

        if not matched and not options:
            continue

        base = {
            "班次ID": plan.get("id"),
            "班次名称": plan.get("课程名称", ""),
            "传习所ID": plan.get("传习所ID"),
            "传习所名称": plan.get("传习所名称", ""),
            "授课师傅": plan.get("授课师傅", ""),
            "培训周期": plan.get("培训周期", ""),
            "班次工序": class_processes,
            "匹配工序": matched,
            "可直报名": direct,
            "可续学": str(plan.get("可续学") or "") == "是",
            "席位": seats,
        }

        if direct_open:
            direct_courses.append({**base, "报名方式": "直接报名", "可报名": True, "不可报名原因": ""})
        elif direct:
            skipped.append({**base, "原因": "正式席位已满，无法直接报名"})

        for option in options:
            if option["可兑取"]:
                credential_options.append({**base, "报名方式": "跨所续学凭据", **option})
            else:
                skipped.append({
                    "班次ID": plan.get("id"),
                    "班次名称": plan.get("课程名称", ""),
                    "凭据编号": option["凭据编号"],
                    "原因": option["不可兑原因"],
                    "席位": option["席位"],
                })

    return {
        "ok": True,
        "学徒ID": apprentice_id,
        "学徒姓名": apprentice.get("学徒姓名", ""),
        "筛选工序": exemptible,
        "直接报名": direct_courses,
        "续学凭据": credential_options,
        "未开放": skipped,
    }


# ── 成绩更正 ────────────────────────────────────────────────────

def submit_score_correction(
    apprentice_id: int,
    process: str,
    original_class_id: int,
    corrected_conclusion: str = "待补考",
    master_name: str = "",
    reason: str = "",
) -> dict[str, Any]:
    """原班师傅对已送复核的考核递交成绩更正。

    更正生效后，该工序立刻退出免修条件；已受理但未确认的报名不受影响，
    但随后申请免修会因工序不合格而失败。
    """
    apprentice = _apprentice(apprentice_id)
    if apprentice is None:
        return {"ok": False, "message": f"学徒 {apprentice_id} 不存在"}

    target = None
    for row in completed_processes(apprentice_id, original_class_id):
        if str(row.get("工序")) == process:
            target = row
            break
    if target is None:
        return {"ok": False, "message": f"学徒 {apprentice.get('学徒姓名')} 在原班次没有「{process}」考核记录"}

    if str(target.get("考核状态")) not in ("待复核", "已完成"):
        return {"ok": False, "message": f"「{process}」当前考核状态为「{target.get('考核状态')}」，不能递交成绩更正"}

    before = str(target.get("考核结论") or "")
    target["考核结论"] = corrected_conclusion
    target["考核状态"] = corrected_conclusion if corrected_conclusion != "合格" else "已完成"
    target["计入免修"] = corrected_conclusion == "合格"
    target["最近更正"] = True

    rows = store.domain_rows(CORRECTION)
    record = {
        "id": max((_int(row.get("id")) for row in rows), default=0) + 1,
        "学徒ID": apprentice_id,
        "学徒姓名": apprentice.get("学徒姓名", ""),
        "原班次ID": original_class_id,
        "工序": process,
        "更正前结论": before,
        "更正后结论": corrected_conclusion,
        "递交人": master_name or "原班师傅",
        "原因": reason or "原班师傅复核后更正",
        "状态": "已生效",
    }
    rows.append(record)

    pending = [
        row for row in store.domain_rows(ENROLLMENT)
        if _int(row.get("学徒ID")) == apprentice_id and str(row.get("状态")) == ENROLL_PENDING
    ]

    return {
        "ok": True,
        "message": (
            f"{apprentice.get('学徒姓名')}「{process}」考核已从「{before}」更正为「{corrected_conclusion}」，"
            f"该工序不再计入免修条件"
        ),
        "更正": record,
        "影响未确认报名": len(pending),
        "已结课工序": exemptible_processes(apprentice_id),
    }


# ── 报名受理 ────────────────────────────────────────────────────

def _active_credential_enrollment(credential_id: int) -> dict[str, Any] | None:
    for row in store.domain_rows(ENROLLMENT):
        if _int(row.get("凭据ID")) != credential_id:
            continue
        if str(row.get("状态")) in (ENROLL_PENDING, ENROLL_CONFIRMED):
            return row
    return None


def submit_enrollment(
    apprentice_id: int,
    class_id: int,
    credential_id: int | None = None,
    remark: str = "",
) -> dict[str, Any]:
    """提交续学/直报的报名请求，先进入受理中，不预先占用席位。"""
    apprentice = _apprentice(apprentice_id)
    if apprentice is None:
        return {"ok": False, "message": f"学徒 {apprentice_id} 不存在"}
    plan = _plan(class_id)
    if plan is None:
        return {"ok": False, "message": f"班次 {class_id} 不存在"}
    if _is_class_canceled(plan):
        return {"ok": False, "message": f"班次「{plan.get('课程名称')}」已取消，不再接受报名"}

    for row in store.domain_rows(ENROLLMENT):
        if (
            _int(row.get("学徒ID")) == apprentice_id
            and _int(row.get("班次ID")) == class_id
            and str(row.get("状态")) in (ENROLL_PENDING, ENROLL_CONFIRMED)
        ):
            return {"ok": False, "message": "该学徒在此班次已有处理中的报名，不能重复提交"}

    credential = None
    if credential_id is not None:
        credential = _credential(credential_id)
        if credential is None:
            return {"ok": False, "message": f"续学凭据 {credential_id} 不存在"}
        if _int(credential.get("学徒ID")) != apprentice_id:
            return {"ok": False, "message": "续学凭据只能兑取对应学徒的席位"}
        if _int(credential.get("指定班次ID")) != class_id:
            return {"ok": False, "message": "续学凭据只能兑取指定班次的席位"}
        if str(credential.get("签发状态")) != "已签发":
            return {"ok": False, "message": "续学凭据已作废"}
        if str(credential.get("兑取状态")) == "已兑取":
            return {"ok": False, "message": "续学凭据已兑取，同一凭据只能兑取一席"}
        if _active_credential_enrollment(credential_id) is not None:
            return {"ok": False, "message": "该续学凭据已有处理中的报名"}
    else:
        if str(plan.get("可直报名") or "") != "是":
            return {"ok": False, "message": f"班次「{plan.get('课程名称')}」不接受直接报名，请使用跨所续学凭据"}

    rows = store.domain_rows(ENROLLMENT)
    entry = {
        "id": max((_int(row.get("id")) for row in rows), default=0) + 1,
        "学徒ID": apprentice_id,
        "学徒姓名": apprentice.get("学徒姓名", ""),
        "班次ID": class_id,
        "班次名称": plan.get("课程名称", ""),
        "传习所ID": plan.get("传习所ID"),
        "传习所名称": plan.get("传习所名称", ""),
        "报名方式": "跨所续学凭据" if credential else "直接报名",
        "凭据ID": credential_id,
        "凭据编号": credential.get("凭据编号") if credential else "",
        "状态": ENROLL_PENDING,
        "席位类型": None,
        "免修状态": "未申请",
        "免修工序": [],
        "备注": remark,
    }
    rows.append(entry)

    return {
        "ok": True,
        "message": (
            f"{entry['学徒姓名']} 报名「{entry['班次名称']}」已受理，"
            f"确认前可撤回；凭据在确认后才兑取席位"
        ),
        "报名": entry,
        "席位": seat_snapshot(class_id),
    }


def confirm_enrollment(enrollment_id: int) -> dict[str, Any]:
    """开课方确认报名：正式席位优先，满了才使用候补席位，凭据同时兑取。"""
    entry = _enrollment(enrollment_id)
    if entry is None:
        return {"ok": False, "message": f"报名 {enrollment_id} 不存在"}
    if str(entry.get("状态")) != ENROLL_PENDING:
        return {"ok": False, "message": f"报名当前状态为「{entry.get('状态')}」，不能确认"}

    class_id = _int(entry.get("班次ID"))
    plan = _plan(class_id)
    if plan is None:
        return {"ok": False, "message": f"班次 {class_id} 不存在"}
    if _is_class_canceled(plan):
        return {"ok": False, "message": "班次已取消，不能确认报名"}

    credential = None
    credential_id = entry.get("凭据ID")
    if credential_id is not None:
        credential = _credential(_int(credential_id))
        if credential is None:
            return {"ok": False, "message": "报名引用的续学凭据不存在"}
        if str(credential.get("签发状态")) != "已签发":
            return {"ok": False, "message": "续学凭据已作废，不能兑取"}
        if str(credential.get("兑取状态")) == "已兑取":
            return {"ok": False, "message": "续学凭据已兑取，同一凭据只能兑取一席"}

    seats = seat_snapshot(class_id)
    if seats["正式剩余"] > 0:
        seat_type = SEAT_FORMAL
        plan["已占席位"] = _int(plan.get("已占席位")) + 1
    elif seats["候补剩余"] > 0:
        seat_type = SEAT_WAIT
        plan["候补已占"] = _int(plan.get("候补已占")) + 1
    else:
        return {
            "ok": False,
            "message": f"班次「{entry.get('班次名称')}」正式席位与候补席位均已占满",
            "席位": seats,
        }

    entry["状态"] = ENROLL_CONFIRMED
    entry["席位类型"] = seat_type

    if credential is not None:
        credential["兑取状态"] = "已兑取"
        credential["兑取学徒ID"] = entry.get("学徒ID")
        credential["兑取班次ID"] = class_id
        credential["兑取报名ID"] = enrollment_id

    return {
        "ok": True,
        "message": (
            f"{entry.get('学徒姓名')} 已确认进入「{entry.get('班次名称')}」{seat_type}席位"
            + ("，续学凭据已兑取" if credential else "")
        ),
        "报名": entry,
        "席位": seat_snapshot(class_id),
    }


def cancel_enrollment(enrollment_id: int, reason: str = "") -> dict[str, Any]:
    """撤回或退班：已确认的报名释放席位，续学凭据回到未兑取供重新选择。"""
    entry = _enrollment(enrollment_id)
    if entry is None:
        return {"ok": False, "message": f"报名 {enrollment_id} 不存在"}
    if str(entry.get("状态")) == ENROLL_CANCELED:
        return {"ok": False, "message": "报名已取消，无需重复操作"}
    if str(entry.get("状态")) == ENROLL_VOID:
        return {"ok": False, "message": "班次已取消，报名已失效，无需重复操作"}

    class_id = _int(entry.get("班次ID"))
    plan = _plan(class_id)
    released = None

    if str(entry.get("状态")) == ENROLL_CONFIRMED and plan is not None:
        if str(entry.get("席位类型")) == SEAT_WAIT:
            plan["候补已占"] = max(_int(plan.get("候补已占")) - 1, 0)
            released = SEAT_WAIT
        else:
            plan["已占席位"] = max(_int(plan.get("已占席位")) - 1, 0)
            released = SEAT_FORMAL

    credential = _credential(_int(entry.get("凭据ID"))) if entry.get("凭据ID") is not None else None
    if credential is not None and _int(credential.get("兑取报名ID")) == enrollment_id:
        credential["兑取状态"] = "未兑取"
        credential["兑取学徒ID"] = None
        credential["兑取班次ID"] = None
        credential["兑取报名ID"] = None

    entry["状态"] = ENROLL_CANCELED
    entry["取消原因"] = reason

    return {
        "ok": True,
        "message": (
            f"{entry.get('学徒姓名')} 的「{entry.get('班次名称')}」报名已取消"
            + (f"，释放{released}席位" if released else "")
            + ("，续学凭据恢复未兑取" if credential else "")
        ),
        "报名": entry,
        "释放席位": released,
        "席位": seat_snapshot(class_id),
    }


# ── 免修登记 ────────────────────────────────────────────────────

def apply_exemption(enrollment_id: int) -> dict[str, Any]:
    """开课方按跨所续学凭据登记免修工序与下一段实操席位。

    只登记仍满足「已完成 + 合格」的工序；工序被成绩更正改为待补考时，
    整笔免修申请失败，并回报班次剩余席位供学徒重新选择。
    """
    entry = _enrollment(enrollment_id)
    if entry is None:
        return {"ok": False, "message": f"报名 {enrollment_id} 不存在"}
    if str(entry.get("状态")) != ENROLL_CONFIRMED:
        return {"ok": False, "message": "报名尚未确认，不能登记免修"}

    class_id = _int(entry.get("班次ID"))
    plan = _plan(class_id)
    if plan is None or _is_class_canceled(plan):
        return {"ok": False, "message": "班次已取消，不能登记免修"}

    credential = _credential(_int(entry.get("凭据ID"))) if entry.get("凭据ID") is not None else None
    if credential is None:
        return {"ok": False, "message": "未凭跨所续学凭据报名，不能登记免修"}

    apprentice_id = _int(entry.get("学徒ID"))
    exemptible = exemptible_processes(apprentice_id)
    requested = _process_list(credential.get("可兑工序"))

    approved: list[str] = []
    rejected: list[dict[str, str]] = []
    for name in requested:
        if name in exemptible:
            approved.append(name)
            continue
        row = next(
            (item for item in completed_processes(apprentice_id) if str(item.get("工序")) == name),
            None,
        )
        if row is None:
            reason = "原班次没有该工序的考核记录"
        elif str(row.get("考核状态")) != "已完成":
            reason = f"考核状态为「{row.get('考核状态')}」，未完成考核不能计入免修"
        elif str(row.get("考核结论")) != "合格":
            reason = f"考核结论为「{row.get('考核结论')}」，不能计入免修"
        else:
            reason = "该工序未标记计入免修"
        rejected.append({"工序": name, "原因": reason})

    if not approved:
        rows = store.domain_rows(EXEMPTION)
        record = {
            "id": max((_int(row.get("id")) for row in rows), default=0) + 1,
            "报名ID": enrollment_id,
            "学徒ID": apprentice_id,
            "学徒姓名": entry.get("学徒姓名", ""),
            "班次ID": class_id,
            "班次名称": entry.get("班次名称", ""),
            "凭据编号": credential.get("凭据编号"),
            "免修工序": [],
            "未通过工序": rejected,
            "实操席位": None,
            "状态": "申请失败",
        }
        rows.append(record)
        entry["免修状态"] = "申请失败"
        entry["免修工序"] = []

        seats = seat_snapshot(class_id)
        return {
            "ok": False,
            "message": (
                "免修申请失败：续学凭据可兑工序均未在原班次完成合格考核"
                + ("；" + "；".join(f"{item['工序']}：{item['原因']}" for item in rejected) if rejected else "")
            ),
            "免修记录": record,
            "剩余席位": seats,
            "席位": seats,
        }

    seat_type = entry.get("席位类型")
    rows = store.domain_rows(EXEMPTION)
    record = {
        "id": max((_int(row.get("id")) for row in rows), default=0) + 1,
        "报名ID": enrollment_id,
        "学徒ID": apprentice_id,
        "学徒姓名": entry.get("学徒姓名", ""),
        "班次ID": class_id,
        "班次名称": entry.get("班次名称", ""),
        "凭据编号": credential.get("凭据编号"),
        "免修工序": approved,
        "未通过工序": rejected,
        "实操席位": seat_type,
        "状态": "已登记",
    }
    rows.append(record)

    entry["免修状态"] = "已登记"
    entry["免修工序"] = approved
    entry["实操席位"] = seat_type

    plan.setdefault("免修登记", []).append({
        "报名ID": enrollment_id,
        "学徒ID": apprentice_id,
        "学徒姓名": entry.get("学徒姓名", ""),
        "凭据编号": credential.get("凭据编号"),
        "免修工序": approved,
        "实操席位": seat_type,
    })
    plan["免修工序"] = "、".join(
        sorted({name for item in plan["免修登记"] for name in item.get("免修工序", [])})
    )
    plan["实操席位"] = (
        f"{sum(1 for item in plan['免修登记'] if item.get('实操席位') == SEAT_FORMAL)} 正式 / "
        f"{sum(1 for item in plan['免修登记'] if item.get('实操席位') == SEAT_WAIT)} 候补"
    )

    return {
        "ok": True,
        "message": (
            f"{entry.get('学徒姓名')} 已登记免修工序：{'、'.join(approved)}；"
            f"下一段实操安排在{seat_type}席位"
        ),
        "免修记录": record,
        "未通过工序": rejected,
        "席位": seat_snapshot(class_id),
    }


# ── 班次取消 ────────────────────────────────────────────────────

def cancel_class(class_id: int, reason: str = "") -> dict[str, Any]:
    """取消班次：作废该班次凭据、失效在办报名、释放已占席位。"""
    plan = _plan(class_id)
    if plan is None:
        return {"ok": False, "message": f"班次 {class_id} 不存在"}
    if _is_class_canceled(plan):
        return {"ok": False, "message": f"班次「{plan.get('课程名称')}」已取消"}

    plan["班次状态"] = CLASS_CANCELED
    plan["取消原因"] = reason

    voided: list[str] = []
    for cred in store.domain_rows(CREDENTIAL):
        if _int(cred.get("指定班次ID")) != class_id:
            continue
        if str(cred.get("签发状态")) == "已签发":
            cred["签发状态"] = "已作废"
            voided.append(str(cred.get("凭据编号") or ""))

    voided_enrollments: list[int] = []
    released_formal = 0
    released_wait = 0
    for entry in store.domain_rows(ENROLLMENT):
        if _int(entry.get("班次ID")) != class_id:
            continue
        if str(entry.get("状态")) not in (ENROLL_PENDING, ENROLL_CONFIRMED):
            continue
        if str(entry.get("状态")) == ENROLL_CONFIRMED:
            if str(entry.get("席位类型")) == SEAT_WAIT:
                released_wait += 1
            else:
                released_formal += 1
        entry["状态"] = ENROLL_VOID
        entry["取消原因"] = reason or "班次取消"
        voided_enrollments.append(_int(entry.get("id")))

    plan["已占席位"] = max(_int(plan.get("已占席位")) - released_formal, 0)
    plan["候补已占"] = max(_int(plan.get("候补已占")) - released_wait, 0)

    return {
        "ok": True,
        "message": (
            f"班次「{plan.get('课程名称')}」已取消；"
            f"作废凭据 {len(voided)} 张，失效报名 {len(voided_enrollments)} 条"
        ),
        "班次": plan,
        "作废凭据": voided,
        "失效报名": voided_enrollments,
        "释放席位": {"正式": released_formal, "候补": released_wait},
        "席位": seat_snapshot(class_id),
    }


def enrollments_for(apprentice_id: int | None = None, class_id: int | None = None) -> dict[str, Any]:
    """报名与免修台账，供培训方案页和开课方核对。"""
    rows = []
    for entry in store.domain_rows(ENROLLMENT):
        if apprentice_id is not None and _int(entry.get("学徒ID")) != apprentice_id:
            continue
        if class_id is not None and _int(entry.get("班次ID")) != class_id:
            continue
        rows.append({
            **entry,
            "席位": seat_snapshot(_int(entry.get("班次ID"))),
        })
    exemptions = [
        row for row in store.domain_rows(EXEMPTION)
        if (apprentice_id is None or _int(row.get("学徒ID")) == apprentice_id)
        and (class_id is None or _int(row.get("班次ID")) == class_id)
    ]
    corrections = [
        row for row in store.domain_rows(CORRECTION)
        if (apprentice_id is None or _int(row.get("学徒ID")) == apprentice_id)
    ]
    return {
        "ok": True,
        "报名": rows,
        "免修记录": exemptions,
        "成绩更正": corrections,
    }
