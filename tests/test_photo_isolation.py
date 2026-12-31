import unittest,tempfile
from pathlib import Path
from unittest.mock import patch
from restaurant.providers import claude
from restaurant.providers.base import Question,Answer
from restaurant.errors import Postponed

class PhotoIsolation(unittest.TestCase):
    def test_only_selected_photo_is_available_during_call(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); photo=root/"a.jpg";photo.write_bytes(bytes.fromhex("ffd8ff")+"test".encode())
            (root/"chat.json").write_text("private history")
            seen=[]
            def receive(q,*args):
                seen.extend(q.photos)
                self.assertEqual(q.photos[0].read_bytes(),photo.read_bytes())
                self.assertNotEqual(q.photos[0].parent,root)
                self.assertEqual([p.name for p in q.photos[0].parent.iterdir()],["0.jpg"])
                self.assertIn(str(q.photos[0]),q.text)
                self.assertNotIn(str(photo),q.text)
                return Answer("image read")
            with patch.object(claude,"_ask",side_effect=receive):
                claude.ask(Question(str(photo),"opus",photos=[photo]))
            self.assertFalse(seen[0].exists())
            self.assertTrue(photo.exists())
    def test_local_only_stays_local(self):
        with self.assertRaises(Postponed):
            claude.ask(Question("x","opus",photos=[Path("private.local.jpg")]))
