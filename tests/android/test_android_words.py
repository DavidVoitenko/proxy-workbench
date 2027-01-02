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

    def test_an_expired_undo_file_is_deleted_when_checked(self):
        undo = read('servers/Undo')
        last = undo[undo.index('public static LastChange last('):undo.index('public static void added(')]
        self.assertIn('forget(context);', last)
        keep = undo[undo.index('private static void keep('):undo.index('public static LastChange last(')]
        self.assertIn('if (kept) forget(context);', keep)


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
        save = self.card[self.card.index('private void save()'):self.card.index('@Override public void picked(')]
        self.assertLess(save.index('if (gallery.update(place, row, null, null) != 1) throw new IOException();'),
                        save.index('gallery.delete(place, null, null);'))

    def test_no_button_stays_silent_while_the_picture_is_drawn(self):
        self.assertIn('app.notice(t("card_wait"))', self.card)
        self.assertNotIn('if (now != null) app.place(', self.card)


class HomeNetwork(unittest.TestCase):
    def test_every_page_that_talks_to_the_same_wifi_says_when_android_17_closes_it(self):
        helper = read('screens/HomeNetwork')
        # On Android 17 the permission of this app stays "granted" after the person has taken it away, and the operation behind it is ignored.
        closed = helper[helper.index('static boolean closed('):helper.index('static void warn(')]
        self.assertLess(closed.index('SDK_INT < SINCE'), closed.index('checkSelfPermission(PERMISSION)'))
        self.assertIn('unsafeCheckOpNoThrow(operation', closed)
        self.assertIn('AppOpsManager.MODE_IGNORED', closed)
        for page in ('keys/GiveScreen', 'keys/TypeScreen', 'keys/FamilyScreen', 'MoveScreen', 'ShareVpnScreen', 'SignInScreen'):
            self.assertIn('HomeNetwork.warn(p);', read('screens/' + page), page)
        # Whoever opens a page of its own for a neighbour has to be among them.
        for path in (PHONE / 'src/screens').rglob('*.java'):
            source = path.read_text(encoding='utf-8')
            if 'new LocalPage(' in source:
                self.assertIn('HomeNetwork.warn(p);', source, path.name)

    def test_the_warning_refreshes_when_returning_from_android_settings(self):
        helper = read('screens/HomeNetwork')
        self.assertIn('public static boolean resumed(Screen ', helper)
        self.assertIn('screen.redraw();', helper)
        for page in ('keys/GiveScreen', 'keys/TypeScreen', 'keys/FamilyScreen', 'MoveScreen', 'ShareVpnScreen', 'SignInScreen'):
            source = read('screens/' + page)
            self.assertIn('HomeNetwork.resumed(this)', source, page)
        signin = read('screens/SignInScreen')
        resumed = signin[signin.index('public void resumed()'):]
        self.assertIn('web.loadUrl(CHECK)', resumed)

    def test_the_permission_is_not_asked_for_before_the_app_aims_at_android_17(self):
        """Google: "For these lower target SDKs, do not add ACCESS_LOCAL_NETWORK to your manifest or request it at runtime"."""
        manifest = (PHONE / 'AndroidManifest.xml').read_text(encoding='utf-8')
        self.assertIn('android:targetSdkVersion="35"', manifest)
        self.assertNotIn('ACCESS_LOCAL_NETWORK', manifest)


if __name__ == '__main__':
    unittest.main()
