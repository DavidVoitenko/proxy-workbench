# SPDX-License-Identifier: GPL-3.0-only
"""Fails when the app calls a method that Android 8 does not have, unless it is one of ALLOWED.

    check.py CLASSES DEX        CLASSES: the compiled classes, DEX: the output of Levels.java

Such a call ends the app at its first use, and neither javac nor a test on the JVM notices it.
"""
import re
import struct
import subprocess
import sys
from pathlib import Path

#: Who may call what, because the code around it asks for the version first.
ALLOWED = {
    # What Android 9 brought. Android 8 does without it.
    ('ApkFiles.read', 'android/content/pm/PackageInfo.getLongVersionCode'),
    ('ApkFiles.read', 'android/content/pm/SigningInfo.getApkContentsSigners'),
    ('AppLock.showCover', 'android/widget/FrameLayout.setAccessibilityPaneTitle'),
    ('AutoUpdate.plan', 'android/app/job/JobInfo$Builder.setRequiredNetwork'),
    ('AutoUpdate.plan', 'android/app/job/JobInfo.getRequiredNetwork'),
    ('AutoUpdate.plan', 'android/net/NetworkRequest.hasTransport'),
    ('DiscreetStore.nameTask', 'android/app/ActivityManager$TaskDescription.<init>'),
    ('MainActivity.fit', 'android/view/DisplayCutout.getSafeInsetBottom'),
    ('MainActivity.fit', 'android/view/DisplayCutout.getSafeInsetLeft'),
    ('MainActivity.fit', 'android/view/DisplayCutout.getSafeInsetRight'),
    ('MainActivity.fit', 'android/view/DisplayCutout.getSafeInsetTop'),
    ('MainActivity.fit', 'android/view/WindowInsets.getDisplayCutout'),
    ('MainActivity.show', 'android/widget/LinearLayout.setAccessibilityPaneTitle'),
    ('ScanScreen.lambda$read', 'android/graphics/ImageDecoder$ImageInfo.getSize'),
    ('ScanScreen.lambda$read', 'android/graphics/ImageDecoder.setAllocator'),
    ('ScanScreen.lambda$read', 'android/graphics/ImageDecoder.setTargetSize'),
    ('ScanScreen.read', 'android/graphics/ImageDecoder.createSource'),
    ('ScanScreen.read', 'android/graphics/ImageDecoder.decodeBitmap'),
    ('TaskerControl.onMain', 'android/content/Context.getMainExecutor'),
    ('Ui.heading', 'android/view/View.setAccessibilityHeading'),
    ('Ui.weight', 'android/graphics/Typeface.create'),
    # What Android 10 brought. Android 8 and 9 do without it.
    ('AppLock.api29BiometricReady', 'android/hardware/biometrics/BiometricManager.canAuthenticate'),
    ('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt$Builder.<init>'),
    ('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt$Builder.build'),
    ('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt$Builder.setDeviceCredentialAllowed'),
    ('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt$Builder.setSubtitle'),
    ('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt$Builder.setTitle'),
    ('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt.authenticate'),
    ('AppLock.authenticate', 'org/proxyworkbench/vpn/MainActivity.getMainExecutor'),
    ('AutoNetWatch.callbackIntent', 'android/content/Intent.setIdentifier'),
    ('HomeNetwork.closed', 'android/app/AppOpsManager.unsafeCheckOpNoThrow'),
    ('Look.resolve', 'android/net/DnsResolver.getInstance'),
    ('Look.resolve', 'android/net/DnsResolver.query'),
    ('QuickTile.draw', 'android/service/quicksettings/Tile.setSubtitle'),
    ('SignInScreen.literal', 'android/net/InetAddresses.parseNumericAddress'),
    ('TunnelService$Connection.blockRoad', 'android/net/VpnService$Builder.setMetered'),
    ('TunnelService.enterForeground', 'org/proxyworkbench/vpn/TunnelService.startForeground'),
    ('TunnelService.establish', 'android/net/VpnService$Builder.setMetered'),
    ('TunnelService.locks', 'org/proxyworkbench/vpn/TunnelService.isLockdownEnabled'),
    ('TunnelService.stays', 'org/proxyworkbench/vpn/TunnelService.isAlwaysOn'),
    # Later versions.
    ('MainActivity.fit', 'android/view/WindowInsets.getInsets'),
    ('MainActivity.fit', 'android/view/WindowInsets$Type.systemBars'),
    ('MainActivity.fit', 'android/view/WindowInsets$Type.displayCutout'),
    ('MainActivity.fit', 'android/view/WindowInsets$Type.ime'),
    ('MainActivity.onCreate', 'android/view/Window.setDecorFitsSystemWindows'),
    ('TunnelService.action', 'android/app/Notification$Action$Builder.setAuthenticationRequired'),
    ('Ui.secret', 'android/widget/TextView.setImportantForContentCapture'),
    ('AutoUpdate.give', 'android/content/pm/PackageInstaller$SessionParams.setRequireUserAction'),
    ('QuickTile.offer', 'android/app/StatusBarManager.requestAddTileService'),
    ('QuickTile.offer', 'android/content/Context.getMainExecutor'),
    ('QuickTile.open', 'android/service/quicksettings/TileService.startActivityAndCollapse'),
    ('Theme.apply', 'android/app/Activity.getSplashScreen'),
    ('Theme.apply', 'android/window/SplashScreen.setSplashScreenTheme'),
    ('Crash$Ended.look', 'android/app/ActivityManager.getHistoricalProcessExitReasons'),
    ('Crash$Ended.look', 'android/app/ApplicationExitInfo.getReason'),
    ('Crash$Ended.look', 'android/app/ApplicationExitInfo.getStatus'),
    ('Crash$Ended.look', 'android/app/ApplicationExitInfo.getTimestamp'),
    ('Crash$Ended.look', 'android/app/ApplicationExitInfo.getTraceInputStream'),
    ('Invite$Source.handed', 'android/content/pm/PackageManager.getInstallSourceInfo'),
    ('Invite$Source.handed', 'android/content/pm/InstallSourceInfo.getInstallingPackageName'),
    ('Invite$Source.handed', 'android/content/pm/InstallSourceInfo.getPackageSource'),
    ('AppLock.authenticate', 'android/hardware/biometrics/BiometricPrompt$Builder.setAllowedAuthenticators'),
}
MOVED = 'ExternalSyntheticApiModelOutline'


