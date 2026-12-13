"""Investigation only: clean browser profiles without force-accessibility flags."""
import sys
sys.path.insert(0,str(Path.cwd()))
from hap.accessibility import Accessibility, Atspi
import threading

folder=Path(os.environ['HAP_TEST_DIR'])
page=folder/'auto-accessibility.html'
page.write_text('''<!doctype html><title>HAP Auto AX Probe</title>
<button onclick="document.title='HAP Auto AX Activated'">HAP Auto AX Target</button>''')
backend=Accessibility()
context=GLib.MainContext.default()

def pump(seconds):
    end=time.monotonic()+seconds
    while time.monotonic()<end:
        for _ in range(100):
            if not context.pending():break
            context.iteration(False)
        time.sleep(.02)

def root_for(pid):
    desktop=Atspi.get_desktop(0)
    for i in range(desktop.get_child_count()):
        app=desktop.get_child_at_index(i)
        if app.get_process_id()!=pid:continue
        app.clear_cache()
        for j in range(app.get_child_count()):
            window=app.get_child_at_index(j)
            if window.get_state_set().contains(Atspi.StateType.SHOWING):return window
    return None

def probe(pid):
    root=root_for(pid)
    if root is None:return False,0
    stack=[root];visited=0
    while stack and visited<2000:
        node=stack.pop();visited+=1
        if node is None:continue
        try:
            if node.get_name()=='HAP Auto AX Target':return True,visited
            stack.extend(node.get_child_at_index(i) for i in range(min(node.get_child_count(),200)))
        except GLib.Error:continue
    return False,visited

def scan(pid):
    root=root_for(pid)
    if root is None:return None,0
    try:
        payload,refs=backend.scan(pid,root.get_name(),threading.Event())
    except (GLib.Error,RuntimeError,TimeoutError):return None,0
    target=next((t for t in refs.values() if t.name=='HAP Auto AX Target'),None)
    return target,len(refs)

for _ in range(60):
    try:
        shell('State')
        break
    except GLib.Error:
        pump(.2)
else:
    raise RuntimeError('Test Shell driver did not start')

events_to_watch=('object:state-changed','object:children-changed','object:property-change',
                 'object:text-changed','object:text-caret-moved','window')
results=[]
for mode in filter(None,os.environ.get('HAP_AUTO_MODES','baseline,hap-scan,listener-before,listener-after,attributes').split(',')):
    listener=None;events=[0]
    def listen():
        item=Atspi.EventListener.new(lambda *_:events.__setitem__(0,events[0]+1))
        for event_type in events_to_watch:assert item.register(event_type)
        return item
    if mode=='listener-before':listener=listen();pump(.2)
    log=(folder/f'auto-{mode}.log').open('w')
    binary=os.environ.get('HAP_CHROMIUM_BINARY','/snap/chromium/current/usr/lib/chromium-browser/chrome')
    proc=subprocess.Popen([binary,'--no-sandbox','--disable-gpu','--no-first-run',
        '--no-default-browser-check','--disable-extensions','--disable-background-networking',
        '--password-store=basic','--ozone-platform=wayland',
        '--user-data-dir='+str(folder/f'auto-profile-{mode}'),'--new-window',page.as_uri()],stdout=log,stderr=log)
    try:
        window=None
        for _ in range(60):
            window=next((w for w in json.loads(shell('Windows')[0]) if 'HAP Auto AX Probe' in w['title']),None)
            if window:break
            pump(.2)
        assert window, 'Browser did not open: '+str(log.name)
        shell('Prepare','(s)',(window['title'],));pump(1)
        pid=window['pid']
        initial,initial_count=probe(pid)
        if mode=='hap-scan':scan(pid)
        if mode=='listener-after':listener=listen()
        if mode=='attributes':
            root=root_for(pid)
            assert root is not None
            root.get_attributes()  # Chromium's AtkGetAttributes detection path.
        target,count=None,0
        for _ in range(12):
            target,count=probe(pid)
            if target:break
            pump(.15)
        activated=False
        if target:
            for attempt in range(3):
                pump(1)
                try:
                    shell('Prepare','(s)',(window['title'],));pump(.3)
                    shortcut();overlay=wait_hints()
                    selected=next(h for h in overlay['hints'] if h['name']=='HAP Auto AX Target')
                    for letter in selected['label']:stroke(ord(letter.lower()))
                    for _ in range(20):
                        activated=any('HAP Auto AX Activated' in w['title'] for w in json.loads(shell('Windows')[0]))
                        if activated:break
                        pump(.1)
                    if activated:break
                except (RuntimeError,GLib.Error,AssertionError,StopIteration) as exc:
                    print('AUTO activation:',mode,attempt,type(exc).__name__,flush=True)
                if state().get('overlay'):stroke(0xff1b)
        result=dict(mode=mode,initial_target=bool(initial),initial_nodes_examined=initial_count,
                    target=bool(target),nodes_examined=count,activated=activated,events=events[0])
        results.append(result);print('AUTO AX:',json.dumps(result),flush=True)
    finally:
        proc.terminate();proc.wait(timeout=10);log.close()
        if listener:
            for event_type in events_to_watch:listener.deregister(event_type)
        pump(.1)
(folder/'auto-accessibility-results.json').write_text(json.dumps(results,indent=2))

if os.environ.get('HAP_TEST_OBSIDIAN'):
    exec(compile(Path('tests/auto_obsidian.py').read_text(),'tests/auto_obsidian.py','exec'))
