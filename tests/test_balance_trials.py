from tests.support import DeskCase


SCREENS = ('left', 'right')


class BalanceTrialTests(DeskCase):
    def _open_pair(self, show='S', right_level=None):
        opening = self.open_show(show)
        self.present(f'{show}-first-left', opening, 'left')
        body = {'show': show, 'request_id': f'{show}-first-right', 'screen': 'right',
                'layout_id': opening['layout_id']}
        if right_level is not None:
            body['level'] = right_level
        self.post('/presentations', body)
        return opening

    def _sign(self, layout, left, right, trial_id='pair', show=None, status=200):
        return self.post('/balance-trials', {
            'show': layout['show'] if show is None else show,
            'trial_id': trial_id, 'candidates': {'left': left, 'right': right},
        }, status)

    def _take(self, layout, screen, level, trial_id='pair', request_id=None, status=200):
        return self.post('/presentations', {
            'show': layout['show'], 'request_id': request_id or f'{layout["show"]}-take-{screen}',
            'screen': screen, 'layout_id': layout['layout_id'],
            'level': level, 'trial_id': trial_id,
        }, status)

    def test_sign_snapshot_guarantee(self):
        layout = self._open_pair()
        body = {'show': 'S', 'trial_id': 'pair',
                'candidates': {'left': [2, 2], 'right': [1, 2]}}
        signed = self.post('/balance-trials', body)
        self.assertEqual(signed['tickets'], {'left': [2], 'right': [1, 2]})
        self.assertTrue(signed['policy'].strip())
        self.assertEqual(signed['show'], 'S')
        self.assertEqual(signed['trial_id'], 'pair')
        # Same number and parameters replays the signed response.
        self.assertEqual(self.post('/balance-trials', body), signed)

    def test_candidate_is_largest_feasible_set(self):
        layout = self._open_pair()
        signed = self._sign(layout, [1, 2, 3], [1, 2, 3])
        self.assertEqual(signed['tickets'], {'left': [1, 2, 3], 'right': [2]})
        # 3 on the left survives while the right may still take its whole set.
        self._take(layout, 'left', 3)
        self._take(layout, 'right', 2)

    def test_unsafe_second_take_rejected(self):
        layout = self._open_pair()
        signed = self._sign(layout, [1, 3], [2])
        self.assertEqual(signed['tickets'], {'left': [1, 3], 'right': [2]})
        self._take(layout, 'left', 1)
        # Right's 2 is still redeemable, so a later left show at 3 must fail.
        self._take(layout, 'left', 3, status=409)
        self._take(layout, 'right', 2)

    def test_odd_candidates_cannot_pair(self):
        layout = self._open_pair()
        # 3 and 1 would be taken together, so the pair can never be within one
        # level; nothing may be signed from these candidates.
        self.assertEqual(self._sign(layout, [3], [1], status=409),
                         {'error': 'no_trial_combination'})
        signed = self._sign(layout, [1, 2, 3], [2])
        self.assertEqual(signed['tickets'], {'left': [1, 2, 3], 'right': [2]})
        self._take(layout, 'left', 3)
        self._take(layout, 'right', 2)

    def test_impossible_signature(self):
        layout = self._open_pair()
        body = {'show': 'S', 'trial_id': 'pair', 'candidates': {'left': [3], 'right': [1]}}
        # Left starts at 2, so 3 is allowed; but then the right may only take
        # 2, so a right candidate of 1 with no 2 leaves nothing compatible.
        self.assertEqual(self.post('/balance-trials', body, 409),
                         {'error': 'no_trial_combination'})
        # Unsigned does not block a later valid request with another number.
        signed = self._sign(layout, [2], [1, 2], trial_id='later')
        self.assertEqual(signed['tickets'], {'left': [2], 'right': [1, 2]})

    def test_evidence_required(self):
        self.open_show()
        self.assertEqual(self.post('/balance-trials', {
            'show': 'S', 'trial_id': 'pair', 'candidates': {'left': [2], 'right': [2]},
        }, 409), {'error': 'trial_evidence_required'})
        self.assertEqual(self.post('/balance-trials', {
            'show': 'T', 'trial_id': 'pair', 'candidates': {'left': [2], 'right': [2]},
        }, 404), {'error': 'show_not_found'})

    def test_one_group_per_show(self):
        layout = self._open_pair()
        self._sign(layout, [2], [1, 2], trial_id='first')
        self.assertEqual(self._sign(layout, [2], [2], trial_id='second', status=409),
                         {'error': 'trial_already_signed'})
        self._take(layout, 'left', 2, trial_id='first')
        self._take(layout, 'right', 1, trial_id='first')

    def test_changed_parameters_conflict(self):
        layout = self._open_pair()
        self._sign(layout, [2], [1, 2], trial_id='pair')
        self.assertEqual(self._sign(layout, [2], [2, 1], trial_id='pair', status=409),
                         {'error': 'trial_conflict'})
        self.assertEqual(self._sign(layout, [2], [1, 2], trial_id='other', status=409),
                         {'error': 'trial_already_signed'})

    def test_ordinary_presentation_window(self):
        layout = self._open_pair()
        # With 3 signed on the left, every right show must stay within one of
        # 3 while the left ticket is still redeemable.
        signed = self._sign(layout, [3], [1, 2])
        self.assertEqual(signed['tickets'], {'left': [3], 'right': [2]})
        self.assertEqual(self.post('/presentations', {
            'show': 'S', 'request_id': 'bad-right', 'screen': 'right',
            'layout_id': layout['layout_id'], 'level': 1,
        }, 409), {'error': 'ordinary_level_conflict'})
        ordinary = self.post('/presentations', {
            'show': 'S', 'request_id': 'ordinary-right', 'screen': 'right',
            'layout_id': layout['layout_id'], 'level': 3,
        })
        self.assertEqual(ordinary['shown']['level'], 3)
        self._take(layout, 'left', 3)
        # Once both ticket sets are used, ordinary shows are unrestricted again.
        after = self.post('/presentations', {
            'show': 'S', 'request_id': 'free-left', 'screen': 'left',
            'layout_id': layout['layout_id'], 'level': 3,
        })
        self.assertEqual(after['shown']['level'], 3)

    def test_ordinary_conflict_blocks_advance(self):
        layout = self._open_pair()
        self._sign(layout, [1], [2])
        before = self.get('/views/S')
        self.assertEqual(self.post('/presentations', {
            'show': 'S', 'request_id': 'bad-right', 'screen': 'right',
            'layout_id': layout['layout_id'], 'level': 3,
        }, 409), {'error': 'ordinary_level_conflict'})
        self.assertEqual(self.get('/views/S'), before)
        # A held show at the wrong level leaves the picture untouched too.
        self.assertEqual(self.post('/presentations', {
            'show': 'S', 'request_id': 'bad-held', 'screen': 'left',
            'layout_id': layout['layout_id'], 'level': 2, 'trial_id': 'pair',
        }, 409), {'error': 'trial_ticket_invalid'})
        self.assertEqual(self.get('/views/S'), before)

    def test_one_ticket_per_screen(self):
        layout = self._open_pair()
        self._sign(layout, [2], [1, 2])
        first = self._take(layout, 'left', 2, request_id='trial-left')
        self.assertIn('trial_id', first['shown'])
        self.assertEqual(first['shown']['level'], 2)
        self._take(layout, 'left', 2, request_id='trial-left-again', status=409)
        # The other screen still takes any original ticket level.
        right = self._take(layout, 'right', 1, request_id='trial-right')
        self.assertEqual(right['shown']['trial_id'], 'pair')
        # Both screens used: the trial is over and ordinary shows resume.
        later = self.post('/presentations', {
            'show': 'S', 'request_id': 'plain-left', 'screen': 'left',
            'layout_id': layout['layout_id'], 'level': 3,
        })
        self.assertEqual(later['shown']['level'], 3)
        self.assertNotIn('trial_id', later['shown'])

    def test_retried_show_after_redemption_is_stable(self):
        layout = self._open_pair()
        self._sign(layout, [2], [1, 2])
        taken = self._take(layout, 'left', 2, request_id='trial-left')
        self.assertEqual(self._take(layout, 'left', 2, request_id='trial-left'), taken)
        self._take(layout, 'right', 2, request_id='trial-right')

    def test_origin_fields_in_closeout(self):
        layout = self._open_pair()
        self._sign(layout, [2], [1, 2])
        left = self._take(layout, 'left', 2, request_id='trial-left')['shown']
        right = self._take(layout, 'right', 2, request_id='trial-right')['shown']
        sealed = self.closeout()
        self.assertEqual([item['shown_id'] for item in sealed['shown']][-2:],
                         [left['shown_id'], right['shown_id']])
        sealed_left = next(item for item in sealed['shown'] if item['shown_id'] == left['shown_id'])
        self.assertEqual((sealed_left['trial_id'], sealed_left['level']), ('pair', 2))
        sealed_right = next(item for item in sealed['shown'] if item['shown_id'] == right['shown_id'])
        self.assertEqual((sealed_right['trial_id'], sealed_right['level']), ('pair', 2))
        self.restart()
        self.assertEqual(self.get('/closeouts/close'), sealed)

    def test_legacy_shows_keep_original_shape(self):
        opening = self.open_show()
        left = self.present('legacy-left', opening, 'left')['shown']
        self.assertNotIn('level', left)
        self.assertNotIn('trial_id', left)
        sealed = self.closeout()
        self.assertEqual(sealed['shown'], [left])

    def test_redeem_after_restart(self):
        layout = self._open_pair()
        signed = self._sign(layout, [2], [1, 2])
        self.restart()
        self.assertEqual(self._sign(layout, [2], [1, 2]), signed)
        self._take(layout, 'left', 2)
        self.restart()
        self._take(layout, 'left', 2, request_id='second-left-try', status=409)
        self._take(layout, 'right', 2, request_id='right-try')
