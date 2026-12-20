"""模拟卷抽题优先级算法的基础测试。"""


def test_parse_plan_priorities():
    from app.mock_exam import parse_plan_priorities

    content = (
        "| 优先级 | 考点 | 理由 |\n"
        "|---|---|---|\n"
        "| **P0** | ch2-s4 隐函数求导 | 必考 |\n"
        "| P1 | ch1-s7 无穷小比较 | 常考 |\n"
        "| P2 | ch4-s2 换元积分 | 补充 |\n"
    )
    weights = parse_plan_priorities(content)
    assert weights["ch2-s4"] == 5
    assert weights["ch1-s7"] == 3
    assert weights["ch4-s2"] == 2


def test_question_level_score():
    from app import mock_exam

    priority = {"weights": {"ch1-s5": 3, "ch1-s7": 5}}
    levels = mock_exam._tag_priority_levels(priority)
    assert levels.get("equivalent-infinitesimal") == "P0"
    assert mock_exam.LEVEL_SCORES["P0"] == 50
    assert mock_exam.LEVEL_SCORES["P1"] == 30
    assert mock_exam.LEVEL_SCORES["P2"] == 10

    candidates = [
        {
            "id": "test-card",
            "section_id": "ch1-s5",
            "qtype": "big",
            "tags": [{"id": "equivalent-infinitesimal", "name": "等价无穷小替换"}],
        }
    ]
    mock_exam._attach_priority_scores(candidates, priority, levels)
    assert candidates[0]["_priority_levels"] == ["P0", "P1"]
    assert candidates[0]["_priority_score"] == 80


def test_no_ai_plan_uses_lecture_points():
    from app import mock_exam

    # 不存在的用户没有复习计划，应返回速成课考点权重
    priority = mock_exam.load_priority(999999)
    assert priority["source"] in ("lecture", "all")
    assert priority["sections"]
