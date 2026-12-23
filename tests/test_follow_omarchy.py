"""The Omarchy row on Omarchy 4.6+: python3 -B -m unittest discover -s tests

Omarchy 4.6 no longer installs Yaru. It draws its own icon set into ~/.local/state/omarchy/current/icons
and links each icon into ~/.local/share/icons/hicolor, while its themes still name a Yaru theme in
icons.theme. Runs the engine in-process with HOME set to a throwaway folder and gsettings stubbed out."""
import io, json, os, shutil, sys, tempfile, unittest
from contextlib import redirect_stdout

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if 'omaicon' not in sys.modules:
    os.environ['HOME'] = tempfile.mkdtemp(prefix='omaicon-test-')
sys.path.insert(0, os.path.join(REPO, 'engine'))
import omaicon  # noqa: E402

SVG = '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"/>'


class FollowOmarchyIconSet(unittest.TestCase):
    def setUp(self):
        # Another test module may have imported the engine first, so build on its HOME.
        self.home = omaicon.HOME
        self.assertTrue(self.home.startswith(tempfile.gettempdir()), self.home)
        for path in (omaicon.OMARCHY_THEME, omaicon.OMARCHY_ICON_SET, omaicon.SHELL_ICONS,
                     os.path.dirname(omaicon.CONF), os.path.join(self.home, '.local/share/icons')):
            shutil.rmtree(path, ignore_errors=True)
        os.makedirs(omaicon.OMARCHY_THEME)
        with open(os.path.join(omaicon.OMARCHY_THEME, 'icons.theme'), 'w') as f:
            f.write('Yaru-sage\n')
        os.makedirs(omaicon.OMARCHY_ICON_SET)
        for name in ('folio', 'foot', 'google-chrome', 'x'):
            with open(os.path.join(omaicon.OMARCHY_ICON_SET, name + '.svg'), 'w') as f:
                f.write(SVG)
        # No system icon themes, so Yaru-sage is missing as on a 4.6 install.
        self.empty = tempfile.mkdtemp(prefix='omaicon-xdg-')
        os.environ['XDG_DATA_DIRS'] = self.empty
        os.environ.pop('XDG_DATA_HOME', None)
        self.gsettings = []
        self.saved = {n: getattr(omaicon, n) for n in ('gsettings_set', 'gsettings_get', 'follow_gtk', 'refresh')}
        omaicon.gsettings_set = lambda name: self.gsettings.append(('set', name))
        omaicon.gsettings_get = lambda: 'OmaPixIcon'
        omaicon.follow_gtk = lambda theme: self.gsettings.append(('set', theme) if theme else ('reset', None))
        omaicon.refresh = lambda conf: None

    def tearDown(self):
        for name, fn in self.saved.items():
            setattr(omaicon, name, fn)
        shutil.rmtree(self.empty, ignore_errors=True)

    def status(self):
        out = io.StringIO()
        with redirect_stdout(out):
            omaicon.status()
        return json.loads(out.getvalue())

    def test_status_lists_omarchy_when_its_gtk_theme_is_missing(self):
        rows = self.status()['themes']
        self.assertEqual(rows[0]['name'], omaicon.FOLLOW)
        self.assertEqual(rows[0]['title'], 'Omarchy')
        self.assertEqual([os.path.basename(p) for p in rows[0]['previews']],
                         ['folio.svg', 'foot.svg', 'google-chrome.svg'])

    def test_status_has_no_omarchy_row_without_either(self):
        shutil.rmtree(omaicon.OMARCHY_ICON_SET)
        self.assertNotIn(omaicon.FOLLOW, [r['name'] for r in self.status()['themes']])

    def test_follow_drops_the_shell_copy_and_resets_gtk(self):
        stale = os.path.join(omaicon.SHELL_ICONS, omaicon.SHELL_PREFIX + '1', 'apps')
        os.makedirs(stale)
        os.makedirs(os.path.join(omaicon.THEME_DIR, 'scalable-1', 'apps'))
        omaicon.write_conf(ICON_THEME=omaicon.FOLLOW)
        omaicon.apply(omaicon.read_conf())
        self.assertFalse(os.path.exists(omaicon.SHELL_ICONS))
        # The shell would still find its SVGs for apps that ship only PNGs.
        self.assertFalse(os.path.exists(omaicon.THEME_DIR))
        self.assertEqual(self.gsettings, [('reset', None)])
        self.assertTrue(os.path.exists(omaicon.HOOK))

    def test_follow_keeps_the_gtk_theme_when_installed(self):
        theme = os.path.join(self.empty, 'icons', 'Yaru-sage')
        os.makedirs(os.path.join(theme, 'scalable/apps'))
        with open(os.path.join(theme, 'index.theme'), 'w') as f:
            f.write('[Icon Theme]\nName=Yaru-sage\nDirectories=scalable/apps\n')
        for name in ('folder', 'application-x-executable'):
            with open(os.path.join(theme, 'scalable/apps', name + '.svg'), 'w') as f:
                f.write(SVG)
        self.assertEqual(omaicon.omarchy_gtk_theme(), 'Yaru-sage')
        omaicon.write_conf(ICON_THEME=omaicon.FOLLOW)
        omaicon.apply(omaicon.read_conf())
        self.assertEqual(self.gsettings, [('set', 'Yaru-sage')])
        self.assertEqual(len(os.listdir(omaicon.SHELL_ICONS)), 1)


if __name__ == '__main__':
    unittest.main()
