import unittest
from backend.services.behavior_planner import BehaviorPlanner

class TestBehaviorPlanner(unittest.TestCase):
    def setUp(self):
        # Verify explicit canonical LIB_* backward compatibility
        self.planner = BehaviorPlanner(prefer_saki_library=False)

    def test_posture_transition_behavior(self):
        cmd_sit = self.planner.plan_behavior("Please sit down here")
        self.assertEqual(cmd_sit.gesture, "sitting_down")
        self.assertEqual(cmd_sit.resolved_clip, "LIB_sitting_down")
        self.assertEqual(cmd_sit.posture, "seated_rest")

        cmd_stand = self.planner.plan_behavior("Now stand up please")
        self.assertEqual(cmd_stand.gesture, "standing_up")
        self.assertEqual(cmd_stand.resolved_clip, "LIB_standing_up")
        self.assertEqual(cmd_stand.posture, "neutral_standing")

    def test_manipulation_behavior(self):
        cmd_reach = self.planner.plan_behavior("Can you reach for that notebook?")
        self.assertEqual(cmd_reach.gesture, "reach")
        self.assertEqual(cmd_reach.resolved_clip, "LIB_reach")

        cmd_pick = self.planner.plan_behavior("Please pick up the pen and place down here")
        self.assertEqual(cmd_pick.gesture, "pickup_place")
        self.assertEqual(cmd_pick.resolved_clip, "LIB_pickup_place")

    def test_locomotion_and_stopping(self):
        cmd_walk = self.planner.plan_behavior("Walk over to the desk")
        self.assertEqual(cmd_walk.gesture, "walk")
        self.assertEqual(cmd_walk.resolved_clip, "LIB_walk")

        cmd_stop = self.planner.plan_behavior("Stop right there")
        self.assertEqual(cmd_stop.gesture, "walk_to_stop")
        self.assertEqual(cmd_stop.resolved_clip, "LIB_stop")

if __name__ == '__main__':
    unittest.main()
