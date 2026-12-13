#!/usr/bin/python3
"""Read-only comparison of bulk and DFS scan; never activates a target."""
import argparse
import json
from pathlib import Path
import statistics
import sys
import threading
import time
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from hap.accessibility import Accessibility, Atspi
from hap.core import choose_window

parser=argparse.ArgumentParser(description=__doc__)
parser.add_argument('pid',type=int)
parser.add_argument('--title',default='')
parser.add_argument('--runs',type=int,default=3,choices=range(1,11))
args=parser.parse_args()
backend=Accessibility();desktop=Atspi.get_desktop(0)
app=next(desktop.get_child_at_index(i) for i in range(desktop.get_child_count())
         if desktop.get_child_at_index(i).get_process_id()==args.pid)
windows=[]
for i in range(app.get_child_count()):
    window=app.get_child_at_index(i);states=window.get_state_set()
    if states.contains(Atspi.StateType.SHOWING):
        windows.append((window,window.get_name(),states.contains(Atspi.StateType.ACTIVE)))
root=choose_window(windows,args.title)
bulk=backend._collection_nodes
samples={'dfs':[],'collection':[]};snapshots={}
for _ in range(args.runs):
    for mode in samples:
        backend._collection_nodes = (lambda root,check:None) if mode=='dfs' else bulk
        start=time.perf_counter()
        _,refs=backend.scan(args.pid,root.get_name(),threading.Event())
        samples[mode].append(round((time.perf_counter()-start)*1000,1))
        snapshots[mode]={(t.name,t.rect,t.pointer,round(t.coordinate_scale,6)) for t in refs.values()}
print(json.dumps(dict(milliseconds=samples,
    median_ms={mode:statistics.median(values) for mode,values in samples.items()},
    same_targets=snapshots['dfs']==snapshots['collection'],hints=len(refs)),indent=2))
