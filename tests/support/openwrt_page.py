"""Uses the page of the router package in a real browser and takes pictures of it: `openwrt_page.py ADDRESS FOLDER`.

openwrt_start.py starts it in the network of the phone, with the VPN on and an own server in use.
"""
from pathlib import Path
import sys

from playwright.sync_api import expect, sync_playwright

LINK = 'trojan://test@203.0.113.10:443?sni=vpn.example.com#Spare%20DE'


def log_in(page, address):
    """A new router has no password. The button works only after the scripts of the page have started."""
    page.goto(address + '/cgi-bin/luci/admin/services/proxy-workbench', wait_until='networkidle')
    page.locator('input[name="luci_password"], #luci_password').first.wait_for()
    page.get_by_role('button').last.click()
    expect(page.get_by_role('heading', name='Proxy Workbench VPN')).to_be_visible(timeout=30000)


def main(address, folder):
    problems = []
    with sync_playwright() as play:
        browser = play.chromium.launch(channel='chrome', args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 1200, 'height': 900})

        def picture(name):
            page.screenshot(path=folder / f'{name}.png', full_page=True)
            wide = page.evaluate('document.documentElement.scrollWidth - window.innerWidth')
            if wide > 0:
                problems.append(f'{name}: {wide} points wider than the window')

        log_in(page, address)
        # Not earlier: LuCI itself asks for settings before the login and complains.
        page.on('pageerror', lambda error: problems.append(str(error)))
        expect(page.get_by_role('button', name='Disconnect')).to_be_visible()
        expect(page.get_by_text('203.0.113.10:443').first).to_be_visible()
        picture('computer')

        television = page.get_by_role('combobox', name='living-room-tv')
        television.select_option('direct')
        hint = page.get_by_text('sites see your home address', exact=False)
        expect(hint).to_be_visible(timeout=20000)
        expect(page.get_by_role('combobox', name='living-room-tv')).to_have_value('direct')
        page.get_by_role('combobox', name='living-room-tv').select_option('vpn')
        expect(hint).to_be_hidden(timeout=20000)

        link = page.locator('textarea')
        link.fill('https://example.org/')
        page.get_by_role('button', name='Check', exact=True).click()
        expect(page.get_by_text('This is not a link of a VPN server', exact=False).first).to_be_visible(timeout=20000)
        link.fill(LINK)
        page.get_by_role('button', name='Check', exact=True).click()
        use = page.get_by_role('button', name='Use this server')
        expect(use).to_be_visible(timeout=90000)
        expect(page.get_by_text('Netherlands (NL)').last).to_be_visible()
        picture('checked')
        use.click()
        expect(use).to_be_hidden(timeout=30000)
        expect(link).to_have_value('')
        expect(page.get_by_text('Spare DE').first).to_be_visible(timeout=30000)
        row = page.locator('.tr', has_text='Status').first
        expect(row).to_contain_text('Connected', timeout=120000)
        if 'test@' in page.content():
            problems.append('the link is still on the page')
        browser.close()

        browser = play.chromium.launch(channel='chrome', args=['--no-sandbox'])
        page = browser.new_page(viewport={'width': 390, 'height': 844}, locale='ru-RU')
        log_in(page, address)
        page.on('pageerror', lambda error: problems.append(str(error)))
        expect(page.get_by_role('button', name='Отключить')).to_be_visible(timeout=30000)
        expect(page.get_by_text('Устройства дома')).to_be_visible()
        picture('phone-ru')
        browser.close()
    print('The page works in a browser.' if not problems else '\n'.join(problems))
    return bool(problems)


if __name__ == '__main__':
    sys.exit(main(sys.argv[1], Path(sys.argv[2])))