class Dex:
    def __init__(self, data):
        self.data = data

    def word(self, at):
        return struct.unpack_from('<I', self.data, at)[0]

    def half(self, at):
        return struct.unpack_from('<H', self.data, at)[0]

    def leb(self, at):
        value = shift = 0
        while True:
            byte = self.data[at]
            at += 1
            value |= (byte & 127) << shift
            shift += 7
            if byte < 128:
                return value, at

    def string(self, index):
        _, at = self.leb(self.word(self.word(60) + 4 * index))
        return self.data[at:self.data.index(b'\0', at)].decode('utf-8', 'replace')

    def type(self, index):
        return self.string(self.word(self.word(68) + 4 * index))

    def method(self, index):
        at = self.word(92) + 8 * index
        proto = self.word(76) + 12 * self.half(at + 2)
        listed = self.word(proto + 8)
        arguments = ''.join(self.type(self.half(listed + 4 + 2 * k)) for k in range(self.word(listed))) if listed else ''
        return self.type(self.half(at))[1:-1], self.string(self.word(at + 4)), f'({arguments}){self.type(self.word(proto + 4))}'

    def moved(self):
        """The calls inside of the classes that D8 has made for them."""
        found = set()
        for index in range(self.word(96)):
            row = self.word(100) + 32 * index
            if MOVED not in self.type(self.word(row)):
                continue
            sizes, at = [], self.word(row + 24)
            for _ in range(4):
                size, at = self.leb(at)
                sizes.append(size)
            for _ in range(sizes[0] + sizes[1]):
                _, at = self.leb(at)
                _, at = self.leb(at)
            for _ in range(sizes[2] + sizes[3]):
                _, at = self.leb(at)
                _, at = self.leb(at)
                code, at = self.leb(at)
                # One call with its arguments, so the first instruction that is one is the only one.
                first = code + 16
                for unit in range(self.word(code + 12)):
                    operation = self.data[first + 2 * unit]
                    if 0x6e <= operation <= 0x72 or 0x74 <= operation <= 0x78:
                        found.add(self.method(self.half(first + 2 * unit + 2)))
                        break
        return found


def callers(folder):
    """(our class and method, holder, name, descriptor) of every call."""
    files = sorted(map(str, Path(folder).rglob('*.class')))
    text = subprocess.run(['javap', '-p', '-c', *files], capture_output=True, text=True, check=True).stdout
    owner = method = whole = ''
    for line in text.splitlines():
        if found := re.match(r'(?:\w+ )*(?:class|interface|enum) ([\w.$]+)', line):
            owner, whole = found[1].rpartition('.')[2], found[1].replace('.', '/')
        elif found := re.match(r'  \S.*?([\w$]+)\(.*\)(?: throws .*)?;$', line):
            method = re.sub(r'(lambda\$\w+)\$\d+$', r'\1', found[1])  # javac counts them through the whole class
        elif found := re.search(r'// (?:Interface)?Method ([\w/$]+)\."?([<>\w$]+)"?:(\S+)', line):
            yield f'{owner}.{method}', found[1], found[2], found[3]
        elif found := re.search(r'// (?:Interface)?Method "?([<>\w$]+)"?:(\S+)', line):
            yield f'{owner}.{method}', whole, found[1], found[2]    # of the class itself, also one that Android left to it


def main(classes, dex):
    newer = Dex(Path(dex).read_bytes()).moved()
    if not newer:
        sys.exit('No newer call was found, not even the allowed ones, so this check does not work any more')
    calls = {(place, f'{holder}.{name}') for place, holder, name, descriptor in callers(classes) if (holder, name, descriptor) in newer}
    missed = {f'{holder}.{name}' for holder, name, _ in newer} - {call for _, call in calls}
    wrong = sorted(calls - ALLOWED)
    for place, call in wrong:
        print(f'{place} calls {call}, which Android 8 does not have', file=sys.stderr)
    for call in sorted(missed):
        print(f'{call} is newer than Android 8, and nobody was found who calls it', file=sys.stderr)
    if wrong or missed:
        sys.exit(1)
    print(f'Calls newer than Android 8, all behind a question for the version: {len(calls)}')


if __name__ == '__main__':
    main(*sys.argv[1:])
