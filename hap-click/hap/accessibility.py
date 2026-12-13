"""AT-SPI calls run on the controller's single worker thread."""
import time
import logging
from dataclasses import dataclass

import gi
gi.require_version('Atspi', '2.0')
from gi.repository import Atspi, GLib

from .core import Rect, choose_window, labels, preferred_action, scale_rect, web_coordinate_scale

log = logging.getLogger(__name__)

POINTER_ROLES = {
    'button', 'push button', 'toggle button', 'link', 'menu item',
    'check box', 'radio button', 'tab', 'tree item', 'list item',
    'list box', 'combo box', 'spin button', 'entry', 'text', 'page tab',
}


@dataclass
class Target:
    accessible: object
    action_index: int
    action_name: str
    name: str
    rect: Rect
    window_rect: Rect | None = None
    pointer: bool = False
    coordinate_scale: float = 1.0


def role_name(node):
    # GetRoleName is a remote call even when AT-SPI already cached the role enum.
    # Preserve provider-defined extended role names and legacy providers.
    try:
        role = node.get_role()
        if role != Atspi.Role.EXTENDED:
            return (Atspi.role_get_name(role) or '').strip().lower()
    except (TypeError, ValueError, GLib.Error):
        pass
    return (node.get_role_name() or '').strip().lower()


