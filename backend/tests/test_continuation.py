"""跨所续学业务测试：可续学班次筛选、凭据兑取、成绩更正与免修登记。

覆盖题面里的关键约束：
- 已学工序只有在原班次完成考核后才能计入免修条件；
- 同一续学凭据只能兑取对应学徒在指定班次的一席；
- 班次取消后不再接受该班次的续学凭据，退回的席位要能另选。
"""
from __future__ import annotations

import pytest

from app.services import continuation
from app.store import store

XIAOMAN = 4
ORIGINAL_CLASS = 4
ADVANCED_CLASS = 5
ALTERNATE_CLASS = 6
CREDENTIAL = 1


@pytest.fixture(autouse=True)
def fresh_store():
    store.reset()
    yield
    store.reset()


def _candidate_names(result: dict, key: str) -> list[str]:
    return [item["班次名称"] for item in result.get(key, [])]


class TestCompletedProcessGate:
    def test_reviewing_process_not_counted_as_exemptible(self):
        # 穿经刚送复核，虽然结论是合格，但还没完成考核，不计入免修。
        names = continuation.exemptible_processes(XIAOMAN)
        assert names == ["整经", "织造"]
        assert "穿经" not in names

    def test_progress_marks_reviewing_process(self):
        result = continuation.apprentice_progress(XIAOMAN)
        assert result["ok"] is True
        stitch = next(item for item in result["工序"] if item["工序"] == "穿经")
        assert stitch["可免修"] is False
        assert "复核" in stitch["说明"]

    def test_process_filter_rejects_unfinished_process(self):
        result = continuation.continuation_candidates(XIAOMAN, process="穿经")
        assert result["ok"] is False
        assert "未在原班次完成合格考核" in result["message"]


class TestContinuationCandidates:
    def test_alternate_class_is_directly_open(self):
        result = continuation.continuation_candidates(XIAOMAN)
        assert result["ok"] is True
        assert _candidate_names(result, "直接报名") == ["替代班"]
        course = result["直接报名"][0]
        assert course["席位"]["正式剩余"] == 2
        assert course["匹配工序"] == ["整经"]

    def test_credential_candidate_exposes_advanced_class(self):
        result = continuation.continuation_candidates(XIAOMAN)
        option = next(item for item in result["续学凭据"] if item["凭据编号"] == "XUEX-2026-0001")
        assert option["班次名称"] == "进阶班"
        assert option["可兑取"] is True
        assert option["席位"]["正式剩余"] == 0
        assert option["席位"]["候补剩余"] == 1
        # 可兑工序仍写穿经，但明确提示尚不满足免修条件。
        assert option["未达免修条件的工序"] == ["穿经"]
        assert "登记免修会失败" in option["免修提示"]

    def test_cancelled_class_not_candidate_anymore(self):
        continuation.cancel_class(ADVANCED_CLASS, "师资不足")
        result = continuation.continuation_candidates(XIAOMAN)
        assert "进阶班" not in _candidate_names(result, "续学凭据")
        assert "进阶班" not in _candidate_names(result, "直接报名")


