#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-3.0-only
"""One day with the app on an emulator: what it shows is compared with what this script has done.

    daily.py APK SERIAL [--shots FOLDER]

Three VPN servers of our own run on this machine, and each one says in its log what it has carried:

    Germany   its name says where it stands
    Poland    the only one that opens the site which the browser shares
    Quick     its name says nothing. Only who asks through it learns in which country sites see it

Countries that are left out, the way back to the previous server, a shared site, the list "What happened", a file of a known
size through mobile data and through Wi-Fi, a disguise and a wrong clock. Only for an emulator, which is thrown away afterwards.
"""
import argparse
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import shlex
import subprocess
import sys
import tempfile
import threading
import time
import urllib.request
import xml.etree.ElementTree as ET

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[3] / "packaging")]
import release_start
import remote
from remote import APP, MAIN, require

#: The website of this project. The name is real, because its certificate has to be.
SITE = "proxyworkbench.com"
#: What the core asks through a server to learn in which country sites see it.
TRACE = "1.1.1.1"
SECRET = "a-page-that-is-nobodys-business"
MB = 1 << 20


@contextmanager
def files():
    """A page of a few bytes, and one of as many megabytes as its address says."""
    class Page(BaseHTTPRequestHandler):
        def do_GET(self):
            size = int(self.path.strip("/") or 0) * MB or 64
            self.send_response(200)
            self.send_header("Content-Length", str(size))
            self.end_headers()
            try:
                for _ in range(0, size, 65536):
                    self.wfile.write(b"x" * min(65536, size))
            except OSError:
                pass

        def log_message(self, *_):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Page)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        yield server.server_port
    finally:
        server.shutdown()
        server.server_close()


class Place:
    """One of the three servers. It can be switched off and on again at the same port."""

    def __init__(self, core, name, *opens):
        self.server = release_start.Server(core)
        self.name, self.opens, self.old, self._run, self.log = name, opens, "", None, None
        self.port = release_start.free_port()

    @property
    def key(self):
        self.server.port = self.port
        return self.server.key("10.0.2.2").rpartition("#")[0] + "#" + self.name

    def on(self):
        names = (release_start.NAME, release_start.CHECKED, *self.opens)
        self._run = release_start.running(self.server.core, self.port, **{
            "log-level": "info", "listeners": [{"name": "daily", "type": "shadowsocks", "listen": "127.0.0.1", "port": self.port,
                                                "cipher": release_start.CIPHER, "password": self.server.password, "udp": True}],
            "rules": [*(f"IP-CIDR,{name}/32,DIRECT,no-resolve" if name == TRACE else f"DOMAIN,{name},DIRECT" for name in names), "MATCH,REJECT"]})
        self.log = self._run.__enter__()
        print(f"{self.name} is on", flush=True)

    def off(self):
        if self._run is not None:
            self.old += self.log()
            run, self._run = self._run, None
            run.__exit__(None, None, None)
            print(f"{self.name} is off", flush=True)

    def carried(self, name):
        """How often this server was asked for the name."""
        return sum(name + ":" in line for line in (self.old + (self.log() if self._run is not None else "")).splitlines())


def eyes(folder):
    """Eyes.java as a program for Android, made with the tools that the machines of GitHub have anyway."""
    sdk = Path(os.environ.get("ANDROID_HOME") or os.environ["SDK"])
    newest = lambda place, name: max(sdk.glob(f"{place}/*/{name}"), key=lambda path: [int(part) for part in re.findall(r"\d+", path.parent.name)] or [0])
    jar = newest("platforms", "android.jar")
    subprocess.run(["javac", "--release", "8", "-Xlint:-options", "-cp", jar, "-d", folder, HERE / "Eyes.java"], check=True)
    subprocess.run([newest("build-tools", "d8"), "--min-api", "26", "--lib", jar, "--output", Path(folder, "eyes.jar"), Path(folder, "Eyes.class")], check=True)
    return Path(folder, "eyes.jar")


