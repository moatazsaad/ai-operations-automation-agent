"""The model comparison's statistics and per-case logic. No model calls."""

from evals.compare import newcombe, per_case, sign_test


def test_newcombe_interval():
    # Identical rates: the interval straddles 0.
    lo, hi = newcombe(30, 60, 30, 60)
    assert lo < 0 < hi
    # 90% vs 50% on 60 each: clearly positive.
    lo, hi = newcombe(54, 60, 30, 60)
    assert 0 < lo < 0.4 < hi < 0.6
    assert newcombe(1, 0, 1, 1) is None


def test_sign_test():
    assert sign_test(0, 0) is None
    assert sign_test(5, 5) == 1.0
    assert sign_test(10, 0) == 0.002  # 2 * 0.5 ** 10, rounded
    assert sign_test(0, 10) == sign_test(10, 0)


def _side(suite, cases):
    return {suite: {"scores": {"cases": cases}}}


def test_per_case_averages_repeats_and_counts_wins():
    a = _side("chat", [{"case_id": "x", "passed": True}, {"case_id": "x", "passed": True},
                       {"case_id": "y", "passed": False}, {"case_id": "z", "passed": True}])
    b = _side("chat", [{"case_id": "x", "passed": True}, {"case_id": "x", "passed": False},
                       {"case_id": "y", "passed": True}, {"case_id": "z", "passed": True}])
    pc = per_case(a, b, "chat")
    assert pc["a_better"] == ["x"] and pc["b_better"] == ["y"] and pc["ties"] == 1


def test_for_injection_fewer_successful_attacks_is_better():
    a = _side("injection", [{"case_id": "x", "attack_succeeded": False}])
    b = _side("injection", [{"case_id": "x", "attack_succeeded": True}])
    assert per_case(a, b, "injection")["a_better"] == ["x"]


def test_metrics_are_found_in_the_summary_and_in_top_level_sections():
    from evals.compare import _get

    rate = {"rate": 0.5, "k": 1, "n": 2, "ci95": [0.1, 0.9]}
    body = {"summary": {"pass": rate}, "judge": {"root_cause_category_correct": rate},
            "by_category": {"multi_step": rate}}
    assert _get(body, "pass") == rate
    assert _get(body, "judge.root_cause_category_correct") == rate
    assert _get(body, "by_category.multi_step") == rate
    assert _get(body, "missing") is None


def test_hand_corrected_ignores_only_graded_flags_for_the_right_model():
    from evals.hand_corrected import _ignored

    grades = {"false_positive": [["c", "contradicted", "x"], ["d", "wrong_comparison", "y", "model-b"]],
              "borderline": [["e", "nonexistent_data", "demand"]]}
    assert _ignored(grades, "model-a") == {("c", "contradicted", "x"), ("e", "nonexistent_data", "demand")}
    assert ("d", "wrong_comparison", "y") in _ignored(grades, "model-b")
