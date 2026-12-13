"""Flag-free probe of the installed Flatpak, with a disposable profile/vault."""
folder=Path(os.environ['HAP_TEST_DIR'])
vault=folder/'obsidian-auto-vault';vault.mkdir()
(vault/'.obsidian').mkdir()
(vault/'HAP Auto AX Note.md').write_text('# HAP Auto AX Marker\n\nDisposable accessibility test.\n')
(vault/'.obsidian/workspace.json').write_text(json.dumps({'main':{'id':'main','type':'split','children':[{'id':'leaf','type':'leaf','state':{'type':'markdown','state':{'file':'HAP Auto AX Note.md','mode':'preview'}}}]},'active':'leaf'}))
profile=folder/'obsidian-auto-profile';profile.mkdir()
(profile/'obsidian.json').write_text(json.dumps({'vaults':{}}))
# Portal services in this disposable D-Bus session need to resolve the real
# Flatpak instance metadata. Symlinks exist only in the disposable runtime.
for name in ('.flatpak','.flatpak-helper'):
    link=Path(os.environ['XDG_RUNTIME_DIR'])/name
    if not link.exists():link.symlink_to(Path(f'/run/user/{os.getuid()}')/name,target_is_directory=True)
log=(folder/'auto-obsidian.log').open('w')
config=folder/'obsidian-config';config.mkdir()
helper_log=(folder/'obsidian-flatpak-helper.log').open('w')
helper=portal=None
if os.environ.get('HAP_OBSIDIAN_HOST_ENGINE'):
    proc=subprocess.Popen(['/var/lib/flatpak/app/md.obsidian.Obsidian/current/active/files/obsidian',
        '--no-sandbox','--disable-gpu','--user-data-dir='+str(profile),'--ozone-platform=wayland'],
        stdout=log,stderr=log,env=dict(os.environ,XDG_CONFIG_HOME=str(config)))
else:
    helper=subprocess.Popen(['/usr/libexec/flatpak-session-helper'],env=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}'),stdout=helper_log,stderr=helper_log)
    portal=subprocess.Popen(['/usr/libexec/flatpak-portal'],env=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}'),stdout=helper_log,stderr=helper_log)
    pump(.4)
    proc=subprocess.Popen(['flatpak','run','--no-documents-portal','--socket=wayland',
        '--env=XDG_CONFIG_HOME='+str(config),'--env=XDG_CACHE_HOME='+str(folder/'obsidian-cache'),
        '--command=/app/obsidian','md.obsidian.Obsidian','--no-sandbox',
        '--user-data-dir='+str(profile),'--disable-gpu','--ozone-platform=wayland'],stdout=log,stderr=log,
        env=dict(os.environ,XDG_RUNTIME_DIR=f'/run/user/{os.getuid()}',WAYLAND_DISPLAY=os.path.join(os.environ['XDG_RUNTIME_DIR'],os.environ['WAYLAND_DISPLAY'])))

try:
    window=None
    for _ in range(80):
        windows=json.loads(shell('Windows')[0])
        window=next((w for w in windows if 'Obsidian' in w['title'] or 'HAP Auto AX Note' in w['title']),None)
        if window:break
        if proc.poll() is not None:break
        pump(.2)
    assert window,('Obsidian did not open; inspect '+str(log.name),windows)
    shell('Prepare','(s)',(window['title'],));pump(2)
    desktop=Atspi.get_desktop(0)
    apps=[desktop.get_child_at_index(i) for i in range(desktop.get_child_count())]
    apps=[app for app in apps if 'obsidian' in app.get_name().lower()]
    print('OBSIDIAN apps:',len(apps),'host PID:',window['pid'],flush=True)
    assert apps,'No Obsidian on this AT-SPI bus'
    app=apps[0]
    def root():
        app.clear_cache()
        return next((app.get_child_at_index(i) for i in range(app.get_child_count())
                     if app.get_child_at_index(i).get_state_set().contains(Atspi.StateType.SHOWING)),None)
    def inspect():
        r=root();stack=[r];seen=0;marker=False
        while stack and seen<4000:
            n=stack.pop()
            if n is None:continue
            seen+=1
            try:
                marker=marker or 'HAP Auto AX Marker' in n.get_name()
                stack.extend(n.get_child_at_index(i) for i in range(min(n.get_child_count(),200)))
            except GLib.Error:continue
        return dict(nodes=seen,marker=marker)
    before=inspect()
    root().get_attributes()
    after=before
    for _ in range(15):
        pump(.2);after=inspect()
        if after['nodes']>before['nodes']+10:break
    print('OBSIDIAN AUTO AX:',json.dumps(dict(before=before,after=after,atspi_pid=app.get_process_id(),host_pid=window['pid'])),flush=True)
finally:
    proc.terminate()
    try:proc.wait(timeout=8)
    except subprocess.TimeoutExpired:proc.kill();proc.wait()
    log.close()
    if helper and helper.poll() is None:helper.terminate();helper.wait(timeout=5)
    if portal and portal.poll() is None:portal.terminate();portal.wait(timeout=5)
    helper_log.close()
