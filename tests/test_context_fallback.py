import unittest
from pathlib import Path
from types import SimpleNamespace as S
from unittest.mock import patch
from restaurant.errors import ContextExhausted
from restaurant.providers.ollama import context_error
from restaurant.kitchen import rounds
from restaurant.kitchen.cooking import Order,Dish,DONE
from restaurant.kitchen.plan import Task

class ContextFallback(unittest.TestCase):
    def test_exact_server_error(self):
        self.assertTrue(context_error("the prompt is longer than the context length currently available to the model"))
        self.assertFalse(context_error("model not found"))
    def exercise(self,allowed):
        local=S(id="local",name="Local",service="local")
        chef=S(id="chef",name="Chef",service="claude")
        with patch.object(rounds.team,"known",return_value={"local":local}), patch.object(rounds.team,"active",return_value={"local":local,"chef":chef}), patch.object(rounds.settings,"load",return_value={"chef_may_write":allowed}), patch.object(rounds,"cook",side_effect=[ContextExhausted("too long"),Dish(DONE)]) as cook:
            result=rounds._serve(Order("work","a.py",Path(".")),Task("local","a.py","","work"),chef,None,lambda *a,**k:None,lambda *a:None,lambda:False)
        return result,cook
    def test_handoff(self):
        result,cook=self.exercise(True)
        self.assertEqual(result.state,DONE)
        self.assertEqual([c.args[1].id for c in cook.call_args_list],["local","chef"])
    def test_permission(self):
        _,cook=self.exercise(False)
        self.assertEqual(cook.call_count,1)

    def test_http_context_error_is_distinct(self):
        from contextlib import contextmanager
        from restaurant.providers import ollama
        from restaurant.errors import Postponed
        @contextmanager
        def response(*args,**kwargs):
            yield S(status=400,read=lambda n:b'{"error":"the prompt is longer than the context length currently available to the model"}')
        with patch.object(ollama,"send",response), self.assertRaises(ContextExhausted):
            ollama.call("/api/chat")
        @contextmanager
        def missing(*args,**kwargs):
            yield S(status=404,read=lambda n:b'model not found')
        with patch.object(ollama,"send",missing):
            with self.assertRaises(Postponed) as caught:ollama.call("/api/chat")
            self.assertNotIsInstance(caught.exception,ContextExhausted)
