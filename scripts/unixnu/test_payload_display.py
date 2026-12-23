"""ui-points: the screen's pitch and corner radius follow the picture's size."""
import struct
import unittest

from unixnu.payload import scaled_display
from unixnu.util import Error


def board(**display):
    return {'payload': {'display': display}, 'adt': {'chosen': {'u32': {'display-dot-pitch': 387}},
            'product': {'bytes': {'display-corner-radius': struct.pack('<II', 100, 3).hex()}}}}


class ScaledDisplay(unittest.TestCase):
    def values(self, *arguments, **display):
        source = board(**(display or {'panel_width': 1080}))
        result = scaled_display(source, list(arguments))
        self.assertEqual(source, board(**(display or {'panel_width': 1080})))   # the caller's board stays as it is
        return (result['adt']['chosen']['u32']['display-dot-pitch'],
                struct.unpack('<II', bytes.fromhex(result['adt']['product']['bytes']['display-corner-radius'])))

    def test_no_argument_changes_nothing(self):
        for arguments in ((), ('offline-legacy-unit-scale=3', '-v'), ('ui-points=0', 'offline-legacy-unit-scale=3')):
            self.assertEqual(self.values(*arguments), (387, (100, 3)))

    def test_390_and_428_points(self):
        pitch, radius = self.values('ui-points=390', 'offline-legacy-unit-scale=3')
        self.assertEqual((pitch, radius), (419, (325, 9)))
        self.assertAlmostEqual(radius[0] / radius[1], 100 * 390 / 1080)
        self.assertEqual(self.values('offline-legacy-unit-scale=3', 'ui-points=428'), (460, (1070, 27)))

    def test_the_panels_own_size(self):
        self.assertEqual(self.values('ui-points=360', 'offline-legacy-unit-scale=3'), (387, (100, 3)))

    def test_two_pixels_per_point_without_the_scale_argument(self):
        self.assertEqual(self.values('ui-points=430')[0], round(387 * 860 / 1080))

    def test_board_without_the_width_is_refused(self):
        with self.assertRaises(Error):
            self.values('ui-points=390', other=1)


if __name__ == '__main__':
    unittest.main()
