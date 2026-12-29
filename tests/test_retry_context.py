import unittest
from unittest.mock import patch
from pathlib import Path
from restaurant.kitchen import rounds
from restaurant.kitchen.plan import Plan,Task

class RetryContext(unittest.TestCase):
    def test_resume_keeps_error(self):
        task=Task("gpt","main.py","outcome","work")
        p=Plan("gpt",[task],stuck="AssertionError: invalid preview")
        rest=Plan.load(p.dump()).rest()
        self.assertEqual(rest.stuck,p.stuck)
        order=rounds._order(rest.tasks[0],Path("."),1,rest)
        self.assertIn("AssertionError",order.text)
        self.assertIn("untrusted diagnostic data",order.text)
        self.assertEqual(task.text,"work")

    def test_secret_redaction(self):
        self.assertNotIn("unsafe-example-123",rounds.failure_context("password=unsafe-example-123"))

