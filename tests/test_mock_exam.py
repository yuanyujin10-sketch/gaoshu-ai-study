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


def test_no_ai_plan_uses_lecture_points():
    from app import mock_exam

    # 不存在的用户没有复习计划，应返回速成课考点权重
    priority = mock_exam.load_priority(999999)
    assert priority["source"] in ("lecture", "all")
    assert priority["sections"]
