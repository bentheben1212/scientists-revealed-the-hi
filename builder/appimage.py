"""Packs the Linux app folder make_app.py builds into one AppImage: builder/dist/3Dii_U_Builder-<version>-x86_64.AppImage.

The folder goes in whole, as PyInstaller and make_app.py left it, under usr/lib/3dii-u-builder/: app.py checks its file count and its engine's
stamp there, as it does in the Windows app's folder. AppRun starts its program. The AppImage is read-only while it runs, which the app expects of
its own folder anyway: it builds in ~/.local/share/3Dii U Builder (app.use_engine) and keeps its settings in ~/.config.

Needs appimagetool: $APPIMAGETOOL, or appimagetool on the PATH (https://github.com/AppImage/appimagetool). It runs without FUSE, as CI has none.
Run on its own: python builder/appimage.py "builder/dist/3Dii U Builder" """
import os
import shutil
import stat
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

ID = '3dii-u-builder'  # the desktop file's, the icon's and the folder's name
NAME = '3Dii U Builder'
APP_RUN = f'''#!/bin/sh
# 3Dii U Builder's AppImage: starts the app, which finds its build engine beside itself
HERE="$(dirname "$(readlink -f "$0")")"
exec "$HERE/usr/lib/{ID}/{NAME}" "$@"
'''
DESKTOP = f'''[Desktop Entry]
Type=Application
Name={NAME}
Comment=Turns your own 3DS game dumps into games for your Wii U
Exec={ID}
Icon={ID}
Terminal=false
Categories=Utility;
'''


def draw_icon(path, size=256):
    """the window's own icon (gui.draw_icon), as the PNG the AppImage and the desktop show"""
    os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
    from PySide6.QtGui import QGuiApplication
    if QGuiApplication.instance() is None:
        draw_icon.app = QGuiApplication(['appimage'])  # kept: Qt needs it alive while it paints
    import gui
    if not gui.draw_icon(size).save(path):
        sys.exit(f'the icon could not be written to {path}')


def appimagetool():
    tool = os.environ.get('APPIMAGETOOL') or shutil.which('appimagetool') or shutil.which('appimagetool-x86_64.AppImage')
    if not tool:
        sys.exit('appimagetool is needed to pack the AppImage: put it on the PATH, or name it in APPIMAGETOOL '
                 '(https://github.com/AppImage/appimagetool/releases)')
    return tool


def pack(app, out, version):
    """app: the folder make_app.py made. Returns the AppImage's path."""
    tool = appimagetool()
    appdir = os.path.join(out, 'AppDir')
    shutil.rmtree(appdir, ignore_errors=True)
    lib = os.path.join(appdir, 'usr', 'lib', ID)
    shutil.copytree(app, lib, symlinks=True)
    run = os.path.join(appdir, 'AppRun')
    with open(run, 'w', newline='\n') as f:
        f.write(APP_RUN)
    os.chmod(run, os.stat(run).st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    with open(os.path.join(appdir, ID + '.desktop'), 'w', newline='\n') as f:
        f.write(DESKTOP)
    icon = os.path.join(appdir, ID + '.png')
    draw_icon(icon)
    share = os.path.join(appdir, 'usr', 'share', 'icons', 'hicolor', '256x256', 'apps')
    os.makedirs(share)
    shutil.copyfile(icon, os.path.join(share, ID + '.png'))
    os.symlink(ID + '.png', os.path.join(appdir, '.DirIcon'))
    image = os.path.join(out, f'{NAME.replace(" ", "_")}-{version}-x86_64.AppImage')
    if os.path.exists(image):
        os.remove(image)
    env = dict(os.environ, ARCH='x86_64', APPIMAGE_EXTRACT_AND_RUN='1')  # no FUSE needed to run appimagetool's own AppImage
    r = subprocess.run([tool, '--no-appstream', appdir, image], env=env)
    if r.returncode or not os.path.isfile(image):
        sys.exit('appimagetool failed')
    shutil.rmtree(appdir, ignore_errors=True)
    return image


def main():
    if len(sys.argv) != 2 or not os.path.isdir(sys.argv[1]):
        sys.exit(__doc__)
    import credits
    print(pack(os.path.abspath(sys.argv[1]), os.path.dirname(os.path.abspath(sys.argv[1])), credits.VERSION))


if __name__ == '__main__':
    main()
