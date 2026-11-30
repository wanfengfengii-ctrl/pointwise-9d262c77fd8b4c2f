from http.client import RemoteDisconnected

from tests.support import DeskCase, emit_scenario, mark_body, marks_by_screen


class MarkTests(DeskCase):
    def _swapped(self, show='S'):
        original = self.open_show(show)
        first = self.present(f'{show}-first-left', original, 'left')['shown']
        swapped = self.layout('swap', 'swap', show=show)
        second = self.present(f'{show}-swapped-left', swapped, 'left')['shown']
        self.assertEqual((first['exhibit'], second['exhibit']), ('A', 'B'))
        return first, second

    def test_mark_kind_roundtrip(self):
        _, shown = self._swapped()
        arrow = mark_body('arrow', shown, 'exhibit', '上沿箭头')
        label = mark_body('label', shown, 'screen', '本屏从左侧看')
        arrow_receipt = self.post('/marks', arrow)
        label_receipt = self.post('/marks', label)
        self.assertEqual(arrow_receipt['target'], {'kind': 'exhibit', 'id': 'B'})
        self.assertEqual(label_receipt['target'], {'kind': 'screen', 'id': 'left'})
        self.assertEqual(arrow_receipt['shown'], shown)
        self.assertEqual(label_receipt['shown'], shown)
        self.assertEqual(marks_by_screen(self.get('/views/S')), {'left': ['arrow', 'label'], 'right': []})
        self.layout('undo', 'undo', swap_id='swap')
        self.assertEqual(marks_by_screen(self.get('/views/S')), {'left': ['label'], 'right': ['arrow']})
        self.assertEqual(self.get('/marks/arrow'), arrow_receipt)
        self.assertEqual(self.get('/marks/label'), label_receipt)

    def test_undo_preserves_marks(self):
        _, shown = self._swapped()
        self.post('/marks', mark_body('p-exhibit', shown, 'exhibit', '展品重点'))
        self.post('/marks', mark_body('p-screen', shown, 'screen', '左屏说明'))
        restored = self.layout('undo', 'undo', swap_id='swap')
        current = self.get('/views/S')
        self.assertEqual([screen['exhibit'] for screen in current['screens']], ['A', 'B'])
        self.assertEqual(marks_by_screen(current), {'left': ['p-screen'], 'right': ['p-exhibit']})
        new_left = self.present('restored-left', restored, 'left')['shown']
        new_right = self.present('restored-right', restored, 'right')['shown']
        self.assertEqual(new_left['marks'], current['screens'][0]['marks'])
        self.assertEqual(new_right['marks'], current['screens'][1]['marks'])

    def test_invalid_undo(self):
        _, shown = self._swapped()
        self.post('/marks', mark_body('keep', shown, 'exhibit', '展品重点'))
        before = self.get('/views/S')
        self.assertEqual(self.layout('bad', 'undo', swap_id='unknown', status=409),
                         {'error': 'swap_not_applicable'})
        self.assertEqual(self.get('/views/S'), before)
        self.layout('undo', 'undo', swap_id='swap')
        after = self.get('/views/S')
        self.assertEqual(self.layout('duplicate', 'undo', swap_id='swap', status=409),
                         {'error': 'swap_not_applicable'})
        self.assertEqual(self.get('/views/S'), after)

    def test_swap_undo_with_late_reports(self):
        for show, early in [('S', 'screen'), ('T', 'exhibit')]:
            with self.subTest(early=early):
                opening = self.open_show(show)
                first = self.present(f'{show}-old', opening, 'left')['shown']
                a, b, label = (f'{show}-{suffix}' for suffix in ('a', 'b', 'label'))
                for number in (a, b, label):
                    self.controls.pause('mark', number)
                arrow_a = mark_body(a, first, 'exhibit', '上沿箭头')
                receipt_a = self.post('/marks', arrow_a)
                swapped = self.layout('swap', 'swap', show=show)
                second = self.present(f'{show}-new', swapped, 'left')['shown']
                arrow_b = mark_body(b, second, 'exhibit', '上沿箭头')
                left_label = mark_body(label, second, 'screen', '本屏从左侧看')
                receipt_b = self.post('/marks', arrow_b)
                receipt_label = self.post('/marks', left_label)
                self.assertEqual(marks_by_screen(self.get(f'/views/{show}')), {'left': [], 'right': []})

                order = [(label, left_label), (b, arrow_b)]
                if early == 'exhibit':
                    order.reverse()
                (early_id, early_body), (late_id, late_body) = order
                self.controls.release('mark', early_id)
                self.post('/marks', early_body)
                self.assertEqual(marks_by_screen(self.get(f'/views/{show}')), {'left': [early_id], 'right': []})
                self.layout('undo', 'undo', show=show, swap_id='swap')
                intermediate_expected = {'left': [label], 'right': []} if early == 'screen' else {'left': [], 'right': [b]}
                intermediate = marks_by_screen(self.get(f'/views/{show}'))
                self.assertEqual(intermediate, intermediate_expected)
                for number, body in [(late_id, late_body), (a, arrow_a)]:
                    self.controls.release('mark', number)
                    self.post('/marks', body)

                current = self.get(f'/views/{show}')
                expected = {'left': [a, label], 'right': [b]}
                actual = marks_by_screen(current)
                self.assertEqual(actual, expected)
                self.assertEqual([screen['exhibit'] for screen in current['screens']], ['A', 'B'])
                source_checks = [
                    (a, receipt_a, first, {'kind': 'exhibit', 'id': 'A'}),
                    (b, receipt_b, second, {'kind': 'exhibit', 'id': 'B'}),
                    (label, receipt_label, second, {'kind': 'screen', 'id': 'left'}),
                ]
                for number, receipt, source, target in source_checks:
                    self.assertEqual(receipt['shown'], source)
                    self.assertEqual(receipt['target'], target)
                    self.assertEqual(self.get(f'/marks/{number}'), receipt)
                closed = self.closeout(f'close-{show}', show=show)
                downstream = marks_by_screen(closed['view'])
                self.assertEqual(downstream, expected)
                emit_scenario(
                    'v4', input={'show': show, 'early': early, 'requests': [arrow_a, arrow_b, left_label]},
                    expected={'after_undo': intermediate_expected, 'after_reports': expected},
                    actual={'after_undo': intermediate, 'after_reports': actual},
                    downstream_expected=expected, downstream_actual=downstream,
                    code_paths=['app/marks/acceptance.py', 'app/marks/delivery.py', 'app/layout/swaps.py',
                                'app/layout/views.py', 'app/archive/snapshots.py'],
                    oracle='左屏两次实显依次为 A、B。撤销后手工对照展品现位和屏位原位。',
                )

    def test_reject_unshown_number(self):
        self.open_show()
        body = mark_body('unshown', {'show': 'S', 'shown_id': 'never-shown'}, 'exhibit', '箭头')
        self.assertEqual(self.post('/marks', body, 422), {'error': 'shown_evidence_required'})
        self.assertEqual(self.get('/marks/unshown', 404), {'error': 'mark_not_found'})
        self.assertEqual(marks_by_screen(self.get('/views/S')), {'left': [], 'right': []})

    def test_reject_other_show_evidence(self):
        first = self.open_show()
        shown = self.present('from-S', first, 'left')['shown']
        self.open_show('T')
        invalid = mark_body('cross-show', shown, 'screen', '左屏说明', show='T')
        self.assertEqual(self.post('/marks', invalid, 422), {'error': 'shown_evidence_required'})
        self.assertEqual(self.get('/marks/cross-show', 404), {'error': 'mark_not_found'})
        self.assertEqual(self.closeout(show='T')['marks'], [])

    def test_restart_after_lost_response(self):
        _, shown = self._swapped()
        body = mark_body('lost', shown, 'exhibit', '原箭头')
        self.controls.lost_responses.add(('/marks', 'lost'))
        with self.assertRaises(RemoteDisconnected):
            self.desk.request('POST', '/marks', body)
        original = self.get('/marks/lost')
        self.assertEqual(original['shown'], shown)
        self.assertEqual(original['target'], {'kind': 'exhibit', 'id': 'B'})
        self.layout('undo', 'undo', swap_id='swap')
        before = self.get('/views/S')
        self.restart()
        self.assertEqual(self.post('/marks', body), original)
        self.assertEqual(self.post('/marks', {**body, 'content': '改过的箭头'}, 409), {'error': 'mark_conflict'})
        self.assertEqual(self.get('/marks/lost'), original)
        self.assertEqual(self.get('/views/S'), before)
        self.assertEqual(marks_by_screen(before), {'left': [], 'right': ['lost']})

    def test_changed_content_preserves_original(self):
        opening = self.open_show()
        shown = self.present('original', opening, 'left')['shown']
        body = mark_body('same-number', shown, 'screen', '  原说明  ')
        original = self.post('/marks', body)
        self.assertEqual(self.post('/marks', {**body, 'content': '原说明'}, 409), {'error': 'mark_conflict'})
        self.assertEqual(self.get('/marks/same-number'), original)
        self.assertEqual(self.get('/views/S')['screens'][0]['marks'][0]['content'], '  原说明  ')

    def test_delivery_replay(self):
        opening = self.open_show()
        shown = self.present('draw', opening, 'right')['shown']
        body = mark_body('deliver', shown, 'exhibit', '右屏展品重点')
        self.controls.lost_acknowledgements.add('deliver')
        receipt = self.post('/marks', body)
        view = self.get('/views/S')
        self.assertEqual(marks_by_screen(view), {'left': [], 'right': ['deliver']})
        self.restart()
        self.assertEqual(self.post('/marks', body), receipt)
        self.assertEqual(self.post('/marks', body), receipt)
        self.assertEqual(self.controls.mark_acknowledgements, ['deliver', 'deliver'])
        self.assertEqual(self.get('/views/S'), view)
        self.assertEqual(self.closeout()['receipt']['mark_ids'], ['deliver'])
