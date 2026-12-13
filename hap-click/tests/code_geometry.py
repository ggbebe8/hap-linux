# Runs inside the isolated integration session, using its helpers.
import gi
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi
profile = Path(os.environ['HAP_TEST_DIR']) / 'code-profile'
log = (profile.parent / 'code.log').open('w')
code = subprocess.Popen(['/usr/share/code/code', '--no-sandbox', '--disable-gpu',
    '--ozone-platform=wayland', '--force-renderer-accessibility', '--disable-extensions',
    '--skip-welcome', '--skip-release-notes', '--user-data-dir=' + str(profile),
    '--shared-data-dir=' + str(profile.parent / 'code-shared'),
    '--extensions-dir=' + str(profile.parent / 'code-extensions'),
    '--disable-workspace-trust', '--disable-updates', '--password-store=basic', '--locale=en',
    '--new-window'], stdout=log, stderr=log)
try:
    for _ in range(150):
        windows = json.loads(shell('Windows')[0])
        window = next((w for w in windows if 'Visual Studio Code' in w['title']), None)
        if window:
            break
        time.sleep(.2)
    assert window, windows
    shell('Prepare', '(s)', (window['title'],))
    time.sleep(20)  # Wait for first-run workbench/agent-host initialization.
    window = next(w for w in json.loads(shell('Windows')[0]) if w['pid'] == window['pid'])
    shell('Resize')
    time.sleep(3)
    # Electron replaces its initial accessibility tree and can resize during
    # workbench startup. A cancelled overlay is correct in that case; rescan
    # the settled UI rather than selecting labels from a superseded layout.
    selected = None
    for attempt in range(3):
        payload = None
        for _ in range(12):
            current = state()
            try:
                payload = json.loads(call('Scan', '(us)', (window['pid'], current['focus']))[0])
            except GLib.Error:
                time.sleep(.5)
                continue
            if any(h['name'].startswith('Toggle Panel') for h in payload['hints']):
                break
            time.sleep(.5)
        assert payload and any(h['name'].startswith('Toggle Panel') for h in payload['hints']), payload
        call('Cancel', '(s)', (payload['session'],))
        shortcut()
        try:
            result = wait_hints()
        except AssertionError:
            if attempt == 2: raise
            time.sleep(1)
            continue
        selected = next((h for h in result['hints'] if h['name'].startswith('Toggle Panel')),None)
        if selected: break
        stroke(0xff1b)
        time.sleep(1)
    assert selected, result
    shell('Capture', '(s)', (str(profile.parent / 'code-hints.png'),))
    assert selected['pointer'], selected
    for letter in selected['label']:
        stroke(ord(letter.lower()))
    time.sleep(1)
    after = state()
    assert abs(after['pointer'][0] - selected['x'] - 12) <= 1, (selected, after)
    assert abs(after['pointer'][1] - selected['y'] - 10) <= 1, (selected, after)
    shell('Capture', '(s)', (str(profile.parent / 'code-panel.png'),))
    # Inspect the panel directly: its tabs need not expose a clickable Action.
    Atspi.init()
    desktop = Atspi.get_desktop(0)
    app = next(desktop.get_child_at_index(i) for i in range(desktop.get_child_count())
               if desktop.get_child_at_index(i).get_process_id() == window['pid'])
    pending, found = [app], False
    while pending:
        node = pending.pop()
        if node.get_name() == 'Output':
            found = node.get_state_set().contains(Atspi.StateType.SHOWING)
            if found:
                break
        pending.extend(node.get_child_at_index(i) for i in range(node.get_child_count()))
    assert found, 'The actual Output panel tab was not visible after the hint click'
    print('PASS: real VSCode hint location matches pointer and opens the panel')
finally:
    code.terminate()
    code.wait(timeout=10)
    log.close()