class Phone(remote.Device):
    def nodes(self):
        """What a screen reader finds now. The clock on the main page never lets "uiautomator dump" come to its end."""
        said = ""
        for attempt in range(8):
            try:
                said = self.adb("shell", "CLASSPATH=/data/local/tmp/eyes.jar app_process /system/bin Eyes 2>&1", check=False, timeout=30)
                text = said[said.index("<hierarchy>"):said.rindex("</hierarchy>") + 12]
                nodes = [node for node in ET.fromstring(text).iter("node")]
                if nodes:
                    for node in nodes:
                        for name in ("text", "content-desc"):
                            node.set(name, remote.plain(node.get(name) or ""))
                    return nodes
            except (ValueError, ET.ParseError, subprocess.TimeoutExpired):
                pass
            time.sleep(1)
        sys.exit(f"The window cannot be read: {said[-600:]!r}")

    def __init__(self, serial, shots, port, places):
        super().__init__(serial, shots)
        self.port, self.places = port, places
        self.api = int(self.shell("getprop", "ro.build.version.sdk"))
        self.ru = remote.words("values-ru")       # the test build speaks Russian on every device

    def text(self, name, *values):
        text = self.ru[name]
        for at, value in enumerate(values, 1):
            text = text.replace(f"%{at}$s", value)
        return text

    def find(self, wanted, whole=True):
        for node in self.nodes():
            for said in (node.get("text") or "", node.get("content-desc") or ""):
                said = said.casefold()          # some versions of Android write the buttons of a question in capitals
                if said == wanted.casefold() or not whole and wanted.casefold() in said:
                    left, top, right, bottom = remote.bounds(node)
                    if right > left and bottom > top:
                        return (left + right) // 2, (top + bottom) // 2
        return None

    def scroll(self, up=False, far=.35):
        width, height = self.size()
        low, high = str(int(height * .78)), str(int(height * (.78 - far)))
        self.shell("input", "swipe", str(width // 2), *((high, str(width // 2), low) if up else (low, str(width // 2), high)), "300")
        time.sleep(.6)

    def sees(self, wanted, seconds=30, whole=False):
        """Until these words stand on the page, perhaps further down."""
        end, turn, last = time.monotonic() + seconds, 0, ""
        while not (place := self.find(wanted, whole)):
            head = " | ".join(dict.fromkeys(re.sub(r"\d+", "#", words) for node in self.nodes() if (words := remote.words_of(node))))[:150]
            if seconds > 60 and head != last:          # a long wait says what it has seen on its way
                print(f"   {time.strftime('%M:%S')} {head}", flush=True)
                last = head
            if time.monotonic() > end:
                there = [words for node in self.nodes() if (words := remote.words_of(node))]
                sys.exit(f"The page does not say {wanted!r}. It says: {there[:60]}")
            turn += 1
            if turn > 2:
                self.scroll(up=turn % 8 > 4)
        return place

    def tap(self, wanted, whole=True, seconds=10):
        """Press these words, further down on the page if need be."""
        height = self.size()[1]
        end, turn, last = time.monotonic() + seconds, 0, None
        while turn < 40:
            place = self.find(wanted, whole)
            # Half of a row may hide behind the tabs at the bottom. What does not move any more stands at the end of its page.
            if place and (height * .06 < place[1] < height * .86 or place == last):
                self.shell("input", "tap", str(place[0]), str(place[1]))
                time.sleep(1.5)
                return
            turn, last = turn + 1, place
            if place:
                self.scroll(up=place[1] < height * .5, far=.2)
            elif turn > 2 and (turn > 3 or time.monotonic() > end - seconds + 3):
                self.scroll(up=turn > 24)
            if time.monotonic() > end and turn > 32:
                break
        there = [words for node in self.nodes() if (words := remote.words_of(node))]
        sys.exit(f"{wanted!r} cannot be pressed. The page says: {there[:60]}")

    def close_keyboard(self):
        """A swipe that begins on the keyboard moves no page."""
        if "mInputShown=true" in self.shell("dumpsys", "input_method", check=False):
            self.shell("input", "keyevent", "KEYCODE_BACK")
            time.sleep(1)

    def tab(self, name):
        """One of the three tabs at the bottom, which are on no other page."""
        place = self.sees(self.text(name), whole=True)
        self.shell("input", "tap", str(place[0]), str(place[1]))
        time.sleep(1.5)

    def home(self):
        """Back to the main page, whatever is open."""
        for _ in range(6):
            tab = self.find(self.text("face_home"))
            if tab:
                self.shell("input", "tap", str(tab[0]), str(tab[1]))
                time.sleep(1.5)
                return
            self.shell("input", "keyevent", "KEYCODE_BACK")
            time.sleep(1)
        sys.exit("No way leads back to the main page")

    def open(self):
        """The app from its beginning. Before its tabs are there, Back would only close it again."""
        self.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
        end = time.monotonic() + 60
        while not self.find(self.text("face_home")):
            require(time.monotonic() < end, "The app shows no main page")
            if self.find(self.text("face_start")):      # the welcome, which nobody has answered: the servers came from another app
                self.tap(self.text("face_start"))
            time.sleep(1)

    def more(self, name):
        self.home()
        self.tab("more")
        self.tap(self.text(name))

    def get(self, path="", hold=3, seconds=14):
        """Ask for a page from the phone itself, which takes the VPN. The number of bytes that came."""
        ask = (rf"(printf 'GET /{path} HTTP/1.0\r\nHost: {release_start.NAME}\r\n\r\n'; sleep {hold}) | "
               f"timeout {seconds} nc -w {seconds - 2} {release_start.NAME} {self.port} 2>/dev/null | wc -c")
        said = self.adb("shell", ask, check=False, timeout=seconds + 30).split()
        return int(said[-1]) if said and said[-1].isdigit() else 0

    def carrier(self, wanted=None, seconds=90):
        """Which server has carried a page just now. With `wanted`: until it is this one."""
        end, seen = time.monotonic() + seconds, None
        while True:
            before = {place.name: place.carried(release_start.NAME) for place in self.places}
            if self.get() > 64:
                time.sleep(.5)
                now = [place.name for place in self.places if place.carried(release_start.NAME) > before[place.name]]
                seen = now[-1] if now else "nobody"
                if wanted is None or seen == wanted:
                    return seen
            if time.monotonic() > end:
                sys.exit(f"{wanted or 'No server'} does not carry the page, the last one was {seen}")
            time.sleep(1)

    def radio(self, name, on):
        user = ("su", "0") if self.api < 28 else ()
        self.shell(*user, "svc", name, "enable" if on else "disable")

    def link(self, wanted, seconds=60):
        """Until Android itself uses this kind of network below the VPN."""
        end = time.monotonic() + seconds
        while time.monotonic() < end:
            rows = [line for line in self.shell("dumpsys", "connectivity", check=False).splitlines()
                    if "NetworkAgentInfo" in line and not re.search(r"ni\{VPN|\[VPN|Transports: [A-Z|]*VPN", line) and "VALIDATED" in line]
            if any(wanted in line for line in rows) and not (wanted == "MOBILE" and any("WIFI" in line for line in rows)):
                return
            time.sleep(1)
        sys.exit(f"The phone does not go over to {wanted}")

    def notices(self):
        """The words and the buttons of every notification that Android shows now."""
        return remote.plain(self.adb("shell", "dumpsys", "notification", "--noredact", check=False))

    def saved(self, name):
        """A file with settings of the app, as the phone keeps it. {} when there is none."""
        text = self.adb("shell", f"cat /data/data/{APP}/shared_prefs/{name}.xml 2>/dev/null", check=False)
        if "<map" not in text:
            return {}
        return {row.get("name"): row.text if row.tag == "string" else row.get("value") for row in ET.fromstring(text[text.index("<"):].encode())}

    def send(self, text):
        """"Share" in another app."""
        self.shell("am", "start", "-W", "-a", "android.intent.action.SEND", "-t", "text/plain", "--es", "android.intent.extra.TEXT",
                   shlex.quote(text), "-n", f"{APP}/{MAIN}")
        time.sleep(2)


def country():
    """Where sites see this machine, and so every server of it."""
    with urllib.request.urlopen(f"https://{TRACE}/cdn-cgi/trace", timeout=20) as reply:
        return re.search(r"^loc=([A-Z]{2})$", reply.read().decode(), re.M)[1]


#: In the language of the test build.
NAMES = {"DE": "Германия", "PL": "Польша", "US": "Соединенные Штаты", "NL": "Нидерланды", "IE": "Ирландия", "GB": "Великобритания"}


def leave_out(phone, now, *codes):
    """The switches of the page "Do not connect through…". The same press allows a country again. `now`: those that the page then names."""
    phone.home()
    phone.tab("face_countries")
    phone.tap(phone.text("daily_away_title"))
    for code in codes:
        field = phone.sees(phone.text("face_find"))
        phone.shell("input", "tap", str(field[0]), str(field[1]))
        time.sleep(1)
        phone.shell("input", "text", code)
        time.sleep(2)
        phone.tap(NAMES[code])
        phone.shot(f"{code} in the list of countries")
        phone.tap(phone.text("field_clear"))
    phone.sees(phone.text("daily_away_now", ", ".join(NAMES[code] for code in now)) if now else phone.text("daily_away_none"))


def by_hand(phone, name):
    """"Only this server" on the page of one's own server."""
    phone.home()
    phone.tab("face_countries")
    phone.tap(name, whole=False)
    phone.tap(phone.text("key_use"))


def events(phone):
    """The rows of the page "What happened" that are in sight. None of them may name a server, a site or a network."""
    phone.more("daily_ev_title")
    time.sleep(1)
    phone.shot("what happened")
    rows = [words for node in phone.nodes() if re.match(r"\d{1,2}:\d\d", words := node.get("content-desc") or "")]
    everything = " ".join(remote.words_of(node) for node in phone.nodes())
    for secret in ("10.0.2.2", "gstatic", release_start.NAME, SITE, "AndroidWifi", "Quick", *(str(place.port) for place in phone.places)):
        require(secret not in everything, f"The list names {secret}")
    return rows


def day(phone, apk):
    germany, poland, quick = phone.places
    here = country()
    require(here in NAMES, f"Add {here} to NAMES: this machine stands there")
    print("Sites see this machine in", here, flush=True)
    germany.on()
    phone.adb("install", "-t", "-r", str(apk))
    phone.shell("appops", "set", APP, "ACTIVATE_VPN", "allow")
    if phone.api >= 33:
        phone.shell("pm", "grant", APP, "android.permission.POST_NOTIFICATIONS")
    if phone.shots:
        phone.shell("settings", "put", "secure", "disable_secure_windows", "1")
    phone.adb("logcat", "-c", check=False)

    # 1. Three servers of the person, of which one works now.
    phone.send("\n".join(place.key for place in phone.places))
    phone.tap(phone.text("review_add"), seconds=60)
    require(phone.carrier("Germany") == "Germany", "Germany")
    print("1. Connected through Germany", flush=True)

    # 2. Germany is left out. Nobody knows where Quick stands, so it is tried, and it shows the address of the phone.
    quick.on()
    leave_out(phone, ("DE",), "DE")
    phone.home()
    phone.sees(phone.text("trouble_avoided"), 120)
    require(phone.carrier() == "Germany", "After a try in vain the same connection has to go on, and not the next best")
    # The same once more, and now the country of Quick follows at once, while the search for the first one still runs.
    leave_out(phone, (), "DE")
    phone.home()
    leave_out(phone, ("DE",), "DE")
    leave_out(phone, ("DE", here), here)
    # Now the person leaves the app instead of the page. That counts too, and a notice tells how it has ended, until the page does.
    phone.shell("input", "keyevent", "KEYCODE_HOME")
    end = time.monotonic() + 150
    while phone.text("daily_away_kept") not in phone.notices():
        require(time.monotonic() < end, "No notice says that the connection leads through a country that is left out")
        time.sleep(3)
    phone.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
    phone.home()
    phone.sees(phone.text("trouble_avoided"), 120)
    require(phone.text("daily_away_kept") not in phone.notices(), "The page says it now, and the notice is still there")
    phone.shot("nobody is left")
    phone.tab("face_countries")
    phone.shot("the page Countries")
    phone.home()
    require(phone.carrier() == "Germany", "The connection has to go on while nobody else answers")
    require(quick.carried(TRACE) > 0, "Nobody has asked through Quick where it stands")
    require(quick.carried(release_start.NAME) == 0, "Quick has carried the person although its country is left out")
    print("2. Quick answers and stands in a country that is left out. The connection stays, and the page says why", flush=True)

    # 3. Poland comes back, and the button finds it.
    poland.on()
    phone.tap(phone.text("help_retry"))
    phone.carrier("Poland")
    require(quick.carried(release_start.NAME) == 0, "Quick has carried the person")
    print("3. Poland has taken over", flush=True)

    # 4. What the person picks by hand counts more than the list, and for two minutes the one before can be taken again.
    by_hand(phone, "Quick")
    phone.carrier("Quick")
    phone.home()
    phone.sees(phone.text("daily_back"))
    phone.shot("the previous server")
    require(phone.text("daily_back") in phone.notices(), "The notification does not offer the previous server")
    phone.tap(phone.text("daily_back"))
    phone.carrier("Poland")
    phone.home()
    require(not phone.find(phone.text("daily_back")), "After the way back there is no way back")
    print("4. The previous server carries the connection again", flush=True)

    # 5. The same with a server that has died meanwhile.
    by_hand(phone, "Quick")
    phone.carrier("Quick")
    poland.off()
    phone.home()
    phone.tap(phone.text("daily_back"))
    phone.sees(phone.text("trouble_previous_silent"), 150)
    require(phone.carrier() == "Quick", "The new server has to stay")
    print("5. The previous server is dead, the page says so, and the connection stays", flush=True)

    # 6. "Share" in a browser. Quick does not open this site, and Poland does. The country of Quick is allowed again.
    poland.on()
    leave_out(phone, ("DE",), here)
    asked = {place.name: place.carried(SITE) for place in phone.places}
    phone.send(f"Something to read\nhttps://{SITE}/{SECRET}?token={SECRET}#end")
    phone.sees(phone.text("daily_share_title"))
    phone.shot("a shared site")
    said = " ".join(remote.words_of(node) for node in phone.nodes())
    require(SITE in said and SECRET not in said, "Only the name of the site belongs on the page")
    require(phone.carrier() == "Quick" and asked == {place.name: place.carried(SITE) for place in phone.places}, "Something has begun without a tap")
    phone.tap(phone.text("daily_share_find"))
    phone.tap(phone.text("safe_own_only"))      # the question about the servers of strangers comes first, as always
    phone.carrier("Poland", 150)
    require(poland.carried(SITE) > 0 and quick.carried(SITE) > 0, "Both had to be asked for the site")
    require(germany.carried(SITE) == 0, "Germany is left out and was asked")
    print("6. The shared site has found the server that opens it", flush=True)

    # 7. Files of a known size, first through mobile data and then through Wi-Fi.
    before = traffic(phone)
    phone.radio("wifi", False)
    phone.link("MOBILE")
    phone.carrier(seconds=120)
    require(phone.get("12", 40, 60) > 12 * MB, "The file has not come through mobile data")
    phone.radio("wifi", True)
    phone.link("WIFI")
    phone.carrier(seconds=120)
    require(phone.get("25", 50, 75) > 25 * MB, "The file has not come through Wi-Fi")
    after = traffic(phone)
    phone.shot("traffic")
    mobile, other = (now - was for now, was in zip(after, before))
    print(f"7. Of 12 MB through mobile data the page shows {mobile}, of 25 MB through Wi-Fi {other}", flush=True)
    require(12 <= mobile <= 15 and 25 <= other <= 30, f"Wrong sums: {before} and then {after}")

    # The own limit: a tenth of a gigabyte, and Wi-Fi counts too. One notice at 80 per cent, one at 100, and the VPN goes on.
    phone.tap(phone.text("daily_use_own"))
    field = phone.sees(phone.text("daily_use_typed"))
    phone.shell("input", "tap", str(field[0]), str(field[1]))
    time.sleep(1)
    phone.shell("input", "text", "0.1")
    time.sleep(1)
    phone.shot("typing the limit")
    phone.close_keyboard()
    phone.tap(phone.text("save"))
    phone.tap(phone.text("daily_use_everything"))
    phone.shot("the own limit")
    near, full = phone.text("daily_use_near"), phone.text("daily_use_full")
    require(near not in phone.notices() and full not in phone.notices(), "A notice came too early")
    used = sum(traffic(phone))
    for share, title in ((.87, near), (1.06, full)):
        size = round(102.4 * share - used)
        require(phone.get(str(size), 70, 95) > size * MB, f"The file of {size} MB has not come")
        used = sum(traffic(phone))
        require(title in phone.notices(), f"No notice at {used} MB of 102")
    require(phone.carrier(), "The connection has ended because of the limit")
    print("   The notices at 80 and at 100 per cent of the own limit have come, and the connection goes on", flush=True)

    # 8. A pause, its end, and the end of the day.
    phone.home()
    phone.tap(phone.text("quick_pause"))
    phone.tap(phone.text("quick_pause_5"))
    phone.sees(phone.text("quick_resume_now"))
    phone.tap(phone.text("quick_resume_now"))
    phone.carrier(seconds=120)
    phone.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
    rows = events(phone)
    print("8. The page says:", *rows, sep="\n   ", flush=True)
    require(any(phone.text("daily_ev_connected") in row for row in rows[:2]), "The last thing that happened was a connection")

    # 9. Nothing was written so far. The switch writes it, without a name or an address, and the button erases it.
    require(not phone.saved("events"), "The list was written without a yes")
    phone.tap(phone.text("daily_ev_keep"))
    lines = (phone.saved("events").get("list") or "").strip().splitlines()
    print("   The file holds:", *lines, sep="\n   ", flush=True)
    require(lines and all(re.fullmatch(r"\d{13} [A-Z_]+ [A-Z]+( [A-Z]{2})?", line) for line in lines), "The file holds something else")
    # What this script has done, in its order. Quick shares the address of this machine with the phone, and the list says that too.
    told = [line.split(" ", 1)[1] for line in lines]
    found = told.index("CHANGED AWAY PL") if "CHANGED AWAY PL" in told else 0
    # Before Poland was there, Quick may have carried the phone for the seconds of a try, and then the list has to tell each way back too.
    trial = told[1:found]
    require(re.fullmatch(f"(CHANGED AWAY {here};(OPEN NONE;)?CHANGED BACK DE;){{0,3}}", "".join(line + ";" for line in trial)), f"The list tells another try: {trial}")
    shown = [] if "OPEN NONE" in trial else ["OPEN NONE"]
    # After the pause the app takes the faster one of the two that are allowed. Quick shows the address again, and the list has to say it.
    end = [f"CONNECTED NONE {here}", "OPEN NONE"] if f"CONNECTED NONE {here}" in told else ["CONNECTED NONE PL"]
    require(told[:1] + told[found:] == ["CONNECTED NONE DE", "CHANGED AWAY PL", f"CHANGED HAND {here}", *shown, "CHANGED HAND PL", f"CHANGED HAND {here}", "CHANGED HAND PL",
                                        "NETWORK MOBILE", "NETWORK WIFI", "PAUSED NONE", *end], f"The list tells another day: {told}")
    phone.tap(phone.text("daily_erase"))
    phone.tap(phone.text("daily_erase"))
    phone.sees(phone.text("daily_ev_empty"))
    require(not (phone.saved("events").get("list") or "").strip(), "The list is still in the file")
    print(f"9. {len(lines)} lines were written only after a yes, and erased", flush=True)

    # 10. An app that does not stand out has no history of a VPN.
    phone.more("discreet_title")
    phone.tap(phone.text("discreet_app_calc"))
    time.sleep(2)
    require(not phone.saved("events"), "The disguised app keeps a list")
    # The connection ends during the disguise. Afterwards the next one is the first line, and nothing tells of the one before.
    phone.home()
    phone.tap(phone.text("disconnect"))
    phone.more("discreet_title")
    phone.tap(phone.text("discreet_app_default"))
    phone.shell("am", "start", "-W", "-n", f"{APP}/{MAIN}")
    phone.home()
    phone.tap(phone.text("connect"))
    phone.carrier(seconds=120)
    rows = events(phone)
    require(rows and not any(phone.text("daily_ev_changed") in row for row in rows), f"The list knows a connection from the time of the disguise: {rows}")
    print("10. The disguise leaves neither the list nor its switch, and the list begins anew", flush=True)

    # 11. A phone or a television that has lost its time starts years ago. The sums of the days outlive that.
    sums = traffic(phone)
    phone.shell("am", "force-stop", APP)
    clock(phone, time.time() - 7 * 365 * 86400)
    try:
        phone.open()
        then = traffic(phone)       # the app was ended without a word, so the last megabyte is not in its file yet
        phone.shell("am", "force-stop", APP)
    finally:
        clock(phone, time.time())
    require(all(was - 1 <= now <= was + 1 for now, was in zip(then, sums)), f"In another year the page shows other sums for today: {sums} and then {then}")
    phone.open()
    after = traffic(phone)
    require(all(now >= was for now, was in zip(after, sums)), f"A wrong clock has taken the traffic away: {sums} and then {after}")
    print(f"11. The sums are still there after a start in another year: {after}", flush=True)

    log = phone.adb("logcat", "-d")
    wrong = [line for line in log.splitlines() if remote.BROKEN.search(line) and ("proxyworkbench" in line or "libowned" in line)]
    require(not wrong, "\n".join(wrong[:20]))
    require(SECRET not in log, "The address of the page stands in the log")
    require(SECRET not in phone.adb("shell", f"grep -rl {SECRET} /data/data/{APP} 2>/dev/null", check=False), "The address of the page was saved")


def clock(phone, now):
    """Set the clock of the emulator, which has to believe it."""
    phone.shell("settings", "put", "global", "auto_time", "0")
    phone.shell("date", "-u", time.strftime("%m%d%H%M%Y.%S", time.gmtime(now)))


def traffic(phone):
    """Mobile data and everything else of today, in megabytes, as the page shows them."""
    phone.more("daily_use_title")
    pattern = re.escape(phone.text("daily_use_parts").replace(" · ", " ")).replace(r"%1\$s", "(.+?)").replace(r"%2\$s", "(.+)")
    for node in phone.nodes():
        match = re.fullmatch(pattern, node.get("text") or "")
        if match:
            return tuple(0 if "КБ" in part else int(re.match(r"\d+", part)[0]) for part in match.groups())
    sys.exit("The page with the traffic shows no sums")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("apk", type=Path)
    parser.add_argument("serial")
    parser.add_argument("--shots", type=Path, metavar="FOLDER", help="keep a picture of the pages here")
    options = parser.parse_args()
    from proxy_workbench.vpn import distribution

    with tempfile.TemporaryDirectory(prefix="pwb-daily-") as folder, files() as port:
        data = Path(folder).resolve()
        distribution.install(data, download=True)
        core = distribution.resolve(data)
        places = [Place(core, "Germany"), Place(core, "Poland", SITE), Place(core, "Quick", TRACE)]
        phone = Phone(options.serial, options.shots, port, places)
        require("1" in (phone.shell("getprop", "ro.boot.qemu"), phone.shell("getprop", "ro.kernel.qemu")), "Only for an emulator")
        phone.adb("root", check=False)          # only to read the files of the app
        phone.adb("wait-for-device")
        time.sleep(3)
        phone.adb("push", str(eyes(data)), "/data/local/tmp/eyes.jar")
        try:
            day(phone, options.apk)
        except (SystemExit, subprocess.SubprocessError, release_start.StartError):
            phone.shot("the end")
            try:
                print("--- What happened", *events(phone), sep="\n", flush=True)
            except (SystemExit, subprocess.SubprocessError) as error:
                print(error, flush=True)
            for place in places:
                print(f"--- {place.name}", *(place.old + (place.log() if place._run is not None else "")).splitlines()[-12:], sep="\n", flush=True)
            raise
        finally:
            for place in places:
                place.off()
            phone.radio("wifi", True)
            phone.adb("uninstall", APP, check=False)
    print("The day is over, and the app has told it as it was")


if __name__ == "__main__":
    main()
