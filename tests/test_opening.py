from app.__main__ import initialize_database
from tests.support import DeskCase


class OpeningTests(DeskCase):
    def test_open(self):
        self.assertEqual(self.get('/views/S', 404), {'error': 'show_not_found'})
        opening = self.open_show()
        left = self.present('first-left', opening, 'left')['shown']
        right = self.present('first-right', opening, 'right')['shown']
        self.assertEqual([(view['screen'], view['exhibit'], view['revision']) for view in (left, right)],
                         [('left', 'A', 'r1'), ('right', 'B', 'r1')])
        self.assertEqual([view['text'] for view in (left, right)], [card['text'] for card in self.sample['exhibits']])
        self.assertEqual([view['layout_id'] for view in (left, right)], [opening['layout_id']] * 2)
        screens = self.get('/views/S')['screens']
        self.assertEqual([(panel['exhibit'], panel['marks']) for panel in screens], [('A', []), ('B', [])])

    def test_fixed_revision(self):
        self.open_show()
        self.post('/exhibits', {'exhibit': 'A', 'revision': 'r2', 'text': '新版正文。'})
        opening = self.layout('specified', 'arrange', slots=self.sample['slots'])
        shown = self.present('fixed-left', opening, 'left')['shown']
        self.assertEqual((shown['exhibit'], shown['revision'], shown['text']),
                         ('A', 'r1', '旧搪瓷水壶，壶口保留原来的蓝边。'))
        self.assertEqual(self.get('/views/S')['screens'][0]['revision'], 'r1')

    def test_registration_conflict(self):
        opening = self.open_show()
        old = self.sample['exhibits'][0]
        self.assertEqual(self.post('/exhibits', {**old, 'text': ' \t '}, 400), {'error': 'invalid_text'})
        self.assertEqual(self.post('/exhibits', {**old, 'text': '改了第一版'}, 409), {'error': 'revision_conflict'})
        self.assertEqual(self.present('left', opening, 'left')['shown']['text'], old['text'])

    def test_repeat_init(self):
        self.open_show()
        revision = {'exhibit': 'A', 'revision': 'user-r2', 'text': '  值班员补记的修订。  '}
        self.post('/exhibits', revision)
        slots = {**self.sample['slots'], 'left': {'exhibit': 'A', 'revision': 'user-r2'}}
        layout = self.layout('user-layout', 'arrange', slots=slots)
        shown = self.present('user-view', layout, 'left')
        initialize_database(self.db)
        initialize_database(self.db)
        self.restart()
        self.assertEqual(self.post('/exhibits', revision), revision)
        self.assertEqual(self.get('/views/S')['layout_id'], layout['layout_id'])
        self.assertEqual(self.present('user-view', layout, 'left'), shown)
        self.assertEqual(self.get('/views/S')['screens'][0]['text'], revision['text'])
        self.assertEqual(len(self.closeout()['shown']), 1)

    def test_screen_selection(self):
        opening = self.open_show()
        right = self.present('r0', opening, 'right')['shown']
        left = self.present('l0', opening, 'left')['shown']
        self.assertEqual((right['screen'], right['exhibit'], right['text']),
                         ('right', 'B', '木工刨，握柄已被长年的使用磨亮。'))
        self.assertEqual((left['screen'], left['exhibit'], left['text']),
                         ('left', 'A', '旧搪瓷水壶，壶口保留原来的蓝边。'))
        self.assertIsNone(right['previous_shown_id'])
        self.assertIsNone(left['previous_shown_id'])
        second_right = self.present('r1', opening, 'right')['shown']
        second_left = self.present('l1', opening, 'left')['shown']
        self.assertEqual(second_right['previous_shown_id'], right['shown_id'])
        self.assertEqual(second_left['previous_shown_id'], left['shown_id'])
        self.assertEqual(self.closeout()['shown'], [right, left, second_right, second_left])

    def test_present_replay(self):
        opening = self.open_show()
        first = self.present('live', opening, 'left')
        second = self.present('newer', opening, 'left')
        self.assertEqual(self.present('live', opening, 'left'), first)
        self.assertEqual(self.present('live', opening, 'right', status=409), {'error': 'presentation_conflict'})
        third = self.present('third', opening, 'left')
        self.assertEqual(third['shown']['previous_shown_id'], second['shown']['shown_id'])
        self.assertEqual(self.closeout()['shown'], [first['shown'], second['shown'], third['shown']])

    def test_duplicate_exhibit_rejected(self):
        self.open_show()
        before = self.get('/views/S')
        left = self.sample['slots']['left']
        result = self.layout('invalid', 'arrange', slots={'left': left, 'right': left}, status=422)
        self.assertEqual(result, {'error': 'duplicate_exhibit'})
        self.assertEqual(self.get('/views/S'), before)

    def test_same_exhibit_two_revisions(self):
        opening = self.open_show()
        self.post('/exhibits', {'exhibit': 'A', 'revision': 'r2', 'text': '第二版'})
        slots = {'left': self.sample['slots']['left'], 'right': {'exhibit': 'A', 'revision': 'r2'}}
        result = self.layout('invalid', 'arrange', slots=slots, status=422)
        self.assertEqual(result, {'error': 'duplicate_exhibit'})
        self.assertEqual(self.get('/views/S')['layout_id'], opening['layout_id'])
        self.assertEqual(self.present('valid', opening, 'right')['shown']['exhibit'], 'B')

    def test_unknown_revision(self):
        self.open_show()
        before = self.get('/views/S')
        slots = {**self.sample['slots'], 'right': {'exhibit': 'B', 'revision': 'unknown'}}
        for action in ('arrange', 'preview'):
            with self.subTest(action=action):
                self.assertEqual(self.layout('wrong', action, slots=slots, status=422),
                                 {'error': 'revision_not_found'})
        self.assertEqual(self.get('/views/S'), before)

    def test_preview_isolation(self):
        opening = self.open_show()
        left = self.present('before-preview', opening, 'left')['shown']
        right = self.present('right-before-preview', opening, 'right')['shown']
        before = self.get('/views/S')
        slots = {'left': self.sample['slots']['right'], 'right': self.sample['slots']['left']}
        preview = self.layout('candidate', 'preview', slots=slots)
        self.assertEqual([(panel['screen'], panel['exhibit']) for panel in preview['screens']],
                         [('left', 'B'), ('right', 'A')])
        self.assertNotIn('layout_id', preview)
        self.assertTrue(all('shown_id' not in panel for panel in preview['screens']))
        for reference in ('candidate', 'L.candidate'):
            invalid = {'show': 'S', 'request_id': 'from-preview', 'screen': 'left', 'layout_id': reference}
            self.assertEqual(self.post('/presentations', invalid, 404), {'error': 'layout_not_found'})
        self.assertEqual(self.get('/views/S'), before)
        next_left = self.present('after-preview', opening, 'left')['shown']
        self.assertEqual(next_left['previous_shown_id'], left['shown_id'])
        self.assertEqual(self.closeout()['shown'], [left, right, next_left])

    def test_plain_swap_undo_and_replay(self):
        opening = self.open_show()
        swapped = self.layout('swap', 'swap')
        self.assertEqual([panel['exhibit'] for panel in self.get('/views/S')['screens']], ['B', 'A'])
        restored = self.layout('undo', 'undo', swap_id='swap')
        self.assertEqual(restored['slots'], opening['slots'])
        self.assertEqual(self.layout('swap', 'swap'), swapped)
        self.assertEqual(self.layout('undo', 'undo', swap_id='swap'), restored)
        self.assertEqual(self.get('/views/S')['layout_id'], restored['layout_id'])
        self.assertEqual(self.layout('undo', 'swap', status=409), {'error': 'layout_operation_conflict'})
        self.assertEqual([panel['marks'] for panel in self.get('/views/S')['screens']], [[], []])