class Accessibility:
    def __init__(self):
        Atspi.init()
        Atspi.set_timeout(150, 500)

    def _collection_nodes(self, root, check):
        """Ask the app to filter locally; retain ancestors for coordinate units.

        No cross-scan snapshot cache: scrolling, navigation and replaced AX nodes
        must be reflected on every invocation. Unsupported providers use DFS.
        """
        try:
            if 'Collection' not in root.get_interfaces():
                return None
            collection = root.get_collection_iface()
            if collection is None:
                return None
            all_ = Atspi.CollectionMatchType.ALL
            states = Atspi.StateSet.new([Atspi.StateType.SHOWING,
                                        Atspi.StateType.VISIBLE, Atspi.StateType.SENSITIVE])
            # Some Electron providers under-report interfaces in Collection.
            # Filter only states remotely; inspect Component locally as in DFS.
            rule = Atspi.MatchRule.new(states, all_, {}, all_, [], all_, [], all_, False)
            check()
            start = time.monotonic()
            matches = collection.get_matches(rule, Atspi.CollectionSortOrder.CANONICAL, 4001, True)
            log.debug('Collection query: %.1f ms, %d matches', (time.monotonic()-start)*1000, len(matches))
            check()
            if not matches:
                return None
            ordered, seen = [(root, None)], {root}
            for match in matches:
                check()
                chain, node = [], match
                chain_seen = set()
                while node not in seen:
                    check()
                    if node is None or node in chain_seen or len(chain) >= 64:
                        return None  # Broken ancestry: do not guess a coordinate space.
                    chain_seen.add(node)
                    parent = node.get_parent()
                    chain.append((node, parent))
                    node = parent
                for node, parent in reversed(chain):
                    ordered.append((node, parent))
                    seen.add(node)
                    if len(ordered) >= 4000:
                        return ordered, True
            log.debug('Collection with ancestry: %.1f ms, %d nodes', (time.monotonic()-start)*1000,len(ordered))
            return ordered, len(matches) >= 4001
        except (GLib.Error, AttributeError, TypeError):
            return None

    def scan(self, pid, title, cancelled):
        start = time.monotonic()
        deadline = start + 4
        visited = 0
        phase = 'window lookup'
        def check():
            if cancelled.is_set():
                raise RuntimeError('탐색이 취소되었습니다.')
            if time.monotonic() > deadline:
                log.debug('Scan timeout: %s, %d nodes',phase,visited)
                raise TimeoutError('AT-SPI 탐색 시간이 초과되었습니다. 앱 응답을 확인하세요.')

        desktop = Atspi.get_desktop(0)
        windows = []
        for i in range(desktop.get_child_count()):
            check()
            try:
                app = desktop.get_child_at_index(i)
                if app.get_process_id() != pid:
                    continue
                # This is a new snapshot. Chromium can otherwise retain stale
                # children/states after layout changes in the AT-SPI cache.
                app.clear_cache()
                for j in range(min(app.get_child_count(), 256)):
                    check()
                    win = app.get_child_at_index(j)
                    states = win.get_state_set()
                    if states.contains(Atspi.StateType.SHOWING):
                        windows.append((win, win.get_name(), states.contains(Atspi.StateType.ACTIVE)))
            except GLib.Error:
                continue
        root = choose_window(windows, title)
        component = root.get_component_iface()
        if component is None:
            raise RuntimeError('이 창은 AT-SPI Component를 제공하지 않습니다.')
        window_rect = Rect.from_atspi(component.get_extents(Atspi.CoordType.WINDOW))
        if min(window_rect.width, window_rect.height) <= 0:
            raise RuntimeError('이 앱이 유효한 창 좌표를 제공하지 않습니다.')
        phase = 'collection and ancestors'
        bulk = self._collection_nodes(root, check)
        phase = 'target metadata (collection)' if bulk is not None else 'target metadata (DFS)'
        stack = list(reversed(bulk[0])) if bulk is not None else [(root, None)]
        contexts = {None: (window_rect, 1.0, False)}
        targets, visited, truncated = [], 0, bulk[1] if bulk is not None else False
        while stack:
            check()
            node, parent = stack.pop()
            parent_context = contexts[parent]
            if parent_context is None:
                contexts[node] = None
                continue
            viewport, coordinate_scale, in_web = parent_context
            child_viewport = viewport
            visited += 1
            if visited > 4000 or len(targets) >= 500:
                truncated = True
                break
            try:
                states = node.get_state_set()
                if states.contains(Atspi.StateType.DEFUNCT):
                    if bulk is not None:
                        # Electron may replace its AX tree while opening the
                        # overlay. Do not return a silently incomplete snapshot.
                        log.debug('Collection snapshot changed; restarting DFS')
                        root.clear_cache()
                        bulk, targets, stack = None, [], [(root, None)]
                        contexts = {None: (window_rect, 1.0, False)}
                        phase = 'target metadata (DFS after stale collection)'
                        continue
                    contexts[node] = None
                    continue
                # Do not prune invisible containers: some toolkits omit their state.
                if all(states.contains(s) for s in (Atspi.StateType.SHOWING, Atspi.StateType.VISIBLE, Atspi.StateType.SENSITIVE)):
                    component = node.get_component_iface()
                    if component is not None:
                        role = role_name(node)
                        raw_rect = Rect.from_atspi(component.get_extents(Atspi.CoordType.WINDOW))
                        if not in_web and role in ('document web', 'document frame'):
                            coordinate_scale = web_coordinate_scale(raw_rect, viewport)
                            in_web = True
                        rect = scale_rect(raw_rect, coordinate_scale)
                        if min(rect.width, rect.height) > 0:
                            child_viewport = rect
                        # Expensive action/name RPCs are useful only for targets
                        # actually inside the active window.
                        if rect.normalized(window_rect) is not None:
                            action = node.get_action_iface()
                            names = ([action.get_action_name(i) for i in range(min(action.get_n_actions(), 32))]
                                     if action is not None else [])
                            index = preferred_action(names)
                            pointer = index is None and ('listitem.scroll-to' in names or role in POINTER_ROLES)
                            if pointer and 'listitem.scroll-to' in names:
                                index = names.index('listitem.scroll-to')
                            if index is not None or pointer:
                                targets.append(Target(node, index if index is not None else -1,
                                                      names[index] if index is not None else '',
                                                      node.get_name(), rect, window_rect, pointer, coordinate_scale))
                contexts[node] = (child_viewport, coordinate_scale, in_web)
                if bulk is not None:
                    continue
                count = node.get_child_count()
                if count > 4000:
                    truncated = True
                for i in reversed(range(min(count, 4000))):
                    check()
                    child = node.get_child_at_index(i)
                    if child is not None:
                        stack.append((child, node))
            except GLib.Error:
                if bulk is not None:
                    log.debug('Collection object unavailable; restarting DFS')
                    root.clear_cache()
                    bulk, targets, stack = None, [], [(root, None)]
                    contexts = {None: (window_rect, 1.0, False)}
                    phase = 'target metadata (DFS after stale collection)'
                    continue
                contexts[node] = None
                continue
        log.debug('Scan: %.1f ms, %d visited, %d targets, %s',(time.monotonic()-start)*1000, visited,len(targets),phase)
        targets.sort(key=lambda target: (target.rect.y, target.rect.x))
        hints, refs = [], {}
        for label, target in zip(labels(len(targets)), targets):
            x, y = target.rect.normalized(window_rect)
            hint = dict(label=label, name=target.name[:160], x=x, y=y, pointer=target.pointer)
            hints.append(hint)
            refs[label] = target
        return dict(hints=hints, truncated=truncated,
                    bounds=dict(width=window_rect.width, height=window_rect.height)), refs

    def validate(self, target, cancelled):
        if cancelled.is_set():
            raise RuntimeError('취소된 선택입니다.')
        node = target.accessible
        node.clear_cache()
        states = node.get_state_set()
        if states.contains(Atspi.StateType.DEFUNCT) or not all(states.contains(s) for s in (Atspi.StateType.SHOWING, Atspi.StateType.SENSITIVE)):
            log.debug('Validation rejected: defunct=%s showing=%s sensitive=%s',states.contains(Atspi.StateType.DEFUNCT),states.contains(Atspi.StateType.SHOWING),states.contains(Atspi.StateType.SENSITIVE))
            raise RuntimeError('선택한 요소가 사라졌거나 비활성화되었습니다.')
        rect = scale_rect(Rect.from_atspi(node.get_component_iface().get_extents(Atspi.CoordType.WINDOW)),
                          target.coordinate_scale)
        action = node.get_action_iface()
        if rect != target.rect or node.get_name() != target.name:
            raise RuntimeError('UI가 변경되었습니다. 단축키로 다시 탐색하세요.')
        if not target.pointer and (action is None or action.get_action_name(target.action_index) != target.action_name):
            raise RuntimeError('UI가 변경되었습니다. 단축키로 다시 탐색하세요.')
        return action

    def prepare_click(self, target, cancelled):
        action = self.validate(target, cancelled)
        if not target.pointer:
            raise RuntimeError('마우스 보완 처리가 허용되지 않는 요소입니다.')
        names = ([action.get_action_name(i) for i in range(min(action.get_n_actions(), 32))]
                 if action is not None else [])
        if preferred_action(names) is not None or cancelled.is_set():
            raise RuntimeError('UI가 변경되었습니다. 단축키로 다시 탐색하세요.')
        return target.rect.normalized(target.window_rect)

    def activate(self, target, cancelled):
        action = self.validate(target, cancelled)
        if target.pointer:
            raise RuntimeError('이 요소는 클릭 보완 처리가 필요합니다.')
        if cancelled.is_set() or not action.do_action(target.action_index):
            raise RuntimeError('앱이 AT-SPI Action 실행을 거부했습니다.')
        return True
