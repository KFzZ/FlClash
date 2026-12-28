import io
import re
from pathlib import Path
from xml.etree import ElementTree as ET

import cairosvg
from PIL import Image, ImageDraw

from patch import check, edit, once

APP = Path('android/app/src/main')
RES = APP / 'res'
COMMON = Path('android/common/src/main')
SERVICE = Path('android/service/src/main')
ART = Path(__file__).with_name('SVG.svg')


def render(side):
    data = cairosvg.svg2png(bytestring=ART.read_bytes(), output_width=side, output_height=side)
    return Image.open(io.BytesIO(data)).convert('RGBA')


def glyph(mono=False, inset=False):
    paths = ET.parse(ART).findall('.//{http://www.w3.org/2000/svg}path')
    check(len(paths) == 3, 'Review new FW artwork')
    color = '#FFFFFFFF' if mono else '#FF2EB9F2'
    content = ''.join(f'<path android:pathData="{p.get("d")}" android:strokeWidth="{p.get("stroke-width")}" '
                      f'android:strokeColor="{color}" android:strokeLineCap="round" android:strokeLineJoin="round"/>' for p in paths)
    if inset:
        content = '<group android:pivotX="512" android:pivotY="512" android:scaleX="0.6" android:scaleY="0.6">' + content + '</group>'
    dp = 108 if inset else 24 if mono else 65
    return (f'<vector xmlns:android="http://schemas.android.com/apk/res/android" android:width="{dp}dp" '
            f'android:height="{dp}dp" android:viewportWidth="1024" android:viewportHeight="1024">{content}</vector>\n')


def icons():
    image = render(384)
    image.save('assets/images/icon.png', optimize=True)
    drawable = RES / 'drawable'
    for name in ('ic_launcher_art', 'ic_launcher_glyph', 'ic_splash_glyph'):
        (drawable / (name + '.xml')).unlink()
        folder = RES / 'drawable-xxxhdpi'
        image.resize((260, 260), Image.Resampling.LANCZOS).save(folder / (name + '.png'), optimize=True)
    (drawable / 'ic_launcher_monochrome.xml').write_text(glyph(True, True))
    (drawable / 'ic_launcher_plate.xml').write_text('<shape xmlns:android="http://schemas.android.com/apk/res/android" android:shape="rectangle"><solid android:color="#FF101D30"/></shape>\n')
    for name in ('ic', 'ic_service'):
        (SERVICE / 'res/drawable' / (name + '.xml')).write_text(glyph(True))
    for path in RES.glob('mipmap-*/ic_launcher*.webp'):
        with Image.open(path) as old:
            w, h = old.size
        canvas = Image.new('RGBA', (w, h), '#101D30')
        n = int(min(w, h) * 0.90)
        canvas.alpha_composite(render(n), ((w - n) // 2, (h - n) // 2))
        if 'round' in path.name:
            mask = Image.new('L', canvas.size)
            ImageDraw.Draw(mask).ellipse((0, 0, w - 1, h - 1), fill=255)
            canvas.putalpha(mask)
        canvas.save(path, lossless=True, method=6)
    banner = Image.new('RGBA', (320, 180), '#101D30')
    banner.alpha_composite(render(176), (72, 2))
    banner.save(RES / 'mipmap-xhdpi/ic_banner.png', optimize=True)
    for path in RES.glob('mipmap-anydpi*/ic_launcher*.xml'):
        check('@drawable/ic_launcher_foreground' in path.read_text(), 'Adaptive icon changed')
    check('@drawable/ic_launcher_art' in (drawable / 'ic_launcher_foreground.xml').read_text(), 'Icon foreground changed')


def gradle(s):
    for flag in ['isMinifyEnabled = true', 'isShrinkResources = true', 'useLegacyPackaging = true']:
        check(flag in s, f'Review release packaging: {flag}')
    s = once(s, 'applicationId = "com.follow.clash"', 'applicationId = "com.fw.proxy"')
    s = once(s, 'versionCode = flutter.versionCode', 'versionCode = 78')
    s = once(s, 'versionName = flutter.versionName', 'versionName = "91"')
    s = once(s, '                signingConfig = signingConfigs.getByName("debug")\n                applicationIdSuffix = ".dev"',
             '                error("FW release signing is not configured")')
    return s + '''
androidComponents {
    onVariants(selector().withBuildType("release")) { variant ->
        variant.outputs.forEach { output ->
            output.versionCode.set(78)
            output.versionName.set("91")
        }
    }
}
'''


def manifest(s):
    pattern = r'(?s)\s*<intent-filter>(?:(?!</intent-filter>).)*android:host="install-config".*?</intent-filter>'
    s, n = re.subn(pattern, '', s)
    check(n == 1, 'Review Android profile import links')
    s = once(s, '    <uses-permission android:name="android.permission.REQUEST_INSTALL_PACKAGES" />\n', '')
    return s


def notifications(s):
    s = once(s, 'setContentTitle("FlClash")', 'setContentTitle("FW")')
    return once(s, 'setContentTitle(params.title)', 'setContentTitle("FW")')


def trim(s):
    s = once(s, '    - assets/images/avatar/\n', '')
    return once(s, '    - assets/images/\n', '    - assets/images/icon.png\n')


def main():
    edit('android/app/build.gradle.kts', gradle)
    edit(APP / 'AndroidManifest.xml', manifest)
    edit(COMMON / 'res/values/strings.xml', lambda s: once(s, '<string name="app_name">FlClash</string>',
         '<string name="app_name">FW</string>').replace('FlClash Service', 'FW Service'))
    edit(SERVICE / 'java/com/follow/clash/service/modules/NotificationModule.kt', notifications)
    edit('lib/common/constant.dart', lambda s: once(s, "const appName = 'FlClash';", "const appName = 'FW';"))
    edit('lib/application.dart', lambda s: once(s, 'title: appTitle(developerBuild: ref.watch(isDeveloperBuildProvider)),', "title: 'FW',"))
    edit('pubspec.yaml', trim)
    icons()
    print('FW: branded release, retained internal channel and JNI names, pruned desktop icon and contributor assets')


if __name__ == '__main__':
    main()
