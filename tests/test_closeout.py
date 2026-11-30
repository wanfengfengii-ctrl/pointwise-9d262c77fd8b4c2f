from tests.support import DeskCase, emit_scenario, mark_body, marks_by_screen


class CloseoutTests(DeskCase):
    def test_close_and_read_after_restart(self):
        opening = self.open_show()
        left = self.present('close-left', opening, 'left')['shown']
        issued = self.post('/marks', mark_body('note', left, 'screen', '左屏说明'))
        current = self.get('/views/S')
        sealed = self.closeout()
        self.assertEqual(sealed['status'], 'sealed')
        self.assertEqual(sealed['view'], current)
        self.assertEqual(sealed['shown'], [left])
        self.assertEqual(sealed['marks'][0]['target'], {'kind': 'screen', 'id': 'left'})
        self.assertEqual(sealed['receipt'], {
            'closeout_id': 'close', 'show': 'S', 'layout_id': opening['layout_id'],
            'shown_ids': [left['shown_id']], 'mark_ids': ['note'],
        })
        self.restart()
        self.assertEqual(self.get('/closeouts/close'), sealed)
        self.assertEqual(self.closeout(), sealed)
        self.assertEqual(self.get('/marks/note'), issued)
        self.assertEqual(self.get('/closeouts/missing', 404), {'error': 'closeout_not_found'})
        self.assertEqual(self.closeout(show='T', status=409), {'error': 'closeout_conflict'})

    def test_shown_history(self):
        opening = self.open_show()
        first_right = self.present('r-old', opening, 'right')['shown']
        first_left = self.present('l-old', opening, 'left')['shown']
        swapped = self.layout('swap', 'swap')
        next_left = self.present('l-new', swapped, 'left')['shown']
        next_right = self.present('r-new', swapped, 'right')['shown']
        self.post('/marks', mark_body('arrow', next_left, 'exhibit', '箭头'))
        self.layout('undo', 'undo', swap_id='swap')
        sealed = self.closeout()
        original_order = [first_right, first_left, next_left, next_right]
        self.assertEqual(sealed['shown'], original_order)
        self.assertEqual([(item['screen'], item['exhibit'], item['revision']) for item in sealed['shown']],
                         [('right', 'B', 'r1'), ('left', 'A', 'r1'), ('left', 'B', 'r1'), ('right', 'A', 'r1')])
        self.assertEqual(marks_by_screen(sealed['view']), {'left': [], 'right': ['arrow']})
        self.assertEqual(sealed['marks'][0]['shown_id'], next_left['shown_id'])
        self.present('reused-layout', opening, 'left')
        self.restart()
        self.assertEqual(self.get('/closeouts/close'), sealed)

    def test_pending_gap_and_original_boundary(self):
        opening = self.open_show()
        source = self.present('original', opening, 'left')['shown']
        first = mark_body('a-first', source, 'exhibit', '先受理')
        second = mark_body('b-second', source, 'screen', '后受理')
        self.controls.pause('mark', 'a-first')
        first_receipt = self.post('/marks', first)
        self.post('/marks', second)
        expected_pending = {
            'status': 'pending', 'closeout_id': 'close', 'show': 'S',
            'missing_shown': [], 'missing_marks': ['a-first'],
        }
        pending = self.closeout(status=202)
        self.assertEqual(pending, expected_pending)
        self.assertEqual(self.get('/closeouts/close', 404), {'error': 'closeout_pending'})
        self.restart()
        self.assertEqual(self.closeout(status=202), expected_pending)
        swapped = self.layout('later', 'swap')
        later = self.present('later-view', swapped, 'left')['shown']
        self.post('/marks', mark_body('c-extra', later, 'screen', '不在旧闭场范围'))
        self.assertEqual(self.closeout(status=202), expected_pending)
        self.controls.release('mark', 'a-first')
        self.assertEqual(self.post('/marks', first), first_receipt)
        sealed = self.closeout()
        self.assertEqual(sealed['view']['layout_id'], opening['layout_id'])
        self.assertEqual(sealed['shown'], [source])
        self.assertEqual([report['content'] for report in sealed['marks']], ['先受理', '后受理'])
        self.assertEqual(sealed['receipt']['mark_ids'], ['a-first', 'b-second'])
        expected_projection = {'left': ['a-first', 'b-second'], 'right': []}
        sealed_projection = marks_by_screen(sealed['view'])
        self.assertEqual(sealed_projection, expected_projection)
        self.assertEqual(self.get('/closeouts/close'), sealed)
        emit_scenario(
            'v8.gap', input={'held': first, 'received': second, 'later_shown_id': later['shown_id']},
            expected=expected_pending, actual=pending,
            downstream_expected=expected_projection, downstream_actual=sealed_projection,
            code_paths=['app/archive/boundaries.py', 'app/archive/reconciliation.py', 'app/archive/snapshots.py'],
            oracle='首次闭场范围只有左 A 的一幅实显和两个点标号，后到的新受理在原范围之外。',
        )

    def test_shown_gap_with_all_marks_received(self):
        opening = self.open_show()
        left = self.present('left', opening, 'left')['shown']
        self.controls.pause('shown', 'shown-right')
        right_receipt = self.present('right', opening, 'right')
        right = right_receipt['shown']
        self.post('/marks', mark_body('east', right, 'exhibit', '右屏展品'))
        self.assertEqual(marks_by_screen(self.get('/views/S')), {'left': [], 'right': ['east']})
        pending = self.closeout(status=202)
        self.assertEqual(pending['missing_shown'], [right['shown_id']])
        self.assertEqual(pending['missing_marks'], [])
        self.assertEqual(self.get('/closeouts/close', 404), {'error': 'closeout_pending'})
        self.controls.release('shown', right['shown_id'])
        self.assertEqual(self.present('right', opening, 'right'), right_receipt)
        sealed = self.closeout()
        self.assertEqual(sealed['shown'], [left, right])
        self.assertEqual(sealed['receipt']['shown_ids'], [left['shown_id'], right['shown_id']])
        self.assertEqual(sealed['marks'][0]['shown_id'], right['shown_id'])

    def test_close_without_marks(self):
        opening = self.open_show()
        shown = self.present('only-shown', opening, 'left')['shown']
        sealed = self.closeout()
        self.assertEqual(sealed['status'], 'sealed')
        self.assertEqual(sealed['shown'], [shown])
        self.assertEqual(sealed['marks'], [])
        self.assertEqual(sealed['receipt']['mark_ids'], [])
        self.assertEqual(marks_by_screen(sealed['view']), {'left': [], 'right': []})
