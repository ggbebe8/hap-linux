import unittest
from hap.core import Rect, scale_rect, web_coordinate_scale


class WebScaleTests(unittest.TestCase):
    def test_fractional_and_integer_scales_with_rounding(self):
        for factor in (1.25,1.5,5/3,2):
            with self.subTest(factor=factor):
                view=Rect(0,87,1000,600)
                doc=Rect(0,round(87*factor),round(1000*factor),round(600*factor))
                self.assertAlmostEqual(web_coordinate_scale(doc,view),factor,delta=.001)
                self.assertLess(abs(scale_rect(doc,factor).y-view.y),1)

    def test_native_units_and_nonmatching_viewports_are_not_scaled(self):
        view=Rect(0,87,1000,600)
        for doc in (view,Rect(0,87,800,480),Rect(0,145,1920,600),
                    Rect(100,145,2000,1200),Rect(0,0,0,0)):
            self.assertEqual(web_coordinate_scale(doc,view),1)
