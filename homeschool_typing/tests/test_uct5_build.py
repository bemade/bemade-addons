# -*- coding: utf-8 -*-
"""UC-T5 — Words build a build.

Acceptance criteria
-------------------
1. About 12 build templates are seeded, of growing size (15 to 80 blocks or so), each a
   blueprint of blocks ``[x, y, z, colour]`` in placing order (bottom up: a block never
   floats when it lands, it rests on a block or against one already placed), within a
   12 × 12 × 12 box.
2. A session works on the learner's current build: the one in progress, else a new one
   from the next template he has not finished (by sequence); after all of them, the one
   finished longest ago comes back.
3. Each word typed places one block (a retried batch places none). The last block
   finishes the build: done, dated, in the gallery; the session ends (« done »).
4. The next session offers the next build. Stopping (« J'arrête ») keeps the build in
   progress for next time.
5. A template marked « after the milestone » is offered only once the milestone is
   reached, and then first.
"""
import json

from .common import TypingCase, later, presses


class TestBuild(TypingCase):

    def test_seeded_templates(self):
        templates = self.Template.search([("requires_milestone", "=", False)])
        self.assertGreaterEqual(len(templates), 11)
        sizes = templates.sorted("sequence").mapped("block_count")
        self.assertLessEqual(sizes[0], 20)
        self.assertGreaterEqual(max(sizes), 60)
        self.assertEqual(sizes[:3], sorted(sizes[:3]), "the first builds are the smallest")
        for t in self.Template.search([]):
            blocks = json.loads(t.blueprint)
            self.assertEqual(len(blocks), t.block_count)
            cells = set()
            for x, y, z, colour in blocks:
                self.assertTrue(0 <= x < 12 and 0 <= y < 12 and 0 <= z < 12, t.name)
                self.assertRegex(colour, r"^#[0-9a-f]{6}$")
                if y > 0:
                    near = {(x, y - 1, z), (x - 1, y, z), (x + 1, y, z), (x, y, z - 1), (x, y, z + 1)}
                    self.assertTrue(near & cells, "%s: block %s floats" % (t.name, (x, y, z)))
                self.assertNotIn((x, y, z), cells, "%s: twice %s" % (t.name, (x, y, z)))
                cells.add((x, y, z))

    def finish_build(self, session, start_seq=1):
        build = session.build_id
        seq = start_seq
        out = {}
        while build.state == "building":
            out = session._word(seq, presses("f", 2), now=later(seq * 5))
            seq += 1
        return out

    def test_words_place_blocks_until_done(self):
        s = self.TSession._start(self.student)
        build = s.build_id
        first = self.Template.search([("requires_milestone", "=", False)], order="sequence, id", limit=1)
        self.assertEqual(build.template_id, first)
        out = s._word(1, presses("f", 3))
        self.assertEqual((out["placed"], build.blocks_placed), (1, 1))
        s._word(1, presses("f", 3))
        self.assertEqual(build.blocks_placed, 1, "retry: no second block")
        out = self.finish_build(s, start_seq=2)
        self.assertTrue(out["build_done"])
        self.assertEqual(build.state, "done")
        self.assertTrue(build.done_on)
        self.assertEqual(s.state, "done")
        self.assertIn(build, self.student._typing_gallery())

    def test_next_build_and_stop(self):
        s = self.TSession._start(self.student)
        first = s.build_id
        self.finish_build(s)
        s2 = self.TSession._start(self.student)
        self.assertNotEqual(s2.build_id, first)
        self.assertGreater(s2.build_id.template_id.sequence, first.template_id.sequence - 1)
        s2._word(1, presses("j", 2))
        s2._finish()
        self.assertEqual(s2.state, "stopped")
        s3 = self.TSession._start(self.student)
        self.assertEqual(s3.build_id, s2.build_id)
        self.assertEqual(s3.build_id.blocks_placed, 1)

    def test_cycle_after_all(self):
        templates = self.Template.search([("requires_milestone", "=", False)], order="sequence, id")
        for t in templates:
            self.Build.create({"student_id": self.student.id, "template_id": t.id, "state": "done",
                               "blocks_placed": t.block_count, "done_on": "2026-01-%02d" % (templates.ids.index(t.id) + 1)})
        s = self.TSession._start(self.student)
        self.assertEqual(s.build_id.template_id, templates[0])
        self.assertEqual(s.build_id.state, "building")

    def test_milestone_build(self):
        special = self.Template.search([("requires_milestone", "=", True)])
        self.assertTrue(special)
        s = self.TSession._start(self.student)
        self.assertNotIn(s.build_id.template_id, special)
        s._finish()
        s.build_id.unlink()
        self.profile().milestone_on = "2026-03-02"
        s = self.TSession._start(self.student)
        self.assertIn(s.build_id.template_id, special)
