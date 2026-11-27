"""keep(): one case per clause of the keep rule in RULES.md, and parity between pipeline.to_record, audit.check and keep()"""
import copy

import pytest

import audit
import pipeline

BASE = {"saddle": "pass", "m_mark": "pass", "white_legs": "pass", "ringed_tail": "pass", "eye_color": "pass", "blaze": "pass", "adult_build": "pass",
        "style": "illustration", "cats": 1, "extra_limbs": False, "lettering": False, "gear": "none"}


def rec(**kw):
    p = dict(BASE); p.update(kw)
    return pipeline.to_record("x.png", p)


def test_a_clean_picture_is_kept():
    assert rec()["keep"] is True


@pytest.mark.parametrize("change", [
    {"style": "photo"}, {"style": "3d"}, {"cats": 0}, {"cats": 2}, {"extra_limbs": True}, {"lettering": True},
    {"gear": "collar"}, {"gear": "harness"}, {"gear": "leash"}, {"gear": "other"},
    {"saddle": "fail"}, {"saddle": "hidden"},
    {"blaze": "fail"}, {"white_legs": "fail"}, {"adult_build": "fail"},
])
def test_each_disqualifier_drops_the_picture(change):
    assert rec(**change)["keep"] is False


@pytest.mark.parametrize("field", ["blaze", "white_legs", "adult_build", "m_mark", "ringed_tail", "eye_color"])
def test_hidden_points_other_than_the_saddle_do_not_drop_it(field):
    assert rec(**{field: "hidden"})["keep"] is True


@pytest.mark.parametrize("field", ["m_mark", "ringed_tail", "eye_color"])
def test_failing_points_2_3_and_6_do_not_drop_it(field):
    assert rec(**{field: "fail"})["keep"] is True


def test_to_record_derives_passed_and_failed_from_the_fields():
    r = rec(saddle="fail", ringed_tail="hidden", blaze="fail")
    assert r["passed"] == [2, 3, 5, 7] and r["failed"] == [1, 4]


@pytest.mark.parametrize("change", [{}, {"style": "photo"}, {"saddle": "fail"}, {"gear": "leash"}, {"blaze": "fail", "cats": 2}])
def test_audit_accepts_every_record_the_pipeline_writes(change):
    assert audit.check(rec(**change)) is None


def test_audit_and_pipeline_use_the_same_keep_function():
    assert audit.keep is pipeline.keep and audit.FIELD_POINT is pipeline.FIELD_POINT


def test_audit_catches_a_flipped_keep_or_a_forged_point_list():
    r = rec(); r["keep"] = False
    assert "keep mismatch" in audit.check(r)
    r = rec(); r["passed"] = [4]
    assert "do not match the fields" in audit.check(r)
    r = rec(saddle="fail"); r["failed"] = []
    assert "do not match the fields" in audit.check(r)
    r = copy.deepcopy(rec()); r["passed"], r["failed"] = r["passed"][:-1], r["failed"]
    assert audit.check(r) is not None
