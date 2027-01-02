# Сервер Linux без экрана

VPN для всего сервера, на который вы заходите по SSH, один адрес для скриптов и подключение вместе с системой. Нужны
systemd и для полной защиты ядро от 5.12. [In English](linux-server.md).

Все команды выполняются от root, поэтому перед каждой ставьте `sudo`. Ключи каждого пользователя лежат отдельно.

## Установить

Нужен Python 3.11 или новее, а на Debian и Ubuntu ещё пакет `python3-venv`. Скачайте файл `.whl` из
[последнего выпуска](https://github.com/DavidVoitenko/proxy-workbench/releases/latest) на сервер и выполните эти команды
из папки, где лежит файл:

```sh
sudo python3 -m venv /opt/proxy-workbench
sudo /opt/proxy-workbench/bin/pip install ./proxy_workbench-*.whl
sudo ln -s /opt/proxy-workbench/bin/proxy-workbench /usr/local/bin/proxy-workbench
```

## Подключиться

```sh
sudo proxy-workbench unblock install
sudo proxy-workbench unblock add
sudo proxy-workbench unblock up --device --kill-switch --try-minutes 5
```

`add` ждёт ваш ключ, адрес подписки или строки прокси. Вставьте их и нажмите Ctrl+D.

`--device` ведёт через VPN весь сервер. `--kill-switch` оставляет его без сети, пока ни один сервер VPN не отвечает.
`--try-minutes 5` нужен для первого раза: через пять минут всё вернётся само, что бы ни случилось с вашим терминалом.
Без него подключение живёт, пока открыт терминал. Для постоянной работы есть служба, о ней ниже.

## Ваш вход по SSH остаётся

При `--kill-switch` мимо VPN не выходит ничего, а ответы вашего SSH идут именно так. Поэтому приложение находит порт
SSH и оставляет его открытым. Об этом оно скажет:

```text
Вход на этот компьютер остаётся открытым: порт 22. Его ответы идут мимо VPN.
```

- Проходят только ответы с этого порта. Соединение, которое начинает сам сервер, не выйдет и с этого порта.
- Ваш адрес не важен. Можно вернуться из другой сети.
- Вы вошли по SSH, а порт найти не удалось? Тогда ничего не включится. Назовите порт: `--open-port 22`.
- На сервере есть сайт или другая служба для интернета? Назовите и её порт: `--open-port 443`. Только TCP и только
  программа самого сервера: сайт в контейнере Docker станет недоступен.
- Вы заходите через другой VPN, например WireGuard или Tailscale? Его собственные пакеты не вышли бы, поэтому приложение
  откажется включать `--device`. Войдите по SSH напрямую. Служба ниже не видит, как вы будете заходить потом.
- Та же защита на странице оставляет те же порты. Они названы в разделе **Что происходило**.
- На macOS и Windows так оставить порт нельзя. Там при входе из интернета приложение откажется включать `--device`.

## Подключаться вместе с системой

`unblock service` печатает службу systemd с параметрами, которые вы проверили. Сама команда ничего не меняет.

```sh
sudo proxy-workbench unblock service --device --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
sudo systemctl daemon-reload
sudo systemctl enable --now proxy-workbench-vpn.service
```

Порт SSH записан в службе, потому что SSH может запуститься позже VPN.

> **Чего эта защита не закрывает.** Она действует, пока служба работает. Между включением сервера и подключением, а
> также пока служба перезапускается после сбоя, сеть работает напрямую.

Пока служба работает, не запускайте второй `up`: он возьмёт то же подключение, и с его концом закончится и служба.
Вернуть её: `sudo systemctl restart proxy-workbench-vpn.service`.

Состояние: `sudo proxy-workbench unblock status`. Причина отказа: `journalctl -u proxy-workbench-vpn.service -e`.
Выключить: `sudo systemctl disable --now proxy-workbench-vpn.service`.

## Один адрес для скриптов

Без `--device` на сервере ничего не меняется. `up` даёт адрес для программ и печатает его (ставьте `sudo`, если ключи
добавлены от root; без `sudo` установите Mihomo и добавьте ключи от обычного пользователя):

```sh
sudo proxy-workbench unblock up
curl --proxy http://127.0.0.1:ПОРТ https://example.com
```

Это HTTP и SOCKS5 на одном порту, и порт между запусками не меняется. `--change-every 10` берёт следующий сервер
каждые десять минут (от `0.05` до `1440` минут; нельзя вместе с `--node`, `--chain` и защитой через Tor). Нужен другой
адрес для каждого соединения? Возьмите [ротирующий шлюз](../gateway/exit-rotation.ru.md).

## Дать подключение другим своим устройствам

```sh
sudo proxy-workbench unblock up --listen 7890 --password-file /root/vpn-password
```

На устройствах той же сети укажите адрес сервера, порт 7890, имя `workbench` и свой пароль. Пароль — от 12 до 255
латинских букв, цифр и знаков без пробелов; в команде его не пишут. Пускают только частные адреса. Пароль идёт по сети
без шифрования, поэтому в чужой сети так не делайте.

То же в контейнере: [Docker](../automation/docker.ru.md#vpn-для-дома).

## Арендованный сервер как свой VPN

Приложение настроит арендованный сервер с вашего компьютера: [Свой сервер](../start/own-server.ru.md). Нужен ключ SSH, пароль
сервера приложение не спрашивает. `proxy-workbench unblock server key` создаст ключ и напечатает строку для формы заказа
и команду для консоли хостинга.

## Команда до десяти человек

Запустите отдельный командный сервер с одним общим адресом IPv4, до десяти человек и до трёх устройств на каждого. Пока вы не передадите `--confirm`, порт не открывается. Выполняйте команды от того же пользователя, которому принадлежит `/srv/pwb-team`, и заранее установите Mihomo в эту папку данных.

```sh
T="sudo /opt/proxy-workbench/bin/python -m proxy_workbench.unblock.servers.team --data /srv/pwb-team"
sudo install -d -m 700 /srv/pwb-team
sudo proxy-workbench unblock --data /srv/pwb-team install

$T add alice phone --mb 5000 --days 30 --mbit 25
$T add alice laptop --mb 10000 --days 30 --mbit 50
$T limits alice phone --mb 8000 --days 60
$T list

# Сначала проверка без открытия порта, затем запуск.
# --port принимает значения от 1024 до 65535 (по умолчанию 8443).
$T serve --address 203.0.113.10 --port 8443 --cover www.samsung.com
$T serve --address 203.0.113.10 --port 8443 --cover www.samsung.com --confirm
```

`$T serve ... --confirm` остаётся открытым в терминале, пока сервер работает. Во втором терминале (или пока работает служба `systemd` ниже) создайте личные приглашения (сохраняются с правами `0600` в `/srv/pwb-team/team/<имя>.<устройство>.txt`, существующий файл не перезаписывается), привяжите при необходимости ID подписок и гостевых ключей API и отзывайте все доступы ушедшего сотрудника одним шагом:

```sh
$T invite alice phone
$T bind alice grt_0123456789abcdef01234567
$T leave alice
$T leave alice --confirm
$T stop
```

`leave --confirm` отзывает все устройства этого человека на сервере, удаляет его личные файлы приглашений, отзывает привязанные подписки `vpn-grants` и гостевые ключи `team-access` и показывает списки `closed` и `failed`. В `left` стоит файл приглашения, который не получилось удалить. Ссылка в нём уже не работает, удалите его сами. Трафик выходит только по IPv4, чтобы у всей команды был один внешний адрес.

Чтобы запускать сервер как службу `systemd`, напечатайте файл службы и проверьте его перед сохранением:

```sh
$T service --address 203.0.113.10 --port 8443 --cover www.samsung.com | sudo tee /etc/systemd/system/proxy-workbench-team.service
sudo systemctl daemon-reload
sudo systemctl enable --now proxy-workbench-team.service
```

## Вход рабочим аккаунтом (OIDC) для HTTP API

Готовый пример защиты HTTP API через `oauth2-proxy` и `Caddy` лежит в `examples/team-oidc/`: [compose.oidc.yml](../../examples/team-oidc/compose.oidc.yml), [Caddyfile](../../examples/team-oidc/Caddyfile) и [.env.example](../../examples/team-oidc/.env.example).

Скопируйте `examples/team-oidc/.env.example` в `examples/team-oidc/.env`, укажите свой домен, параметры провайдера OIDC и случайные секреты, затем запустите или остановите стек:

```sh
docker compose -f examples/team-oidc/compose.oidc.yml up -d
docker compose -f examples/team-oidc/compose.oidc.yml down
```

Контейнер API находится во внутренней сети Docker без открытых портов. После отключения рабочего аккаунта у провайдера доступ закрывается при следующей проверке `OIDC_COOKIE_REFRESH` (по умолчанию раз в 15 минут). Этот пример относится только к HTTP API; для туннелей VPN используйте `leave --confirm` выше или свою сеть Headscale/Tailscale ([выбор собственного узла Tailscale](../gateway/tailnet-exit.md)).

Не получилось? Спросите ИИ или напишите проекту в [Telegram](https://t.me/david1799) или на [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
