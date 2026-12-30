# TLS settings for private subscription sharing

`proxy_workbench.vpn.sharing.share_tls.load_settings()` validates the owner's
environment and builds a server TLS context. Loading the settings does
not open a socket, change routing, modify system trust or grant access.
With all settings unset or empty it returns `None`. A partial or
invalid configuration raises `VpnError('invalid_share_settings')` without
including the supplied values or filenames.

| Environment variable | Required value |
| --- | --- |
| `PROXY_WORKBENCH_SHARE_HOST` | One canonical RFC 1918 IPv4 address, for example `192.168.40.2`. Hostnames, wildcard binds, loopback and public addresses are refused. |
| `PROXY_WORKBENCH_SHARE_CLIENTS` | One canonical IPv4 CIDR within the host's /24. Prefixes /24 through /32 are accepted. Use a /32 such as `192.168.40.3/32` for one client. |
| `PROXY_WORKBENCH_SHARE_CHECK_CLIENTS` | Optional. Up to eight more networks from which a phone may open the check page, for example `10.20.0.0/16,100.64.0.0/10`. Private ranges and `100.64.0.0/10` may have any size, public ones no more than a /16. An error here disables HTTPS sharing until corrected. |
| `PROXY_WORKBENCH_SHARE_PORT` | Decimal TCP port from 1024 through 65535. |
| `PROXY_WORKBENCH_SHARE_CERT` | Absolute local path to a PEM server certificate, leaf first, followed by any intermediate certificates. |
| `PROXY_WORKBENCH_SHARE_KEY` | Absolute local path to the matching unencrypted PEM key, owned by the account running Workbench. Use mode `0600` on macOS and Linux or the [Windows permissions below](#windows-setup). |

Use a certificate with the exact host address as an **IP address** in
the subject alternative names. A common name or DNS name containing the
same text is insufficient. Every supplied certificate must be within its
validity interval. The leaf must be a server certificate. The client must
verify the server against an issuer it trusts. The loader never installs
a certificate authority or disables verification.

Both input files must be single-link regular files of at most 256 KiB,
outside symbolic links. Group or other users must have no write permission.
On macOS and Linux the loader uses POSIX file ownership and passes the
checked descriptors to OpenSSL through `/dev/fd`. Workbench creates no
private-key copies. TLS 1.2 is the minimum version.

The caller uses `settings.host`, `settings.port` and `settings.origin`
(`https://<IPv4>:<port>`). Apply `settings.allows(peer_ip)` to the actual
socket peer. The subnet filter cannot establish the client's identity.
Subscription authorization and revocation checks still apply.

`settings.context()` rechecks file identity, permissions and certificate
dates before returning the previously loaded context. Reload the settings
after replacing either file. A context already handed to a server keeps its
original certificate, so an active server must be restarted to use a new pair.

The [router subscription](../gateway/router-profile.md#serve-one-router-over-https) uses
these same settings and requires an additional exact router address. It has
a separate private URL and cannot share an already occupied listener port.

## Windows setup

Use Python 3.13 or newer and start Workbench as your regular user, without
elevation. The same five settings apply. For example, set
`PROXY_WORKBENCH_SHARE_CERT` to `C:\Private TLS\server.pem` and
`PROXY_WORKBENCH_SHARE_KEY` to `C:\Private TLS\server-key.pem` in the
environment of the process that launches Workbench.

1. Keep both files on a fixed local drive with Windows file permissions,
   such as NTFS. Avoid network drives, UNC paths, junctions, reparse
   points and alternate data streams.
2. Check **Properties → Security → Advanced** on **each file**. The owner
   must be the user running Workbench. Inheritance must be disabled and
   the permissions list must have just one explicit **Allow** entry for
   that user, with **Read** or **Full control**. A shared or inherited
   grant makes the file ineligible. Workbench never changes permissions.
3. Restart Workbench after preparing the files. During TLS loading Workbench
   holds both files against writes and renames and keeps their parent names
   fixed. It rechecks the owner, access list, file identity and contents
   when a caller requests the context again.

**Настройка в Windows.** Запускайте Workbench без повышения прав с Python
3.13 или новее. Укажите полные пути к сертификату и ключу на локальном
несъёмном диске с поддержкой прав доступа, например NTFS. Для каждого
файла откройте **Свойства → Безопасность → Дополнительно**. Владельцем
должен быть пользователь, запускающий Workbench. Наследование отключено,
в списке прав есть только одна явная запись для этого пользователя
с разрешением на чтение или полным доступом. Workbench проверяет права
и содержимое обоих файлов при каждом запросе контекста и сам права
не меняет. После замены файлов перезапустите Workbench.

## Check HTTPS access from a phone

On minimal Linux systems the TLS loader can use `/proc/self/fd` when
`/dev/fd` is missing. The certificate and key must still pass the same
ownership and permission checks. If neither directory is available,
Workbench cannot open the secure listener.

Set the five variables above and enable `PROXY_WORKBENCH_VPN_PREVIEW=1`.
Open **Sources → VPN setup → Phone connectivity check** and select
**Create check link**. Review the confirmation before the listener opens.
A saved personal proxy or active subscription is not required.

1. Scan the QR on a phone permitted by the client range, or use **Copy
   check link** and send it privately. Use a phone that already trusts the
   server certificate. The ticket is in the URL fragment. It is not part
   of the initial HTTP request. The browser removes it from the visible URL.
2. On the phone, verify the sender and select **Check connection**.
   The browser posts the ticket to the same server and returns a one-time
   challenge. The owner sees confirmation and the elapsed time between
   those requests, including browser processing. No profile is issued.
3. If the recipient cannot connect, check the device's access to the
   configured private address and the certificate. No reply is inconclusive.
   It cannot distinguish an unopened link from a network failure.
4. Use **Revoke link** to cancel. A replacement cancels the previous link.
   The initial ticket lasts up to five minutes. The second step has at most
   20 seconds within that window. The listener closes automatically after
   completion or expiry unless a separate device invitation still needs it.

Keep the link private. Anyone in the permitted address range with the
complete link can confirm it once. Confirmation does not identify a person,
verify a VPN exit, measure internet speed or test other addresses. Sleep,
network changes and closing the application invalidate pending links.
The recipient never supplies a server address. The owner status response
contains no ticket, challenge, peer address or subscription credentials.

### Check up to three ports on the same server

For a single check, leave `PROXY_WORKBENCH_SHARE_CHECK_PORTS` unset.
To offer the separate **Check all ports** action, set it before starting
Workbench. For example, with `PROXY_WORKBENCH_SHARE_PORT=8443`, use
`PROXY_WORKBENCH_SHARE_CHECK_PORTS=8444,8445`. Supply one or two distinct
decimal ports from 1024 through 65535, without spaces, leading zeros or
the primary port. An invalid list disables HTTPS sharing until corrected.

If you set `PROXY_WORKBENCH_SHARE_CHECK_CLIENTS`, the desktop asks for consent
for those networks with every new link. A phone from them opens only the check
page, never a subscription.

1. Choose **Check all ports** and review the numbers. **Create check link**
   still uses just the primary port. Workbench must bind every listed port
   on the configured private IPv4 address before it issues the new QR code.
   If a port is busy, leave the other service alone and choose a different
   unused port in the settings. Restart Workbench after editing settings.
2. Open the link on the phone and review the ports before selecting
   **Check all listed ports**. Each port has its own link and QR code. If
   the page does not open, scan the code for the next port: it is the same
   check. When the main port refuses the connection or stays silent for about
   a second, the page goes on through another port and returns the report
   there. The desktop then says that the main port was not confirmed. The
   additional ports use the same certificate and serve only the check page.
3. Read the result beside each port on the desktop. For a single check, the phone
   waits up to five seconds for each additional reply in parallel. A missing reply
   remains unconfirmed, even if other ports worked. Check network access,
   browser restrictions and certificate trust. The overall time includes
   waiting for those replies. If a report never arrives, that attempt
   expires without a conclusion.

When a report arrives with a missing reply, Desktop distinguishes two cases.

- **Request received. Reply unconfirmed.** The extra listener accepted
  the check and issued a proof. The final report did not return it.
  Check whether the browser stopped waiting for the reply.
- **No valid request received before the report.** The extra listener
  did not accept a check in time. Check the selected port, certificate
  and local network permissions.

Neither message proves that a port is blocked. Sending the same report
again preserves the original observation.

**Latest report** counts confirmed ports in the final check, including the
main port. For example, two of three means the browser confirmed HTTPS on
the main port and one extra port. Read the rows to identify which one.
Desktop checks these results and the elapsed time against the last entry
in the history before displaying the total or offering the file.

#### Repeat on one link and save a local report

**Check all ports** authorizes up to three checks on the same list. The
phone defaults to one. Under **Number of checks · IPv4**, select **2**
or **3** before tapping **Check all listed ports**. Keep the tab visible.
Only one private IPv4 address is configured. This check cannot measure IPv6.

For repeated checks, the phone contacts each extra port in the displayed
order, allowing one second per reply. It sends each round to the primary
port before starting the next. Each round uses fresh proofs. The link
is spent once and the entire series shares the original 12 seconds.
If a middle reply is lost, check Desktop before requesting another link.
Only the final report supports the delivery retry and reload steps below.

The phone shows the last result. Desktop lists all started attempts on
this link. Times include browser handling and waiting for replies.
**Without report** counts started rounds for which no report arrived.
A link that expires unused has zero starts. A missing report adds nothing
to the confirmed, unconfirmed reply or missing request counts for any port.
Sending the same final report again never increments those counts.

After completion, expiry or cancellation, select **Save check history (JSON)**
in Desktop. In the file, each attempt's results follow the port order.
A null result list means no report. The IP family comes from the first
accepted request and stays unknown if no request arrived. The file omits
addresses, links, identifiers, phone labels and credentials. Save it before
creating another link, changing networks, locking the vault or closing
Workbench. These actions clear the session history. Downloaded files remain.

#### Compare two links

To compare results, choose **Check all ports** again and open the new
link on the phone. Once Desktop accepts the second report, each row shows
whether confirmation returned, was lost or stayed the same. If a reply
was missing twice, you can also see whether the server received a request
on just one attempt. A received request alone never confirms a reply.

Desktop compares the final reports from two consecutive completed links
with the same ports in the same order. It keeps only the previous port numbers and outcomes
in memory, without the phone address, link, ticket or referring page.
For a meaningful comparison use the same phone. Workbench cannot tell
whether the same device opened both links. An unfinished check replaced
before its report, expiry without a report, revocation, a primary-only
check, a change in ports or order, sleep, a network change or locking
the vault resets the comparison.

A family member can tap the link in a private message and open it in a
browser. Opening the page alone leaves the link unused. Once the server
accepts the first request after confirmation, Desktop hides the QR and
copy button on the next status refresh. You can still revoke the check
while waiting for the report.

#### Compare saved HTTPS checks

After a restart, open **Sources → VPN setup → Compare saved HTTPS checks**.
This section works even when HTTPS sharing is off. Choose how to save each
finished, expired or cancelled check **before** creating the next link.

- **Save check history (JSON)** keeps the original format. These files
  stay in the browser. Origin and order are unverified. Desktop counts
  identical histories only once, regardless of file name.
- **Save with local receipt (JSON)** asks for confirmation. Desktop checks
  the displayed report against its own current session. It adds a receipt
  number and HMAC-SHA-256 verification data to `https-checks.json`.
  Downloading it again gives the same receipt. An imported file cannot
  be issued a receipt. A receipt can document an unused link or a missing
  report without confirming any port.

1. Choose **Add check history** once per file, oldest first. Add up to
   12 UTF-8 files of up to 8 KiB each. Compare files with receipts and
   plain files in separate lists. Port numbers and order must match.
   Started sessions must have matching IP families.
2. With receipts, check the latest number and any gaps. Desktop verifies
   the order of **receipt issuance**. Checks saved without receipts are
   outside this sequence. A failed download can leave a gap. A duplicate
   receipt counts once. Two separately issued receipts count twice even
   if the results match. Reversed order, an incompatible file, an unknown
   issuer or a failed integrity check clears the list.
3. Review the attempts and port totals. A confirmed reply followed by
   **Request received. Reply unconfirmed.** counts as one lost confirmation.
   A confirmed reply on the next attempt counts as one restoration.
   A change between two unconfirmed outcomes counts as neither. An attempt
   without a report gives no verdict for any port. Missing reports, unused
   or revoked links and gaps between receipts interrupt the comparison.
4. **Save comparison (JSON)** checks receipts again and downloads
   `https-comparison.json`. The summary includes the order, measurements,
   changes and port totals. It cannot be added as another check. Keep the
   originals. **Clear inputs and results** or closing the section clears
   the working list. Downloaded files remain.

The browser sends only receipts and checksums of the validated report
fields to the local Desktop for verification. The private
`vpn-reach/history.sqlite3` in the data folder holds a random verification
secret, a counter and keyed server fingerprints for the last 64 receipts.
It stores no reports, addresses, tokens, links or device identifiers.
Use the same owner and data folder. Sharing can be off. When enabled, the
configured HTTPS origin must match. Older receipts outside the window
cannot be compared. A missing or unreadable local record, another owner
or an unrecognizable receipt leaves the origin unverified. Protect the
local record. Anyone who controls it can replace or roll back the evidence.

Use the same phone for a meaningful comparison. A receipt cannot prove
the phone’s identity, the time of a check, the physical server behind an
address or current connectivity. Comparison never contacts the checked
ports, grants access or changes routes or settings.

#### Repeat a check after an interruption

Keep the original tab open. The phone has up to 12 seconds from the first
tap on **Check all listed ports**, including the port checks. The countdown
shows the time left on the phone when a report is ready to send. The
server may close the check earlier. Returning from another app never
starts a new check or restarts the countdown.

While waiting for a multi-port check, Desktop hides the QR and copy
button if a status request fails. It retries the status request up to
twice, two seconds apart, after a temporary failure. You can still revoke
the link while it retries. If the status remains unavailable, use
**Refresh status** before creating another link. Refreshing only asks
Workbench for the existing result.

| What you see on the phone | What to do |
| --- | --- |
| **Send report** | The checks finished in the background. Return to the same tab and tap once to send the saved results. |
| **Send report again** | The connection failed, the server returned a temporary error, you switched apps during delivery, or the phone waited four seconds for a reply. Reconnect from the same address and tap to resend. Desktop may already have the result. |
| **Report delivery is unknown** | Check the desktop result with the owner. If desktop is still waiting, it has no accepted report yet. |
| **The report was not sent** | The phone never submitted a report. Request a fresh link. |
| **No confirmation** beside an extra port | The owner received a partial report. The phone shows whether the request failed, the five-second wait elapsed or the reply could not be verified. No single observation proves the port is blocked. |

While the report is pending, only the phone shows the local reasons for
missing replies. Desktop lists the ports without a verdict until the report
arrives. An expired attempt without a report gives no result for any port.

If the tab reloads after the port checks finish, wait for **Report restored**,
then tap **Send report** or **Send report again**. A reload does not submit
the report, contact the additional ports or restart the 12 seconds. Use
the original tab and phone address. Opening a new tab, going back or
reloading before the report is ready cannot recover it. If the page no
longer offers to send the report, check the desktop result with the owner.

The browser keeps an AES-GCM encrypted copy and an authentication tag in
the current history entry. It saves no ticket, original link or clear key
there. On reload, the primary server checks a digest and tag against the
original exchange, ordered ports, address and deadline. The phone uses
the returned key in memory. Reload recovery needs Web Crypto and the
Navigation API to bind the copy to this tab. If the browser cannot protect
the copy, keep the page open and retry there. The server discards the recovery
keys on acknowledgement, cancellation, replacement or expiry.

After the series ends, to test the ports again, have the owner select **Check all ports** and confirm the numbers.
Open the new link or scan the new QR, review the list and tap **Check all
listed ports**. This also works in the previous tab. A new link cancels the
old exchange. Record older results before starting a third check.

A retry sends the same report from the same address, through any of the listed ports.
It never reuses the ticket or repeats the port checks. Desktop may already
show the result if only the reply was lost. A retry preserves every port
result and the original elapsed time. After accepting the report, Workbench
can close the extra listeners. It keeps the primary listener available for
recovery until the phone acknowledges the reply or the original reply
window ends. Revoking or replacing the link stops recovery.

The phone must already have access to the private address from an allowed
client address. A link cannot make the server reachable over the public
internet. Even three confirmations only show HTTPS access from that
browser. They do not prove a VPN profile connected. The check never
changes the server address or selects another exit.

Only the primary origin receives the ticket and challenge. The browser
sends the check ID to each extra listener and returns each one-time proof
to the primary listener. The browser cannot supply a destination to
Workbench. Revoking or replacing the link cancels the previous exchange.
A network change or sleep cancels pending checks and closes the temporary
listeners. Reopen VPN setup and confirm a fresh link after the change.

#### Android WebView check

In ReDroid 13, two Android WebView 125 windows displayed Desktop and the
recipient page. The test decoded the QR directly from the Desktop window.
With an untrusted certificate on the third port, Desktop showed **No valid
request received before the report.** When the server received the request
but its reply was lost, Desktop showed **Request received. Reply unconfirmed.**

After the server accepted a report and its reply was lost, reloading the page
and resending kept one report with its original elapsed time. Revoking the
link before the first tap prevented the open page from starting a check.
A separate three-round check confirmed all three ports in every report.

The browser and HTTPS server ran on two isolated private IPv4 subnets
inside one virtual machine. In the sixth check, the server accepted a
partial report but returned HTTP 503. Desktop also received HTTP 503 on
its next status request. Opening the same link in another WebView could
not start a second check. The original tab resent the report once.
Desktop recovered automatically and showed one report, two confirmed
ports out of three and the original elapsed time.

### Проверка нескольких портов с телефона

Чтобы проверить два или три входа одного сервера, перед запуском укажите
один или два дополнительных порта. Например, для основного порта
`8443` задайте `PROXY_WORKBENCH_SHARE_CHECK_PORTS=8444,8445`. Допустимы
разные номера от 1024 до 65535 без пробелов, начальных нулей и повторения
основного порта. Неверный список отключает раздачу по HTTPS до исправления.

В разделе **Источники → Настройки VPN → Проверка связи с телефона**
нажмите **Проверить все порты** и сверьте номера. Обычная кнопка
**Создать ссылку для проверки** использует только основной порт.
Workbench выдаст QR для всех входов, только если сможет занять все порты
на настроенном адресе. При ошибке проверьте сертификат и выберите свободные
порты в настройках. После исправления перезапустите Workbench.

На телефоне откройте ссылку и нажмите **Проверить все указанные порты**.
У каждого порта своя ссылка и свой QR-код. Если страница не открылась,
отсканируйте код для следующего порта: проверка та же. Когда основной порт
не отвечает, страница продолжает через другой и возвращает результат там же.
На компьютере видно, что основной порт подтвердить не удалось. У всех входов
один сертификат, дополнительные порты открывают только страницу проверки. На компьютере сверьте результат
каждого входа. При одной проверке телефон ждёт ответы параллельно до пяти секунд.
Отсутствие ответа не доказывает блокировку. При смене сети или переходе в сон
проверка отменяется. Откройте настройки VPN заново и создайте новую ссылку.

Если в полученном отчёте нет подтверждения для порта, Desktop показывает,
успел ли сервер принять запрос. Если запрос получен, проверьте, дождался ли
браузер ответа. Если корректный запрос не поступил, проверьте номер порта,
сертификат и доступ браузера к локальной сети. Повторная отправка отчёта
сохраняет исходный результат.

Строка **Последний отчёт** показывает число подтверждённых портов
в последней проверке с учётом основного. Например, «2 из 3» означает,
что браузер подтвердил связь по HTTPS через основной и один дополнительный
порт. В списке видно, через какой именно. Перед показом итога и сохранением
файла Desktop сверяет результаты и время с последней записью в истории.

#### Повторы по одной ссылке и сохранение отчёта

Кнопка **Проверить все порты** разрешает до трёх проверок одного списка.
По умолчанию телефон выполняет одну. Для серии в поле **Число проверок ·
IPv4** выберите **2** или **3**, затем нажмите **Проверить все указанные
порты**. Держите вкладку открытой. Сервер слушает один частный адрес IPv4.
Доступность IPv6 определить нельзя.

В серии телефон проверяет дополнительные порты по порядку. На ответ
каждого даётся секунда. Перед следующей попыткой телефон отправляет
отчёт на основной порт. У каждой попытки свои одноразовые подтверждения.
На всю серию действует исходный срок в 12 секунд. Если связь оборвалась
в середине серии, сверьте итоги в Desktop. Повторная отправка и
восстановление после перезагрузки доступны только для последнего отчёта.

На телефоне виден итог последней попытки. В Desktop видны все начатые
попытки по этой ссылке. Время включает работу браузера и ожидание ответов.
В **Без отчёта** входят начатые попытки, по которым ещё нет результата.
Если ссылку не использовали, число попыток равно нулю. Без отчёта
счётчики по портам не меняются. Повторная отправка уже принятого отчёта
тоже не меняет счётчики.

После завершения, отмены или истечения срока нажмите **Сохранить историю
проверок (JSON)**. Результаты в каждой попытке идут в порядке портов.
Значение `null` вместо списка означает отсутствие отчёта. Сервер определяет
семейство IP по первому принятому запросу. Без него семейство неизвестно.
В файле нет адресов, ссылок, идентификаторов, меток телефонов и секретов.
Создание новой ссылки, смена сети, блокировка хранилища или закрытие
Workbench очищают историю. Скачанные файлы остаются на компьютере.

#### Сравнение сохранённых проверок HTTPS

До создания следующей ссылки выберите способ сохранения. Кнопка
**Сохранить историю проверок (JSON)** даёт файл прежнего формата. Для проверки
происхождения нажмите **Сохранить с локальной квитанцией (JSON)**
и подтвердите запись. Desktop сверит результат с текущей проверкой
и добавит в `https-checks.json` номер и данные проверки HMAC-SHA-256.
Повторная выгрузка даёт ту же квитанцию. Выдать её для загруженного
файла нельзя. Квитанция об отмене, истечении срока или отсутствии
отчёта сама по себе не подтверждает доступность порта.

1. После перезапуска откройте **Источники → Настройка VPN → Сравнить
   сохранённые проверки HTTPS**. Раздачу по HTTPS можно оставить
   выключенной. Добавляйте файлы UTF-8 по одному, от старых к новым,
   до 12 файлов по 8 КиБ. Порты и их порядок должны совпадать, для
   начатых проверок должно совпадать семейство IP.
2. Файлы без квитанций сравнивайте отдельно. Они обрабатываются
   в браузере, порядок задаёте вы, происхождение не проверяется.
   Одинаковые результаты учитываются один раз.
3. Для файлов с квитанциями сверьте номера с последним выданным.
   Это **порядок выдачи квитанций**. Проверки без квитанций в него
   не входят. При сбое скачивания возможен пропуск. Копии одной
   квитанции учитываются один раз, разные квитанции с одинаковыми
   результатами учитываются отдельно. При обратном порядке, несовместимости,
   неизвестном источнике или изменении отчёта список очищается.
4. Потеря и восстановление подтверждения считаются только между
   соседними результатами. Пропущенная квитанция, отсутствие отчёта,
   неиспользованная или отозванная ссылка прерывают сравнение.
   **Сохранить сравнение (JSON)** повторно сверяет квитанции и скачивает
   `https-comparison.json`. Сохраните исходники для следующей сверки.

Для сверки браузер передаёт локальному Desktop только квитанции и
контрольные суммы полей отчёта. В закрытой базе `vpn-reach/history.sqlite3`
в папке данных остаются случайный секрет, счётчик и защищённые отпечатки
сервера для последних 64 квитанций. В ней нет отчётов, адресов, токенов,
ссылок и идентификаторов устройств. Нужны тот же владелец и та же папка
данных. При включённой раздаче должен совпадать и адрес сервера HTTPS
с основным портом. Более старые квитанции сравнить нельзя. Потеря базы
лишает возможности проверить источник. Тот, кто может менять базу,
может подменить её или восстановить прежнюю версию.

Используйте один телефон. Квитанция не удостоверяет устройство, время,
физический сервер за адресом или текущую доступность. Сравнение не
обращается к проверенным портам, не выдаёт доступ и не меняет настройки
или маршруты.

#### Сравнение двух ссылок

Для сравнения снова нажмите **Проверить все порты** и откройте новую
ссылку на телефоне. После второго отчёта Desktop покажет по каждому порту,
где связь снова подтверждена, где подтверждение пропало и где результат
не изменился. Если оба раза ответ не подтверждён, можно увидеть, дошёл
ли запрос только в одной из проверок. Сам факт получения запроса
не подтверждает доставку ответа.

Сравниваются последние отчёты двух завершённых подряд проверок по разным
ссылкам с одинаковыми портами в том же порядке. От прошлой проверки
в памяти остаются только номера портов и результаты, без адреса телефона, ссылки, билета и адреса
страницы перехода. Для сравнения используйте один телефон. Workbench
не определяет, открыты ли обе ссылки на одном устройстве.

Сравнение сбрасывается при отзыве ссылки, замене или истечении срока
ссылки до получения отчёта, проверке только основного порта и изменении
списка или порядка портов. Смена сети, переход в сон и блокировка
хранилища тоже сбрасывают сравнение.

Родственник может открыть ссылку из личного сообщения в браузере.
Само открытие страницы не расходует ссылку. Когда сервер примет первый
запрос после нажатия кнопки, при следующем обновлении статуса в Desktop
исчезнут QR-код и кнопка копирования. Пока ожидаете отчёт, проверку ещё
можно отменить.

Если при проверке нескольких портов Desktop не смог обновить статус,
QR-код и кнопка копирования исчезнут. При временном сбое Desktop повторит
запрос статуса до двух раз с интервалом в две секунды. В это время ссылку
можно отозвать. Если статус по-прежнему недоступен, перед созданием новой
ссылки нажмите **Обновить состояние**. Кнопка запрашивает у Workbench
имеющийся результат без повторной проверки портов.

Если при отправке отчёта связь прервалась или сервер вернул временную
ошибку, оставьте вкладку открытой.
Когда связь восстановится, нажмите **Отправить отчёт ещё раз** в той же
вкладке. С первого нажатия **Проверить все указанные порты** есть до
12 секунд, включая саму проверку. Срок на сервере может закончиться
раньше. Если время вышло, сверьте результат на компьютере перед запросом
новой ссылки.

Если вкладка перезагрузилась после завершения проверки портов, дождитесь
сообщения **Отчёт восстановлен**. Нажмите **Отправить отчёт** или
**Отправить отчёт ещё раз**. При перезагрузке браузер не отправляет отчёт,
не обращается к дополнительным портам и не запускает отсчёт заново.
Используйте ту же вкладку с прежнего адреса. В новой вкладке, при возврате
кнопкой «Назад» или перезагрузке до готовности отчёта восстановить его
не удастся.

В текущей записи истории браузера остаются зашифрованный отчёт и код
проверки подлинности. Исходная ссылка, одноразовый билет и ключ в открытом
виде там не сохраняются. Основной сервер сверяет сессию, порядок портов,
адрес телефона и срок. Браузер использует полученный ключ только в памяти.
Для защиты копии и привязки к вкладке нужны Web Crypto и Navigation API.
Если браузер их не поддерживает, повторите отправку без перезагрузки.
Сервер удаляет ключи при подтверждении доставки, отмене, замене ссылки
или истечении срока.

Телефон повторяет отправку того же отчёта с прежнего адреса на основной
порт. Ссылка и дополнительные порты повторно не используются. Если
потерялся только ответ, на компьютере уже виден результат. Повтор
сохраняет показания по каждому порту и исходное время проверки. После
приёма отчёта Workbench может закрыть дополнительные порты. Основной порт
остаётся доступным для повтора до подтверждения приёма ответа телефоном
или окончания исходного срока. Отзыв или замена ссылки отменяет повтор.

С телефона уже должен быть доступен частный адрес сервера, а адрес
телефона должен входить в разрешённый диапазон. Ссылка не открывает
доступ из интернета. Даже три подтверждения показывают только доступность
HTTPS из этого браузера. Подключение профиля VPN проверяйте отдельно.
Проверка не меняет адрес сервера и не переключает выход.

#### Проверка в Android WebView

В ReDroid 13 интерфейс Desktop и страницу получателя открыли в двух окнах
Android WebView 125. QR считали прямо с экрана Desktop. При недоверенном
сертификате третьего порта результат в Desktop соответствовал сообщению
**До получения отчёта корректный запрос не поступил.** При потере ответа
после приёма запроса — **Запрос получен. Доставка ответа не подтверждена.**

Когда сервер принял отчёт, но ответ потерялся, страницу перезагрузили и
отправили отчёт повторно. В Desktop остался один отчёт с исходным временем.
Если ссылку отзывали до первого нажатия, с открытой страницы уже нельзя
было начать проверку. В отдельной серии из трёх попыток все три порта
ответили каждый раз.

Браузер и сервер HTTPS работали в двух изолированных частных подсетях
IPv4 внутри одной виртуальной машины. При проверке по шестой ссылке
сервер принял частичный отчёт и вернул HTTP 503. При следующем запросе
статуса Desktop тоже получил HTTP 503. Запустить проверку по той же
ссылке в другом окне WebView не удалось. Из исходной вкладки повторили
отправку отчёта. Desktop автоматически обновил статус и показал один
отчёт с двумя подтверждёнными портами из трёх и исходным временем.

## Invite one device

Start the optional desktop preview with the five environment variables
above. Use a fresh data folder for the beta. The listener remains off until
you confirm **Invite a device via HTTPS** in **Sources → VPN setup**. Only
the configured address and client range are eligible. No management API
is exposed on that port. With no valid certificate or an occupied port the
request fails instead of falling back to plain HTTP.

Choose the profile format, personal HTTPS exits and lifetime. Plain HTTP
and SOCKS exits are refused for phone invitations. The certificate on
the subscription listener protects the download only. Use separate
invitations for separate devices and keep each URL private. The owner can specify a
traffic budget for one access. It only covers a local metered Workbench
listener bound to this grant. A downloaded client configuration can be
used outside Workbench, where that budget does not apply. Explicitly
including credentials gives the recipient readable proxy login data.

Show or print the one-time QR code. Treat the invitation and any printed
copies as sensitive. The recipient must already trust the certificate issuer.
The invitation expires at the earlier of ten minutes and the subscription's
end. The browser removes the invitation fragment from the address bar and
waits for confirmation. Activation consumes the invitation once. Opening another
invitation in the same tab clears the old page and requires a fresh
activation click. This does not revoke the previous subscription. The recipient
can check the profile, then copy the URL or open a compatible app.
The activated URL is accepted only through the HTTPS listener. The
private address range and possession of a URL cannot identify a physical
device. Revoke a copied or lost URL in VPN setup.

### Change what a device receives

Open **Sources → Device subscription updates** after activation.
For sing-box, Clash and Base64, choose a fixed subset of the original
exits or let Workbench select the best few from comparable local results.
The device keeps its own URL and deadline. Refresh in the client and
select **Refresh devices** on the desktop to see the last server response.
See [update settings and conditional replies](vpn-subscription.md#refresh-an-activated-device).

В разделе **Источники → Настройки VPN** выберите проверенные личные
HTTPS-прокси. Создайте отдельное приглашение для каждого устройства.
На телефоне отсканируйте QR, активируйте приглашение и добавьте адрес
как удалённую подписку. Затем откройте **Источники → Обновления подписок
устройств** и сверьте последние восемь знаков кода устройства. Нажмите
**Изменить подписку**. Укажите состав, число выходов и интервал от 1 до
24 часов. Если число меньше количества отмеченных выходов, сервер при
каждом запросе выберет лучшие по сопоставимым проверкам. Для маршрутов
по странам можно изменить только интервал.

Сохраните изменения и обновите подписку в клиенте. Кнопка **Обновить
устройства** покажет время последнего ответа сервера. Код `304` означает,
что содержимое осталось прежним. При `503` проверьте настройки отбора
и повторите запрос через минуту. Клиент сам решает, когда запрашивать
обновление. Снятая отметка исключает выход из будущих профилей и
сохраняет исходное разрешение. Для отзыва ссылки используйте настройки
VPN. Отзыв не удалит уже скачанный профиль.

### Print a setup guide for a family member

1. Choose the profile format and subscription lifetime before issuing the
   invitation. Next to the QR code, choose **Guide language** (English or
   Russian) and **Recipient device** (Android or iPhone / iPad). These
   choices stay in the current form. They leave the application language
   and the grant unchanged.
2. Select **Print invitation**. Use a private printer or choose **Save as PDF**
   in the system print dialog. Disable browser headers and footers if they
   include identifying details. Send the document privately to the intended
   recipient. Anyone with a copy and access to the permitted network could
   claim the invitation first.
3. Keep Workbench open while the recipient follows the printed steps.
   The sheet gives an estimated activation deadline and, when available,
   the original subscription expiry. Both use UTC. The QR lifetime runs
   from issue. Printing another copy never extends it or grants a second use.
   The server enforces the actual deadline and any earlier revocation.

The browser builds the guide locally with the existing QR encoder. It places
the invitation in the QR code only. The print frame is removed after printing.
Closing the invitation, leaving the panel or reaching the local deadline clears
the on-screen invitation and any remaining print frame. Printed copies, PDFs,
clipboard contents and print queues remain outside Workbench's control.

**Closing the form or print dialog does not revoke access.** If the document
is lost or the wrong person activates it, revoke the grant in **Sources →
VPN setup**. Ask the recipient to remove the saved profile and delete or
destroy the document. Change any exposed provider credentials. Revocation
blocks future downloads but cannot erase a configuration already imported.

### Open a subscription on the recipient device

1. Choose the correct platform and client, or leave **Match the profile**
   selected. Tap **Activate invitation**.
2. Tap **Check subscription**. The page downloads the whole profile once
   over private HTTPS, up to 1 MiB. It checks the address, status, format
   header, exact length and every byte against the version at activation.
   Keep the page open. **Forget URL now** cancels the check and clears
   the link. A failed or repeated check disables copying, opening and
   the optional Mihomo download until verification succeeds.
3. For a matching profile, tap **Open in Clash** on Android or Linux,
   **Open in sing-box** on Android or iOS, or [**Open in Hiddify** on Android](../phone/hiddify-android.md)
   for Base64 links with **Hiddify · Android** selected. Check the app named in the
   device prompt before accepting. If the client requests confirmation,
   review the remote profile before importing it.

**Linux with Clash Verge Rev.** Start the trusted client first and finish
its initial setup. Keep System Proxy and TUN off while checking the import.
If prompted about the service, **Continue with Sidecar** is enough for this
check. Keep TLS certificate verification enabled in both apps.

Choose **Device → Linux** explicitly before activation. After checking the
subscription and clicking **Open in Clash**, verify that Firefox names
**Clash Verge** as the handler for `clash://` before choosing **Open Link**.
Cancel if it offers an unexpected app. Other formats on Linux use
**Copy subscription URL** after verification.

In **Profiles**, look for **Proxy Workbench**. The Linux link supplies this
name because the client can otherwise display the secret part of the URL
as the profile title. The app still saves the private URL. After the owner
changes the selection, click **Refresh** on that profile and check the count
in **Proxies → Personal**. Revocation blocks further downloads. Remove
the cached profile separately.

На Linux сначала откройте Clash Verge Rev. На странице приглашения выберите
**Устройство → Linux**, затем **Активировать приглашение**, **Проверить
подписку** и **Открыть в Clash**. В запросе браузера проверьте название
приложения. В **Profiles** найдите **Proxy Workbench**. После изменения
состава владельцем нажмите **Refresh** на этой карточке и сверьте число
выходов в **Proxies → Personal**. Включать системный прокси или TUN для
проверки импорта не нужно. После отзыва удалите сохранённый профиль.

If the download was interrupted, try **Check subscription** again within
the original minute. Use a current browser with Web Crypto. For a profile
over 1 MiB or a changed revision, ask the owner to revoke this access and
issue a new invitation with the intended selection. The app receives the URL
and downloads its own copy. Later updates may differ. The check cannot
confirm client compatibility, receipt, import or VPN connectivity.

Activation supplies a private HMAC-SHA-256 value for each available file
through the claim response. Recovery returns the same values. The browser
compares the response ETag and computes the HMAC over the format and raw
bytes with the device token. It discards the profile after checking. The
page never prints the validators or saves them in browser storage. The
separately confirmed Mihomo file has its own check before saving.

The page uses the [Clash Meta for Android import scheme](https://github.com/MetaCubeX/ClashMetaForAndroid/blob/main/README.md)
for Clash YAML and the [sing-box remote profile scheme](https://sing-box.sagernet.org/en/docs/clients/general/)
for sing-box JSON. A failed check disables handoff. A different selected
client, an unsupported platform and plain proxy links stay manual. For
Base64 lists, only an explicit **Hiddify · Android** choice on Android enables
the [Hiddify import link](https://hiddify.com/app/URL-Scheme/).
If the browser blocks the handoff, use **Copy subscription URL** only with a
trusted client that accepts this format.

The page constructs the app request only during the button press. It does
not embed the URL in HTML, send it to a web intermediary, print it, or add a
browser history entry. The operating system chooses the handler. A registered
app receives the subscription URL and may retain it. Workbench cannot verify
the handler's identity or erase browser or system diagnostics. The page
forgets the link after one minute, on leaving, or on **Forget URL now**.
Existing clipboard and app copies remain.

### Check the connection after activation

**Owner in Desktop, after 3.2.0.** While VPN setup stays open,
**Check activation** keeps an unsaved device name and a draft number
of minutes for the same grant, even when a profile update refreshes
the list. A saved name change elsewhere replaces the old draft. A
renewal or expiry change resets the minutes. Revocation removes both
fields. A draft never grants access or saves a change. Use **Save name**
or **Change lifetime** separately. Direct destinations and approvals
must be entered again if the list refreshes. Closing or reloading the
panel clears drafts.

Select the imported profile, connect and return to the invitation page.
Within one minute of activation, tap **Check connection** each time you
want a fresh report. The page posts the activated subscription token in
a same-origin HTTPS request to `/invite/status`. It must come from the
address used for activation. The server checks the token, active grant
and deadline without requesting another profile or probing a destination.
Leaving the page or choosing **Forget URL now** clears the report and link.
Your answers about the app and page load stay on this page.

The owner can select **Refresh** in **VPN setup** to see the same report
under the device code while the grant is active.

- **Profile delivery.** The last successful server response outside the
  page check distinguishes a file sent from HTTP 304, which has no file.
  A request can come from any holder of the URL. Confirm receipt and
  import in the client.
- **Access.** Check link expiry, local port state and remaining bytes
  where available. A paused or exhausted port and an active download
  link can coexist.
- **Route use.** Only verified traffic on the local gateway bound to this
  grant counts. The session must have started after activation. Starts in
  the same second are ambiguous. Missing records, failed transfers alone
  and unfinished requests cannot confirm use. The meter cannot identify
  the phone or verify its VPN exit. Direct connections from downloaded
  profiles bypass the local port.

Refresh the owner panel to check activation or revoke the grant. After
sleep, a vault lock or a network interruption, issue a fresh invitation.
Revocation cannot erase a downloaded file or credentials copied from it.
The optional listener is separate from the [local subscription](vpn-subscription.md).

Something does not work? Ask an AI or write to the project on [Telegram](https://t.me/david1799) or [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
