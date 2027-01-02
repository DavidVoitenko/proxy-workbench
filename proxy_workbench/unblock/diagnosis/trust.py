"""Interpret existing observations without contacting a site or changing trust."""
from __future__ import annotations

from urllib.parse import urlencode

from proxy_workbench.base.i18n import tr
from ..nodes import model


def measurements(host):
    try:
        name = model.host(host).rstrip('.')
    except model.UnblockError:
        return None
    suffix = name.rsplit('.', 1)[-1]
    if ('.' not in name or ':' in name or '_' in name or not suffix or not suffix[0].isalpha()
            or suffix in {'local', 'localdomain', 'internal', 'private', 'intranet', 'localhost',
                          'lan', 'home', 'corp', 'onion', 'arpa', 'invalid', 'test', 'example'}):
        return None
    return 'https://explorer.ooni.org/search?' + urlencode(dict(test_name='web_connectivity', domain=name))


def certificate_issue(outcomes, *, local=False, replaced=False):
    """Count independent destinations, not retries to the same host."""
    if 'mismatch' in outcomes:
        return 'mismatch'
    if 'untrusted' in outcomes:
        if local:
            return 'local_trust'
        return 'replacement' if replaced or outcomes.count('untrusted') >= 2 else 'untrusted'
    if 'expired' in outcomes:
        return 'clock' if outcomes.count('expired') >= 2 and 'ok' not in outcomes else 'dates'
    return None


def certificate_advice(issue):
    tips = {
        'clock': (
            'Сразу несколько сертификатов не подходят по дате. Проверьте дату, время и часовой пояс устройства. Включите автоматическую установку времени и повторите проверку.',
            'Several certificates failed the date check. Check the device date, time and time zone. Set the time automatically and try again.'),
        'dates': (
            'Срок сертификата истёк или ещё не начался. Сверьте часы. Если время верное, сообщите владельцу сайта и дождитесь исправления.',
            'The certificate has expired or is not valid yet. Check your clock. If it is correct, tell the site owner and wait for a fix.'),
        'local_trust': (
            'Сертификат принят только на этом устройстве. Возможна проверка трафика в рабочей сети или антивирусом. Уточните у администратора, кто выдал сертификат. До подтверждения не вводите пароли.',
            'Only local trust accepted the certificate. A work network or antivirus may inspect traffic. Confirm the issuer with your administrator before entering passwords.'),
        'mismatch': (
            'Сертификат выдан для другого адреса. Возможна подмена или ошибка сайта. Закройте страницу, проверьте адрес и попробуйте в доверенной сети.',
            'The certificate is for another address. The site may be misconfigured or someone may be impersonating it. Close the page, check the address and try a trusted network.'),
        'replacement': (
            'Есть признаки подмены сертификатов. Не вводите данные, не добавляйте сертификат и не пропускайте предупреждение. Повторите проверку в доверенной сети.',
            'Certificates may have been replaced. Do not enter information, install a certificate or bypass the warning. Try again on a trusted network.'),
        'untrusted': (
            'Не удалось проверить, кто выдал сертификат. Это не доказывает подмену. Не пропускайте предупреждение. Уточните причину у владельца сайта.',
            'The issuer could not be verified. This alone cannot confirm interception. Keep the warning in place and contact the site owner.'),
    }
    return tr(*tips[issue])


def site_issue(report):
    found = next((item for item in report.evidence
                  if item.probe.removeprefix('redirect_') in ('site', 'site_real_address', 'site_other_address', 'site_repeat')
                  and item.stage == 'tls' and item.outcome in ('expired', 'untrusted', 'mismatch')), None)
    if not found or report.code not in ('unknown', 'tls_intercepted', 'block_page') and 'tls_intercepted' not in report.also:
        return None
    failed, place = found.outcome, 'redirect_' if found.probe.startswith('redirect_') else ''    # The site it leads to.
    others = {item.target: 'ok' if item.outcome in ('ok', 'nxdomain', 'no_data') else item.outcome
              for item in report.evidence if item.probe in ('doh', 'redirect_doh')}
    return certificate_issue([failed, *others.values()], local=report.saw(place + 'system_trust', 'ok'),
                             replaced=report.code == 'tls_intercepted' and report.confidence == 'high')


def desktop_report(report, advice=()):
    """Desktop service view of a diagnosis report: adds certificate help and click-only OONI link."""
    shown = dict(report.public(), advice=[item.public() for item in advice])
    if issue := site_issue(report):
        shown['certificate'] = dict(issue=issue, advice=certificate_advice(issue))
        shown['evidence'].append(dict(probe='certificate_help', stage='tls', outcome=issue,
                                      target='', detail=shown['certificate']['advice']))
        if report.code == 'unknown' and issue in ('clock', 'dates', 'mismatch'):
            shown['advice'] = []
    if report.code != 'ok' and (url := measurements(report.redirect or report.host)):
        shown['ooni_url'] = url
        shown['evidence'].append(dict(probe='OONI', stage='link', outcome='', target='', detail=url))
    return shown
