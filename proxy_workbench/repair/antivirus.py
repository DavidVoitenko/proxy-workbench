"""Read installation signs only. An installed product does not prove it blocked a file."""
from __future__ import annotations

import json
from pathlib import Path
import re

from proxy_workbench.base.i18n import tr
from proxy_workbench.network.dns import system
from proxy_workbench.unblock.nodes.model import UnblockError

# Only display names leave Security Center or Uninstall registry keys.
# Do not query Win32_Product: it can repair installations.
WINDOWS = r'''
$av = try {
  @(Get-CimInstance -Namespace root\SecurityCenter2 -ClassName AntiVirusProduct -Property displayName -OperationTimeoutSec 3 |
    Select-Object -First 32 -ExpandProperty displayName)
} catch { $null }
if (-not $av) {
  $avPattern = 'defender|kaspersky|avast|avg|bitdefender|malwarebytes|eset|nod32|dr\.?\s?web|norton|mcafee|sophos|avira|защитник'
  $avKeys = @(
    'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKLM:\SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall\*',
    'HKCU:\SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall\*'
  )
  $av = try {
    @(Get-ItemProperty -Path $avKeys -ErrorAction SilentlyContinue |
      ForEach-Object { $_.DisplayName } |
      Where-Object { $_ -is [string] -and $_ -match $avPattern } |
      Select-Object -Unique -First 32)
  } catch { $null }
}
'''

_PATHS = {
    'darwin': {
        'Microsoft Defender': ('/Applications/Microsoft Defender.app',),
        'Avast': ('/Applications/Avast.app', '/Applications/Avast Security.app'),
        'AVG': ('/Applications/AVG AntiVirus.app',),
        'Bitdefender': ('/Applications/Bitdefender/Antivirus for Mac.app', '/Applications/Bitdefender Antivirus for Mac.app'),
        'Malwarebytes': ('/Applications/Malwarebytes.app',),
        'ESET': ('/Applications/ESET Cyber Security.app', '/Applications/ESET Endpoint Security.app'),
        'Sophos': ('/Applications/Sophos/Sophos Endpoint.app', '/Applications/Sophos Home.app'),
        'Kaspersky': ('/Applications/Kaspersky.app', '/Applications/Kaspersky Internet Security.app'),
        'Norton': ('/Applications/Norton 360.app', '/Applications/Norton Security.app'),
        'McAfee': ('/Applications/McAfee Endpoint Security for Mac.app', '/Applications/McAfee Total Protection.app'),
        'Avira': ('/Applications/Avira.app',),
        'Dr.Web': ('/Applications/Dr.Web Light.app', '/Applications/Dr.Web.app'),
        'ClamAV': ('/opt/homebrew/bin/clamscan', '/usr/local/bin/clamscan'),
    },
    'linux': {
        'ClamAV': ('/usr/bin/clamscan', '/usr/sbin/clamd'),
        'Microsoft Defender': ('/usr/bin/mdatp', '/opt/microsoft/mdatp/sbin/wdavdaemon'),
        'Sophos': ('/opt/sophos-spl', '/opt/sophos-av'),
        'ESET': ('/opt/eset/efs', '/opt/eset/eea'),
        'Kaspersky': ('/opt/kaspersky/kesl',),
        'Dr.Web': ('/opt/drweb.com/bin/drweb-ctl',),
    },
}
_NAMES = {
    'Microsoft Defender': r'(?:windows|microsoft) defender|защитник (?:windows|майкрософт)',
    'ESET': r'eset|nod32',
    'Dr.Web': r'dr\.?\s?web',
    **{name: name for name in ('Kaspersky', 'Avast', 'AVG', 'Bitdefender', 'Malwarebytes',
                                'Norton', 'McAfee', 'Sophos', 'Avira')},
}


def _exists(path):
    try:
        return Path(path).exists()
    except OSError:
        return False


def products(names):
    if type(names) is not list or len(names) > 32:
        return []
    return [brand for brand, pattern in _NAMES.items() if any(
        type(name) is str and len(name) <= 160 and re.search(r'\b(?:' + pattern + r')\b', name, re.I)
        for name in names)]


def detect(host, *, exists=None):
    if host.stopped():
        raise UnblockError('cancelled')
    if host.platform == 'win32':
        try:
            reply = system.powershell(host.execute, WINDOWS + '\nConvertTo-Json -InputObject @($av) -Compress', {})
            return products(json.loads(reply.out)) if not reply.code else []
        except UnblockError as error:
            if error.code == 'cancelled':
                raise
        except (ValueError, RecursionError):
            pass
        return []
    check = _exists if exists is None else exists
    return [brand for brand, paths in _PATHS.get(host.platform, {}).items() if any(check(p) for p in paths)]


