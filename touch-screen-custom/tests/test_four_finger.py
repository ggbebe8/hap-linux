import importlib.util
from pathlib import Path
from unittest.mock import Mock, patch
import pytest
from touchgesture.input import StrokeRecorder, MultiFingerRecorder, TwoFingerRecorder
from touchgesture.recognition import recognize, match
from touchgesture.rotation import DisplayState, rotate_points
from touchgesture.preview import GesturePreview
from touchgesture.rotation import StrokeOrientation
from test_two_finger import frame, down, move, lift, cfg


def swipe(mode='valid', rotation=0):
    def xy(x, y): return (y, 1000-x) if rotation == 90 else (x, y)
    events = []
    for i in range(4):
        events += frame(down(i, i+1, *xy(100+200*i, 200)), 300 if mode == 'late' and i == 3 else i*30)
    if mode == 'extra': events += frame(down(4, 5, 900, 200)+lift(4), 110)
    if mode == 'replace': events += frame(lift(3)+down(3, 9, 700, 200), 110)
    for tick, y in [(120, 350), (200, 550)]:
        changes = []
        for i in range(4):
            yy = 200 if mode == 'stationary' and i == 3 else (100 if mode == 'opposite' and i == 3 else y)
            changes += move(i, *xy(100+200*i, yy))
        events += frame(changes, tick if mode != 'late' else tick+300)
    for i in range(4): events += frame(lift(i), 2000 if mode == 'slow' else 250+i*20)
    return events


def record(events):
    single = StrokeRecorder(lambda x,y: (x/1000,y/1000)); single.blocked = False
    four = MultiFingerRecorder(single, 4); two = TwoFingerRecorder(single)
    groups, pairs, singles = [], [], []
    for event in events:
        a = single.feed(event); b = two.feed(event); c = four.feed(event)
        if a is not None: singles.append(a)
        if b is not None: pairs.append(b)
        if c is not None: groups.append(c)
    assert not singles and not pairs
    return groups


@pytest.mark.parametrize('rotation', [0,90])
def test_four_fingers_down_lock_once(rotation):
    groups = record(swipe(rotation=rotation)); assert len(groups) == 1
    config = cfg()
    results = [recognize(rotate_points(track, DisplayState(0,'test',rotation//90),config),config['recognition']) for track in groups[0]]
    assert all(not r.reason and r.sequence == ('DOWN',) for r in results)
    assert match(results[0],config['gestures'],4)['action']['keys'] == ['SUPER','L']


@pytest.mark.parametrize('mode',['extra','replace','late','slow'])
def test_invalid_four_contacts_cancel(mode): assert not record(swipe(mode))


@pytest.mark.parametrize('mode',['stationary','opposite','valid'])
def test_all_four_paths_must_match(mode):
    from touchgesture.cli import main
    config=cfg(); config['preview']=False
    dev=Mock(); dev.read_loop.return_value=iter(swipe(mode))
    rec=StrokeRecorder(lambda x,y:(x/1000,y/1000));rec.blocked=False
    with patch('touchgesture.cli.MousePriority.events',lambda self,dev:dev.read_loop()), \
         patch('touchgesture.cli.load_config',return_value=config), \
         patch('touchgesture.cli.select_device',return_value=dev), \
         patch('touchgesture.cli.describe',return_value='test'), \
         patch('touchgesture.cli.initialize_recorder',return_value=rec), \
         patch('touchgesture.cli.ActionExecutor') as executor:
        assert main(['--dry-run'])==1
        if mode == 'valid':
            executor.return_value.execute.assert_called_once()
            assert executor.return_value.execute.call_args.args[0]['action']['keys'] == ['SUPER','L']
        else:
            executor.return_value.execute.assert_not_called()


def test_four_finger_preview_and_release():
    config=cfg(); ui=Mock(); preview=GesturePreview(config,ui)
    single=StrokeRecorder(lambda x,y:(x/1000,y/1000));single.blocked=False
    four=MultiFingerRecorder(single,4); orientation=StrokeOrientation(config)
    for event in swipe()[:-12]:
        single.feed(event);four.feed(event)
        if four.tracks and orientation.start is None: orientation.begin()
    preview.update(.2,single,four,orientation,orientation)
    assert ui.show.call_args.args[0]==('화면 잠금','↓')
    assert not record(swipe()[:-3])


def test_config_migration_preserves_comments_and_is_idempotent(tmp_path):
    spec=importlib.util.spec_from_file_location('migrate',Path(__file__).parents[1]/'scripts/add-lock-gesture.py')
    module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
    path=tmp_path/'config.yaml'
    path.write_text('# custom\ngestures:\n  - name: custom\n    sequence: [UP]\n    action: {type: key, keys: [W]}\npreview: false\n')
    assert module.migrate(path)
    assert path.read_text().startswith('# custom\n')
    assert 'preview: false' in path.read_text()
    assert not module.migrate(path)
    assert len(list(tmp_path.glob('*.bak')))==1
