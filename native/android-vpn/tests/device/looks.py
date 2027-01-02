#!/usr/bin/env python3
"""Pictures of the new pages: Arabic and Russian, light and dark, 390 and 1280 wide. Only for the trial of this branch."""
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from xml.sax.saxutils import escape

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "packaging")]
import daily
import remote
from remote import APP, MAIN


class Look(daily.Phone):
    def speak(self, folder):
        self.ru = {**remote.words("values"), **remote.words(folder)}

    def write(self, name, rows):
        body = "".join(f'<string name="{k}">{escape(v, {chr(10): "&#10;"})}</string>' if isinstance(v, str) else
                       f'<boolean name="{k}" value="{str(v).lower()}" />' if isinstance(v, bool) else f'<long name="{k}" value="{v}" />' for k, v in rows.items())
        with tempfile.NamedTemporaryFile("w", suffix=".xml", encoding="utf-8") as file:
            file.write(f"<?xml version='1.0' encoding='utf-8' standalone='yes' ?>\n<map>{body}</map>\n")
            file.flush()
            self.adb("push", file.name, "/data/local/tmp/x.xml")
        folder = f"/data/data/{APP}/shared_prefs"
        self.shell(f"mkdir -p {folder}; cp /data/local/tmp/x.xml {folder}/{name}.xml; chown $(stat -c %u:%g /data/data/{APP}) {folder} {folder}/{name}.xml; "
                   f"chmod 771 {folder}; chmod 660 {folder}/{name}.xml; restorecon -R {folder}")


def looks(phone, language, theme, name):
    phone.speak(f"values-{language}")
    phone.shell("am", "force-stop", APP)
    now = int(time.time() * 1000)
    minute, day = 60_000, 86_400_000
    phone.write("screen", {"language": language, "theme": theme, "welcome": True, "strangers": False, "away": "DE,US,NL"})
    lines = [(3 * day, "CONNECTED NONE PL"), (3 * day - 50 * minute, "OFF NONE"), (95 * minute, "CONNECTED NONE PL"), (80 * minute, "NETWORK MOBILE"),
             (70 * minute, "CLOSED NONE"), (68 * minute, "CHANGED SILENT FR"), (50 * minute, "CHANGED HAND PL"), (40 * minute, "OPEN NONE"), (35 * minute, "HIDDEN NONE"),
             (30 * minute, "NO_NETWORK NONE"), (20 * minute, "NETWORK WIFI"), (15 * minute, "CHANGED UNSAFE SE"), (12 * minute, "CHANGED AWAY FI"), (10 * minute, "PAUSED NONE"),
             (5 * minute, "CONNECTED NONE FI"), (2 * minute, "ENDED NONE")]
    phone.write("events", {"keep": True, "list": "".join(f"{now - ago} {text}\n" for ago, text in lines)})
    today = now // day
    phone.write("traffic", {"days": f"1 {now} w" + "".join(f"\n{today - at} {(at * 37 % 11) * 91 << 20} {(at * 53 % 7) * 1234 << 20}" for at in range(20, -1, -1)),
                            "limit": 5 << 30, "limit_all": False})
    phone.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
    time.sleep(3)
    phone.more("daily_ev_title")
    phone.shot(f"{name} events")
    phone.scroll()
    phone.shot(f"{name} events below")
    phone.more("daily_use_title")
    phone.shot(f"{name} traffic")
    phone.scroll()
    phone.shot(f"{name} traffic below")
    phone.scroll()
    phone.shot(f"{name} traffic end")
    phone.home()
    phone.tab("face_countries")
    phone.shot(f"{name} countries")
    phone.tap(phone.text("daily_away_title"))
    phone.shot(f"{name} away")
    phone.send("Something to read\nhttps://example.org/page")
    phone.shot(f"{name} shared")


def main():
    apk, serial, shots = sys.argv[1:4]
    phone = Look(serial, Path(shots), 0, [])
    phone.adb("root", check=False)
    phone.adb("wait-for-device")
    time.sleep(3)
    with tempfile.TemporaryDirectory() as folder:
        phone.adb("push", str(daily.eyes(folder)), "/data/local/tmp/eyes.jar")
    phone.shell("settings", "put", "secure", "disable_secure_windows", "1")
    phone.adb("install", "-t", "-r", apk)
    wrong = 0
    for size, density, language, theme, name in (("1080x2340", "443", "ar", "light", "ar light 390"), ("1080x2340", "443", "ru", "light", "ru light 390"),
                                                 ("1080x2340", "443", "ar", "dark", "ar dark 390"), ("1280x800", "160", "ru", "dark", "ru dark 1280"),
                                                 ("1280x800", "160", "ar", "light", "ar light 1280")):
        phone.shell("wm", "size", size)
        phone.shell("wm", "density", density)
        time.sleep(2)
        try:
            looks(phone, language, theme, name)
        except (SystemExit, subprocess.SubprocessError) as error:
            phone.shot(f"{name} the end")
            print(name, error, flush=True)
            wrong += 1
    sys.exit(wrong)


if __name__ == "__main__":
    main()
