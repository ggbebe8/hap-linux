import threading
import unittest
from unittest.mock import Mock, patch
from hap.accessibility import Accessibility, Atspi, GLib, role_name
from hap.core import Rect


def node(name, role, rect, children=()):
    n = Mock()
    n.get_name.return_value = name
    n.get_role_name.return_value = role
    n.get_interfaces.return_value = []
    n.get_state_set.return_value.contains.side_effect = lambda s: s != Atspi.StateType.DEFUNCT
    n.get_action_iface.return_value = None
    n.get_component_iface.return_value.get_extents.return_value = rect
    n.get_child_count.return_value = len(children)
    n.get_child_at_index.side_effect = lambda i: children[i]
    for child in children: child.get_parent.return_value = n
    return n


class FastScanTests(unittest.TestCase):
    def setUp(self):
        self.button = node('Target','push button',Rect(10,20,30,40))
        self.link = node('Link','link',Rect(70,70,20,20))
        self.panel = node('Panel','panel',Rect(0,0,100,100),[self.button,self.link])
        self.window = node('Window','frame',Rect(0,0,100,100),[self.panel])
        self.app = node('App','application',Rect(0,0,100,100),[self.window])
        self.app.get_process_id.return_value = 123
        self.desktop = node('Desktop','desktop',Rect(0,0,100,100),[self.app])
        self.window.get_interfaces.return_value = ['Collection']
        self.collection = self.window.get_collection_iface.return_value
        self.collection.get_matches.return_value = [self.link,self.button]
        self.backend = Accessibility.__new__(Accessibility)

    def scan(self):
        with patch.object(Atspi,'get_desktop',return_value=self.desktop):
            return self.backend.scan(123,'Window',threading.Event())

    def test_bulk_matches_equal_fallback_without_enumerating_all_children(self):
        bulk, refs = self.scan()
        self.window.get_child_count.assert_not_called()
        self.panel.get_child_count.assert_not_called()
        self.assertEqual(len(refs),2)
        self.window.get_interfaces.return_value = []
        fallback, _ = self.scan()
        self.assertEqual(bulk,fallback)

    def test_provider_failure_and_empty_result_fall_back(self):
        for response in ('error','empty'):
            with self.subTest(response=response):
                self.collection.get_matches.side_effect = GLib.Error('unsupported') if response=='error' else None
                self.collection.get_matches.return_value = []
                self.assertEqual(len(self.scan()[1]),2)

    def test_fresh_query_reflects_replaced_elements(self):
        _, first = self.scan()
        replacement = node('New target','push button',Rect(40,40,20,20))
        replacement.get_parent.return_value = self.panel
        self.collection.get_matches.return_value = [replacement]
        _, second = self.scan()
        self.assertEqual([t.name for t in first.values()],['Target','Link'])
        self.assertEqual([t.name for t in second.values()],['New target'])
        self.assertEqual(self.collection.get_matches.call_count,2)

    def test_broken_or_foreign_parent_chain_falls_back(self):
        self.button.get_parent.return_value = self.button
        self.assertEqual(len(self.scan()[1]),2)

    def test_offscreen_nodes_skip_action_and_name_rpcs(self):
        self.button.get_component_iface.return_value.get_extents.return_value = Rect(200,200,20,20)
        _, refs = self.scan()
        self.assertEqual([t.name for t in refs.values()],['Link'])
        self.button.get_action_iface.assert_not_called()
        self.button.get_name.assert_not_called()

    def test_cancellation_interrupts_parent_resolution(self):
        cancel = threading.Event()
        self.collection.get_matches.side_effect = lambda *args: cancel.set() or [self.button]
        with patch.object(Atspi,'get_desktop',return_value=self.desktop):
            with self.assertRaisesRegex(RuntimeError,'취소'):
                self.backend.scan(123,'Window',cancel)

    def test_collection_preserves_mixed_web_units_via_ancestors(self):
        # Parents need not be in the returned match list to supply the native viewport.
        self.panel.get_component_iface.return_value.get_extents.return_value=Rect(0,20,100,80)
        document=node('Page','document web',Rect(0,40,200,160),[self.button])
        document.get_parent.return_value=self.panel
        self.button.get_component_iface.return_value.get_extents.return_value=Rect(100,80,40,40)
        self.collection.get_matches.return_value=[self.button]
        payload,refs=self.scan()
        self.assertEqual(len(refs),1)
        hint=payload['hints'][0]
        self.assertEqual((hint['x'],hint['y']),(.6,.5))
        self.assertEqual(refs[hint['label']].coordinate_scale,2)

    def test_defunct_or_unreadable_ancestors_do_not_expose_descendants(self):
        for failure in ('defunct','error'):
            with self.subTest(failure=failure):
                self.panel.get_state_set.return_value.contains.side_effect = (
                    (lambda s: True) if failure=='defunct' else (lambda s: s!=Atspi.StateType.DEFUNCT))
                self.panel.get_component_iface.side_effect = GLib.Error('gone') if failure=='error' else None
                self.assertEqual(len(self.scan()[1]),0)

    def test_role_enum_avoids_role_name_rpc_and_extended_roles_keep_name(self):
        self.button.get_role.return_value=Atspi.Role.PUSH_BUTTON
        self.assertEqual(role_name(self.button),'button')
        self.button.get_role_name.assert_not_called()
        self.button.get_role.return_value=Atspi.Role.EXTENDED
        self.assertEqual(role_name(self.button),'push button')

    def test_replaced_collection_tree_restarts_with_fresh_dfs(self):
        calls = 0
        def states():
            nonlocal calls
            calls += 1
            result=Mock()
            # The first bulk snapshot observes a defunct parent; the new tree
            # is healthy when read again through the root's children.
            result.contains.side_effect = (lambda s: True) if calls==1 else (lambda s:s!=Atspi.StateType.DEFUNCT)
            return result
        self.panel.get_state_set.side_effect=states
        payload,refs=self.scan()
        self.assertEqual(len(payload['hints']),2)
        self.assertEqual(len(refs),2)
        self.window.clear_cache.assert_called_once()
        self.collection.get_matches.assert_called_once()

    def test_role_name_falls_back_when_role_enum_is_not_implemented(self):
        self.button.get_role.side_effect=GLib.Error('unsupported')
        self.assertEqual(role_name(self.button),'push button')
