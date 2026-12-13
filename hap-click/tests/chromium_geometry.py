# Runs with the isolated session helpers from integration.py.
from PIL import Image

binary = os.environ.get('HAP_CHROMIUM_BINARY', '/snap/chromium/current/usr/lib/chromium-browser/chrome')
folder = Path(os.environ['HAP_TEST_DIR'])
page = folder / 'geometry.html'
page.write_text('''<!doctype html><title>HAP Chromium Geometry</title>
<style>body {margin:0;background:#182533} button {position:fixed;left:62%;top:53%;
width:150px;height:70px;border:0;border-radius:0;background:rgb(255,0,173);color:black}</style>
<button onclick="document.title='HAP Chromium Activated'">HAP Geometry Target</button>''')
for scale in ('1', '1.6666666667'):
    log = (folder / f'chromium-{scale}.log').open('w')
    browser = subprocess.Popen([binary, '--no-sandbox', '--disable-gpu', '--no-first-run',
        '--no-default-browser-check', '--disable-extensions', '--disable-background-networking',
        '--password-store=basic', '--ozone-platform=wayland', '--force-renderer-accessibility',
        '--force-device-scale-factor='+scale, '--user-data-dir='+str(folder/f'chromium-profile-{scale}'),
        '--app='+page.as_uri()], stdout=log, stderr=log)
    try:
        window = None
        for _ in range(80):
            windows = json.loads(shell('Windows')[0])
            window = next((w for w in windows if w['title'] == 'HAP Chromium Geometry'),None)
            if window: break
            time.sleep(.2)
        assert window, 'Chromium test window did not open; inspect '+str(log.name)
        shell('Prepare','(s)',(window['title'],));time.sleep(1)
        shell('Resize');time.sleep(2)
        shortcut();result=wait_hints()
        selected=next(h for h in result['hints'] if h['name']=='HAP Geometry Target')
        image_path=folder/f'chromium-hints-{scale}.png'
        shell('Capture','(s)',(str(image_path),))
        image=Image.open(image_path).convert('RGB')
        pixels=image.load()
        points=[(x,y) for y in range(image.height) for x in range(image.width)
                if pixels[x,y]==(255,0,173)]
        assert points, 'Test button not visible in screenshot'
        center=((min(x for x,y in points)+max(x for x,y in points)+1)/2,
                (min(y for x,y in points)+max(y for x,y in points)+1)/2)
        hint=(selected['x']+12,selected['y']+10)
        print('Chromium geometry:',scale,{key:result.get(key) for key in ('bounds','frame','buffer')}, 'hint',hint,'image center',center,flush=True)
        assert max(abs(hint[i]-center[i]) for i in (0,1)) <= 3, (scale,hint,center,selected)
        for attempt in range(2):
            for letter in selected['label']: stroke(ord(letter.lower()))
            for _ in range(20):
                if state()['focus']=='HAP Chromium Activated':break
                time.sleep(.1)
            if state()['focus']=='HAP Chromium Activated': break
            assert attempt == 0, state()
            # Chromium can replace the initial AX tree after first paint.
            # A stale target must be rejected; retry with a fresh scan.
            shortcut();result=wait_hints()
            selected=next(h for h in result['hints'] if h['name']=='HAP Geometry Target')
        assert state()['focus']=='HAP Chromium Activated', state()
        print(f'PASS: actual Chromium at device scale {scale}: hint matches rendered button {center}, selection activates target',flush=True)
    finally:
        browser.terminate();browser.wait(timeout=10);log.close()