def guidance(platform, brands):
    review = tr('Сверьте SHA-256 именно этого файла с суммой из официального выпуска Proxy Workbench. '
                'Если суммы нет, она отличается или в журнале нет блокировки, ничего не разрешайте. '
                'При совпадении разрешите только этот файл. Оставьте защиту включённой.',
                'Check this exact file’s SHA-256 against the official Proxy Workbench release. '
                'If the checksum is missing, differs or the log shows no block, allow nothing. '
                'If it matches, allow only this file. Keep protection on.')
    if not brands:
        review = tr('Не удалось распознать антивирус. Проверьте журнал защиты. ',
                    'No antivirus recognized. Check your protection history. ') + review
    steps = {
        'Microsoft Defender': tr('Безопасность Windows → Защита от вирусов и угроз → Журнал защиты → запись о файле → Действия → Разрешить на устройстве.',
                                 'Windows Security → Virus & threat protection → Protection history → file entry → Actions → Allow on device.'),
        'Kaspersky': tr('Безопасность → Карантин → выберите файл → Восстановить.',
                        'Security → Quarantine → select the file → Restore.'),
        'Bitdefender': tr('Защита → Антивирус → Открыть → Настройки → Управление карантином → выберите файл → Восстановить.',
                          'Protection → Antivirus → Open → Settings → Manage quarantine → select the file → Restore.'),
        'Avast': tr('Защита → Карантин → меню файла → Восстановить и добавить исключение.',
                    'Protection → Quarantine → file menu → Restore and add exception.'),
        'AVG': tr('Меню → Карантин → меню файла → Восстановить и добавить исключение.',
                  'Menu → Quarantine → file menu → Restore and add exception.'),
        'ESET': tr('Сервис → Карантин → контекстное меню файла → Восстановить.',
                   'Tools → Quarantine → right-click the file → Restore.'),
        'Malwarebytes': tr('История обнаружений → Карантин → выберите файл → Восстановить.',
                           'Detection History → Quarantined items → select the file → Restore.'),
        'Dr.Web': tr('Центр безопасности → Инструменты → Менеджер карантина → выберите файл → Восстановить.',
                     'Security Center → Tools → Quarantine Manager → select the file → Restore.'),
        'Norton': tr('Безопасность устройства → История → Карантин → выберите файл → Восстановить.',
                     'Device Security → History → Quarantine → select the file → Restore.'),
        'McAfee': tr('Моя защита → Элементы в карантине → выберите файл → Восстановить.',
                     'My Protection → Quarantined items → select the file → Restore.'),
        'Avira': tr('Безопасность → Карантин → выберите файл → Восстановить.',
                    'Security → Quarantine → select the file → Restore.'),
        'ClamAV': tr('В отчёте clamscan найдите путь и название угрозы. Попросите администратора проверить этот файл и добавить только его SHA-256 в локальный список .fp.',
                     'Find the path and detection in the clamscan report. Ask your administrator to check the file and add only its SHA-256 to the local .fp list.'),
        'Sophos': tr('Попросите администратора открыть Sophos Central → Журналы и отчёты → События и найти файл по SHA-256.',
                     'Ask your administrator to open Sophos Central → Logs & Reports → Events and check the file by SHA-256.'),
    }
    if platform != 'win32':
        steps['Microsoft Defender'] = tr('В терминале выполните mdatp threat list. Передайте администратору номер обнаружения и SHA-256 файла.',
                                         'Run mdatp threat list in Terminal. Give your administrator the detection ID and file SHA-256.')
    if platform == 'darwin':
        steps['Bitdefender'] = tr('Защита → Антивирус → Карантин → выберите файл → Восстановить.',
                                  'Protection → Antivirus → Quarantine → select the file → Restore.')
        steps['Avast'] = steps['AVG'] = tr('На главном экране откройте «Карантин» → выберите файл → Восстановить.',
                                            'On the main screen open Quarantine → select the file → Restore.')
        steps['Dr.Web'] = tr('Откройте Dr.Web → Карантин → выберите файл → Восстановить.',
                             'Open Dr.Web → Quarantine → select the file → Restore.')
    if platform == 'linux':
        steps['Kaspersky'] = tr('Попросите администратора найти файл в резервном хранилище KESL через kesl-control --get-backup-list и сверить SHA-256.',
                                'Ask your administrator to locate the file with kesl-control --get-backup-list in KESL and verify its SHA-256.')
        steps['ESET'] = tr('Попросите администратора открыть ESET PROTECT → Карантин и проверить путь и сумму файла.',
                           'Ask your administrator to open ESET PROTECT → Quarantine and check the file path and checksum.')
        steps['Dr.Web'] = tr('Проверьте карантин командой drweb-ctl quarantine и сверьте SHA-256 файла перед восстановлением.',
                             'Inspect quarantine with drweb-ctl quarantine and verify the file SHA-256 before restoring it.')
    return dict(advice=review, products=[dict(name=name, steps=steps[name]) for name in brands if name in steps])
