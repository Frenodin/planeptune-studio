import unittest

from quest_audit import analyze, feasible


def req(n, value=1, kind=5, op=1):
    return dict(type_=kind, func_=op, target_=n, data_=value)


def quest(*rules, after=None, count=1):
    return dict(event_=dict(occur_=dict(require_=rules),
                            locate_=dict(timing_=7 if after else 0, data_=[after,0])), possible_count_=count)


def order(start, end):
    return dict(order_type_=1, start_timing_require_=start, end_timing_require_=end)


class AuditTests(unittest.TestCase):
    def test_completion_trigger_and_blocked_descendants(self):
        issues, _, _ = analyze({1:quest(req(2)), 2:quest(after=1), 3:quest(req(2)), 4:quest(req(3))})
        self.assertEqual(issues[1][:2], ("cycle", [1,2,1]))
        self.assertEqual(issues[4][:2], ("blocked", [4,3,2,1,2]))

    def test_exclusion_through_another_quest(self):
        issues, _, _ = analyze({1:quest(), 2:quest(req(1)), 3:quest(req(1,0), req(2))})
        self.assertEqual(issues[3][:2], ("impossible", [3,2,1]))
        self.assertNotIn(1, issues)

    def test_acceptance_is_not_completion(self):
        issues, _, _ = analyze({1:quest(), 2:quest(req(1,kind=4), req(1,0))})
        self.assertFalse(issues)

    def test_expiry_is_not_a_positive_requirement(self):
        warnings = {}
        issues, _, _ = analyze({1:quest(), 2:order(req(1), req(2,kind=14)),
                                3:order(req(1), req(4,kind=14)), 5:quest(req(3,kind=14))}, warnings=warnings)
        self.assertFalse(issues)
        self.assertEqual(warnings[3][:2], ("warning", [3,4]))

    def test_empty_availability(self):
        issues, _, _ = analyze({1:quest(), 2:order(req(1), req(1))})
        self.assertEqual(issues[2][0], "impossible")

    def test_repeat_without_circular_prerequisite(self):
        issues, _, _ = analyze({1:quest(count=0), 2:quest(req(1,0),count=3), 3:quest(req(3),count=0)})
        self.assertEqual(set(issues), {3})
        self.assertEqual(issues[3][0], "cycle")

    def test_boolean_and_integer_limits(self):
        self.assertFalse(feasible(5, [(2,0),(2,1)]))
        self.assertFalse(feasible(11, [(5,100)]))
        self.assertFalse(feasible(1, [(5,2),(3,4),(2,3)]))
        self.assertTrue(feasible(1, [(3,0),(4,-2)]))
        self.assertTrue(feasible(11, [(6,100)]))

    def test_other_operators_and_missing_ids(self):
        issues, _, _ = analyze({1:quest(req(2,0,op=2)), 2:quest(req(1,0,op=5)),
                                3:quest(req(88)), 4:quest(req(1,1,op=3)), 5:quest(req(3,kind=14))})
        self.assertEqual(issues[1][0], "cycle")
        self.assertEqual(issues[3][:2], ("missing", [3,88]))
        self.assertEqual(issues[5][0], "missing")
        self.assertNotIn(4, issues)
