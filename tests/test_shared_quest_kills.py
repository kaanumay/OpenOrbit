"""One destroyed alien and several quests that ask for it (the panel's 'shared_quest_kills' setting)."""
import os
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

SERVER = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'server')
sys.path.insert(0, SERVER)

import quest as QU            # noqa: E402
import settings as SET        # noqa: E402

SIBELON, STREUNER = 5, 1
FIRST, SECOND = 990002, 990001      # accepted first / second (the order of accepting decides, not the id)


def quest(cid, target):
    """A one-condition quest: destroy `target` Sibelons."""
    cond = dict(id=cid, type=QU.KILL_NPC, matches=[str(SIBELON)], targetValue=target, mandatory=True, subConditions=[])
    return dict(name='Sibelons %d' % cid, kinds=[2], rewards=[], root=dict(
        id=cid * 10, ordered=False, mandatoryCount=1, modifier=[dict(condition=cond, questCase=dict(id=0, modifier=[]))]))


class SharedQuestKills(unittest.TestCase):
    def setUp(self):
        quests = {FIRST: quest(1, 2), SECOND: quest(2, 3)}
        patch = mock.patch.dict(QU.QUESTS, quests)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(SET.configure, path=False)
        self.p = types.SimpleNamespace(d={'pilot': {'level': 20, 'factionId': 1},
                                          'quests': {'active': {str(FIRST): {}, str(SECOND): {}}, 'done': []}},
                                       lock=threading.RLock(), dirty=False, ach=lambda *a, **kw: [])
        self.q = QU.Quests(self.p, log=lambda *a: None)
        self.q.map_id = 1
        self.q.list_cmd = lambda: ('QuestListCommand', {})
        for name, value in (('note', None), ('grant_title', None)):
            m = mock.patch.object(QU.RT, name, return_value=value)
            m.start()
            self.addCleanup(m.stop)
        m = mock.patch.object(QU.BOOSTER, 'mods', return_value={})
        m.start()
        self.addCleanup(m.stop)

    def setting(self, on):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        path = os.path.join(tmp.name, 'settings.json')
        SET.write(path, {'shared_quest_kills': on})
        SET.configure(path=path)

    def kill(self, npc=SIBELON, **kw):
        """-> the ids of the conditions the client is told about."""
        return [f['questConditionId'] for n, f in self.q.event('kill', npc=npc, **kw) if n == 'QuestConditionUpdateCommand']

    def values(self):
        return [self.q.values(FIRST).get('1', 0), self.q.values(SECOND).get('2', 0)]

    def test_by_default_a_kill_counts_for_every_quest(self):
        self.assertIs(SET.DEFAULTS['shared_quest_kills'], True)
        self.assertEqual(self.kill(), [1, 2])
        self.assertEqual(self.values(), [1, 1])

    def test_off_a_kill_counts_for_the_first_accepted_quest_then_the_next(self):
        self.setting(False)
        self.assertEqual(self.kill(), [1])
        self.assertEqual(self.values(), [1, 0])
        self.kill()                                         # finishes the first quest: this kill is used up
        self.assertEqual(self.p.d['quests']['done'], [FIRST])
        self.assertEqual(self.values(), [0, 0])
        self.assertEqual(self.kill(), [2])
        self.assertEqual(self.values(), [0, 1])

    def test_off_a_quest_that_does_not_need_the_alien_does_not_use_up_the_kill(self):
        self.setting(False)
        QU.QUESTS[FIRST]['root']['modifier'][0]['condition']['matches'] = [str(STREUNER)]
        self.assertEqual(self.kill(), [2])
        self.assertEqual(self.values(), [0, 1])

    def test_off_a_group_members_kill_counts_for_one_quest(self):
        self.setting(False)
        self.assertEqual(self.kill(avatar='NPC', group=True), [1])
        self.assertEqual(self.values(), [1, 0])

    def test_off_other_progress_still_counts_for_every_quest(self):
        self.setting(False)
        for qid in (FIRST, SECOND):
            QU.QUESTS[qid]['root']['modifier'][0]['condition'].update(type=QU.COLLECT_BONUS_BOX, matches=[])
        self.q.event('bonus')
        self.assertEqual(self.values(), [1, 1])


if __name__ == '__main__':
    unittest.main()
