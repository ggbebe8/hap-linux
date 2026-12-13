import {Gestures} from '../extension/gestures.js';
let actions = [];
const g = new Gestures((...args) => actions.push(args));
function assert(ok, name) { if (!ok) throw new Error(name + ': ' + JSON.stringify(actions)); }
function start() { g.reset(); actions = []; }
start();
g.feed('begin', 1, 100, 100, 0); g.feed('update', 1, 120, 110, 50); g.feed('end', 1, 120, 110, 100);
assert(actions.length === 1 && actions[0][0] === 'motion', 'relative move without click');
start();
g.feed('begin', 1, 100, 100, 0); g.feed('end', 1, 100, 100, 50);
g.feed('begin', 2, 100, 100, 150); g.feed('update', 2, 130, 100, 200); g.feed('end', 2, 130, 100, 250);
assert(JSON.stringify(actions) === JSON.stringify([['click', 1], ['button', 1, true], ['motion', 39, 0], ['button', 1, false]]), 'double tap drag');
start();
g.feed('begin', 1, 100, 100, 0); g.feed('begin', 2, 200, 100, 500); g.feed('end', 2, 200, 100, 550); g.feed('end', 1, 100, 100, 600);
assert(JSON.stringify(actions) === '[["click",3]]', 'hold and second tap right click');
start();
g.feed('begin', 1, 100, 100, 0); g.feed('begin', 2, 200, 100, 50);
g.feed('update', 1, 100, 130, 100); g.feed('update', 2, 200, 130, 100);
g.feed('end', 1, 100, 130, 150); g.feed('update', 2, 210, 150, 180); g.feed('end', 2, 210, 150, 200);
assert(JSON.stringify(actions) === '[["scroll",-15],["scroll",-15]]', 'scroll without click or cursor jump after lift');
start();
g.feed('begin', 1, 0, 0, 0); g.feed('end', 1, 0, 0, 50); g.feed('begin', 2, 0, 0, 100);
g.feed('cancel', 2, 0, 0, 150);
assert(actions.at(-1)[0] === 'button' && actions.at(-1)[2] === false, 'cancel releases drag');
print('PASS: movement, tap-drag, right click, two-finger scroll, cancellation');

start(); g.pointerSensitivity = 2.5; g.scrollSensitivity = 2;
g.feed('begin', 1, 100, 100, 0); g.feed('update', 1, 120, 110, 50);
assert(JSON.stringify(actions) === '[["motion",50,25]]', 'configured pointer sensitivity');
g.reset(); actions = [];
g.feed('begin', 1, 100, 100, 0); g.feed('begin', 2, 200, 100, 50);
g.feed('update', 1, 100, 130, 100); g.feed('update', 2, 200, 130, 100);
assert(JSON.stringify(actions) === '[["scroll",-30],["scroll",-30]]', 'configured scroll sensitivity');
print('PASS: pointer and scroll multipliers apply independently');

start(); g.scrollSensitivity = 1;
g.feed('begin', 1, 100, 100, 0); g.feed('begin', 2, 200, 100, 50);
g.feed('update', 1, 100, 70, 100); g.feed('update', 2, 200, 70, 100);
assert(JSON.stringify(actions) === '[["scroll",15],["scroll",15]]', 'upward swipe scrolls in the reversed direction');
print('PASS: both vertical scroll directions reversed');
