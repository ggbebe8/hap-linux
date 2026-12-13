import threading
import unittest
from unittest.mock import Mock, patch

from hap.accessibility import Accessibility, Atspi
from hap.core import Rect


class ScanCoordinatesTests(unittest.TestCase):
    def test_hint_and_pointer_reply_share_the_same_coordinate_space(self):
        def accessible(name, bounds, role, children=()):
            node = Mock()
            node.get_name.return_value = name
            node.get_role_name.return_value = role
            node.get_state_set.return_value.contains.side_effect = lambda s: s != Atspi.StateType.DEFUNCT
            node.get_action_iface.return_value = None
            node.get_component_iface.return_value.get_extents.side_effect = (
                lambda coord: bounds if coord == Atspi.CoordType.WINDOW else Rect(0, 0, bounds.width, bounds.height))
            node.get_child_count.return_value = len(children)
            node.get_child_at_index.side_effect = lambda i: children[i]
            return node

        button = accessible('Target', Rect(10, 20, 30, 40), 'push button')
        window = accessible('Test Window', Rect(0, 0, 100, 100), 'frame', [button])
        app = accessible('Test App', Rect(0, 0, 100, 100), 'application', [window])
        app.get_process_id.return_value = 123
        desktop = accessible('Desktop', Rect(0, 0, 100, 100), 'desktop', [app])
        backend = Accessibility.__new__(Accessibility)
        cancelled = threading.Event()
        with patch.object(Atspi, 'get_desktop', return_value=desktop):
            payload, refs = backend.scan(123, 'Test Window', cancelled)
        self.assertEqual(len(payload['hints']), 1)
        hint = payload['hints'][0]
        self.assertEqual((hint['x'], hint['y']), (.25, .4))
        self.assertEqual(backend.prepare_click(refs[hint['label']], cancelled), (hint['x'], hint['y']))
        self.assertEqual(payload['bounds'], dict(width=100, height=100))
        app.clear_cache.assert_called_once()

    def test_chromium_native_and_renderer_coordinates_use_different_units(self):
        def node(name, rect, role, children=()):
            n = Mock()
            n.get_name.return_value = name
            n.get_role_name.return_value = role
            n.get_state_set.return_value.contains.side_effect = lambda s: s != Atspi.StateType.DEFUNCT
            n.get_action_iface.return_value = None
            n.get_component_iface.return_value.get_extents.return_value = rect
            n.get_child_count.return_value = len(children)
            n.get_child_at_index.side_effect = lambda i: children[i]
            return n
        # Real Surface observation: native window 1152x736, renderer 1920px wide.
        link = node('Web link', Rect(1500, 500, 100, 50), 'link')
        iframe_link = node('Iframe link', Rect(150, 600, 100, 50), 'link')
        iframe = node('Iframe', Rect(100, 550, 800, 300), 'document web', [iframe_link])
        document = node('Page', Rect(0,145,1920,1082), 'document web', [link,iframe])
        viewport = node('Viewport',Rect(0,87,1152,649),'panel',[document])
        address = node('Address',Rect(158,51,775,24),'entry')
        window = node('Browser',Rect(0,0,1152,736),'frame',[address,viewport])
        app = node('Chromium',Rect(0,0,1152,736),'application',[window]);app.get_process_id.return_value=123
        desktop = node('Desktop',Rect(0,0,1152,736),'desktop',[app])
        backend = Accessibility.__new__(Accessibility); cancelled=threading.Event()
        with patch.object(Atspi,'get_desktop',return_value=desktop):
            payload, refs = backend.scan(123,'Browser',cancelled)
        hints = {h['name']:h for h in payload['hints']}
        self.assertEqual(len(hints),3)
        for name, expected in [('Web link',(930/1152,315/736)),
                               ('Iframe link',(120/1152,375/736)),
                               ('Address',(545.5/1152,63/736))]:
            hint=hints[name]
            self.assertAlmostEqual(hint['x'],expected[0]);self.assertAlmostEqual(hint['y'],expected[1])
            self.assertEqual(backend.prepare_click(refs[hint['label']],cancelled),(hint['x'],hint['y']))
        self.assertEqual(refs[hints['Address']['label']].coordinate_scale,1)
        self.assertAlmostEqual(refs[hints['Web link']['label']].coordinate_scale,5/3)
        # Validation compares in the same units and still rejects moved targets.
        link.get_component_iface.return_value.get_extents.return_value=Rect(1500,520,100,50)
        with self.assertRaises(RuntimeError): backend.prepare_click(refs[hints['Web link']['label']],cancelled)
