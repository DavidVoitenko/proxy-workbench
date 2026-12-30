# SPDX-License-Identifier: GPL-3.0-only
"""What a person must not miss: the way back after the app was closed, and a picture that is not in the gallery."""
from pathlib import Path
import unittest

PHONE = Path(__file__).resolve().parents[2] / 'native/android-vpn'


def read(name):
    return (PHONE / 'src' / f'{name}.java').read_text(encoding='utf-8')


class Undo(unittest.TestCase):
    def test_every_page_goes_through_the_sealed_file(self):
        for page in ('FamilyScreen', 'KeysScreen', 'ReviewScreen', 'MovedScreen'):
            source = read('screens/keys/' + page)
            self.assertIn('Undo.', source, page)
            for call in ('LastChange.added(', 'LastChange.moved(', 'LastChange.forget(', 'LastChange.of('):
                self.assertNotIn(call, source, page)

    def test_the_file_is_sealed_and_goes_with_all_others(self):
        undo, store = read('servers/Undo'), read('servers/OpenStore')
        self.assertIn('OpenStore.secret(context, FILE, last.save(', undo)
        self.assertNotIn('getSharedPreferences', undo)      # it holds the address of a server
        clear = store[store.index('static void clear(Context context)'):]
        self.assertIn('Undo.FILE', clear)


class Picture(unittest.TestCase):
    def setUp(self):
        self.card = read('screens/CardScreen')

    def test_a_picture_that_was_not_saved_is_told(self):
        keep = self.card[self.card.index('private void keep('):self.card.index('private static byte[] packed(') if
                         self.card.index('private static byte[] packed(') > self.card.index('private void keep(') else None]
        self.assertIn('String word = "card_not_saved";', keep)
        self.assertLess(keep.index('work.run()'), keep.index('word = good;'))
        self.assertIn('finally', keep)
        # Both ways to save go through it, the gallery and a place that the person has chosen.
        self.assertEqual(self.card.count(' keep(() -> {'), 2)
        self.assertIn('if (gallery.update(place, row, null, null) != 1) throw new IOException();', self.card)

    def test_no_button_stays_silent_while_the_picture_is_drawn(self):
        self.assertIn('app.notice(t("card_wait"))', self.card)
        self.assertNotIn('if (now != null) app.place(', self.card)


if __name__ == '__main__':
    unittest.main()