class TestEnrollmentLifecycle:
    def test_credential_enrollment_does_not_take_seat_until_confirmed(self):
        result = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        assert result["ok"] is True
        assert result["报名"]["状态"] == "受理中"
        assert continuation.seat_snapshot(ADVANCED_CLASS)["候补已占"] == 0
        credential = store.domain_find("continuation_credential", CREDENTIAL)
        assert credential["兑取状态"] == "未兑取"

    def test_confirmation_uses_waitlist_when_formal_seats_full(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        result = continuation.confirm_enrollment(submitted["报名"]["id"])
        assert result["ok"] is True
        assert result["报名"]["席位类型"] == "候补"
        seats = result["席位"]
        assert seats["正式剩余"] == 0
        assert seats["候补剩余"] == 0
        credential = store.domain_find("continuation_credential", CREDENTIAL)
        assert credential["兑取状态"] == "已兑取"
        assert credential["兑取学徒ID"] == XIAOMAN

    def test_same_credential_cannot_redeem_twice(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.confirm_enrollment(submitted["报名"]["id"])
        again = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        assert again["ok"] is False
        assert "只能兑取一席" in again["message"] or "处理中的报名" in again["message"]

    def test_credential_belongs_to_matching_apprentice(self):
        result = continuation.submit_enrollment(1, ADVANCED_CLASS, credential_id=CREDENTIAL)
        assert result["ok"] is False
        assert "对应学徒" in result["message"]

    def test_credential_only_redeems_designated_class(self):
        result = continuation.submit_enrollment(XIAOMAN, ALTERNATE_CLASS, credential_id=CREDENTIAL)
        assert result["ok"] is False
        assert "指定班次" in result["message"]

    def test_direct_enrollment_requires_direct_open_class(self):
        result = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS)
        assert result["ok"] is False
        assert "不接受直接报名" in result["message"]


class TestScoreCorrection:
    def test_correction_removes_process_from_exemption(self):
        result = continuation.submit_score_correction(
            apprentice_id=XIAOMAN,
            process="穿经",
            original_class_id=ORIGINAL_CLASS,
            corrected_conclusion="待补考",
            master_name="沈师傅",
            reason="复核后更正",
        )
        assert result["ok"] is True
        assert "待补考" in result["message"]
        process = next(
            row for row in store.domain_rows("apprentice_process") if row["工序"] == "穿经"
        )
        assert process["考核结论"] == "待补考"
        assert process["计入免修"] is False
        assert "穿经" not in continuation.exemptible_processes(XIAOMAN)

    def test_pending_enrollment_survives_but_exemption_fails(self):
        # 报名受理尚未确认时，原班师傅递交成绩更正。
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.submit_score_correction(XIAOMAN, "穿经", ORIGINAL_CLASS, "待补考", "沈师傅")
        entry = continuation.confirm_enrollment(submitted["报名"]["id"])
        assert entry["ok"] is True

        result = continuation.apply_exemption(submitted["报名"]["id"])
        assert result["ok"] is False
        assert "免修申请失败" in result["message"]
        # 失败时回传剩余席位，供前端核对进阶班还剩几席。
        assert result["剩余席位"]["正式剩余"] == 0
        assert result["剩余席位"]["候补剩余"] == 0

    def test_exemption_registers_process_and_practical_seat(self):
        # 若穿经仍在合格状态（完成考核），免修登记应成功。
        store.domain_rows("apprentice_process")[2].update(
            {"考核状态": "已完成", "计入免修": True}
        )
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.confirm_enrollment(submitted["报名"]["id"])
        result = continuation.apply_exemption(submitted["报名"]["id"])
        assert result["ok"] is True
        assert result["免修记录"]["免修工序"] == ["穿经"]
        assert result["免修记录"]["实操席位"] == "候补"

        plan = store.find("training_plan", ADVANCED_CLASS)
        assert plan["免修工序"] == "穿经"
        assert "候补" in plan["实操席位"]


class TestCancelClassAndRechoose:
    def test_cancel_class_voids_credential_and_releases_seat(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.confirm_enrollment(submitted["报名"]["id"])

        result = continuation.cancel_class(ADVANCED_CLASS, "师资不足")
        assert result["ok"] is True
        assert result["作废凭据"] == ["XUEX-2026-0001"]
        assert result["释放席位"] == {"正式": 0, "候补": 1}
        assert store.find("training_plan", ADVANCED_CLASS)["班次状态"] == "已取消"
        assert store.domain_find("continuation_credential", CREDENTIAL)["签发状态"] == "已作废"

        blocked = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        assert blocked["ok"] is False
        assert "已取消" in blocked["message"]

    def test_refunded_apprentice_can_enroll_alternate_class(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.confirm_enrollment(submitted["报名"]["id"])
        continuation.cancel_class(ADVANCED_CLASS)

        result = continuation.submit_enrollment(XIAOMAN, ALTERNATE_CLASS)
        assert result["ok"] is True
        assert result["报名"]["报名方式"] == "直接报名"
        confirmed = continuation.confirm_enrollment(result["报名"]["id"])
        assert confirmed["ok"] is True
        assert confirmed["报名"]["席位类型"] == "正式"
        assert confirmed["席位"]["正式剩余"] == 1


class TestCancelledClassRegressions:
    def test_canceled_enrollment_cannot_be_confirmed(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.cancel_class(ADVANCED_CLASS)
        result = continuation.confirm_enrollment(submitted["报名"]["id"])
        assert result["ok"] is False
        assert "已失效" in result["message"]

    def test_canceled_enrollment_cannot_submit_score_after_void(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.cancel_class(ADVANCED_CLASS)
        result = continuation.cancel_enrollment(submitted["报名"]["id"])
        assert result["ok"] is False
        assert "已失效" in result["message"]

    def test_class_without_seat_is_not_directly_open(self):
        plan = store.find("training_plan", ALTERNATE_CLASS)
        plan["已占席位"] = plan["席位总数"]
        result = continuation.continuation_candidates(XIAOMAN)
        assert "替代班" not in _candidate_names(result, "直接报名")
        skipped = next(item for item in result["未开放"] if item["班次名称"] == "替代班")
        assert "席位已满" in skipped["原因"]

    def test_exemption_requires_confirmed_credential_enrollment(self):
        result = continuation.apply_exemption(999)
        assert result["ok"] is False


class TestCancelledEnrollmentRelease:
    def test_withdraw_pending_enrollment_restores_credential(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        result = continuation.cancel_enrollment(submitted["报名"]["id"], "学徒撤回")
        assert result["ok"] is True
        credential = store.domain_find("continuation_credential", CREDENTIAL)
        assert credential["兑取状态"] == "未兑取"
        assert credential["兑取报名ID"] is None

    def test_withdraw_confirmed_enrollment_frees_waitlist(self):
        submitted = continuation.submit_enrollment(XIAOMAN, ADVANCED_CLASS, credential_id=CREDENTIAL)
        continuation.confirm_enrollment(submitted["报名"]["id"])
        result = continuation.cancel_enrollment(submitted["报名"]["id"], "学徒退班")
        assert result["释放席位"] == "候补"
        assert result["席位"]["候补剩余"] == 1
