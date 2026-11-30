import json
import tempfile
from pathlib import Path

from tests.support import LiveDesk, TransportControls, load_sample, mark_body, marks_by_screen


def request(desk, method, path, body=None, *, expected=200):
    status, result = desk.request(method, path, body)
    if status != expected:
        raise RuntimeError(f'{method} {path}: HTTP {status}, expected {expected}: {result}')
    return result


def run(desk, controls, sample):
    show = 'weekend'
    for exhibit in sample['exhibits']:
        request(desk, 'POST', '/exhibits', exhibit)

    def layout(number, action, **extra):
        return request(desk, 'POST', '/layouts', {'show': show, 'op_id': number, 'action': action, **extra})

    def present(number, placement, screen):
        return request(desk, 'POST', '/presentations', {
            'show': show, 'request_id': number, 'layout_id': placement['layout_id'], 'screen': screen,
        })['shown']

    slots = sample['slots']
    opening = layout('open', 'arrange', slots=slots)
    preview = layout('trial', 'preview', slots={'left': slots['right'], 'right': slots['left']})
    first_left = present('initial-left', opening, 'left')
    first_right = present('initial-right', opening, 'right')
    swapped = layout('change', 'swap')
    next_left = present('swapped-left', swapped, 'left')
    next_right = present('swapped-right', swapped, 'right')

    controls.pause('mark', 'arrow')
    arrow = mark_body('arrow', next_left, 'exhibit', sample['annotations']['arrow'])
    label = mark_body('label', next_left, 'screen', sample['annotations']['screen'])
    original_arrow = request(desk, 'POST', '/marks', arrow)
    original_label = request(desk, 'POST', '/marks', label)
    layout('restore', 'undo', swap_id=swapped['swap_id'])
    before = request(desk, 'GET', f'/views/{show}')
    close = {'show': show, 'closeout_id': 'evening'}
    waiting = request(desk, 'POST', '/closeouts', close, expected=202)
    controls.release('mark', 'arrow')
    repeated = request(desk, 'POST', '/marks', arrow)
    current = request(desk, 'GET', f'/views/{show}')
    sealed = request(desk, 'POST', '/closeouts', close)

    if [panel['exhibit'] for panel in preview['screens']] != ['B', 'A']:
        raise RuntimeError('试显未显示候选展品位置')
    if [first_left['exhibit'], first_right['exhibit'], next_left['exhibit'], next_right['exhibit']] != ['A', 'B', 'B', 'A']:
        raise RuntimeError('实际出画与正式编排不符')
    if marks_by_screen(before) != {'left': ['label'], 'right': []} or waiting['missing_marks'] != ['arrow']:
        raise RuntimeError('撤销后的已收点标或待核清单不符')
    if marks_by_screen(current) != {'left': ['label'], 'right': ['arrow']}:
        raise RuntimeError('当前点标归属不符')
    if repeated != original_arrow or request(desk, 'GET', '/marks/label') != original_label:
        raise RuntimeError('重投改变了原首执')
    if sealed['shown'] != [first_left, first_right, next_left, next_right] or sealed['view'] != current:
        raise RuntimeError('闭场固定件与实显序列或正式双屏不符')
    return {'preview': preview, 'pending': waiting, 'current': current,
            'receipts': [original_arrow, original_label], 'sealed': sealed}


def main():
    controls = TransportControls()
    with tempfile.TemporaryDirectory() as directory:
        database = Path(directory) / 'demo.sqlite3'
        with LiveDesk(database, controls) as desk:
            results = run(desk, controls, load_sample())
        with LiveDesk(database) as reopened:
            if request(reopened, 'GET', '/closeouts/evening') != results['sealed']:
                raise RuntimeError('重开后未领到原闭场件')
    print(json.dumps(results, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
