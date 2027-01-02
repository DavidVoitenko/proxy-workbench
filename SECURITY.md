# Security / Безопасность

**Found a weakness? Please report it [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.** The page needs a GitHub account and is seen only by you and the maintainer. Does it not open? Write to the maintainer on Telegram: [@david1799](https://t.me/david1799).

**Нашли уязвимость? Сообщите о ней [закрыто](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), а не в открытом issue.** Нужен аккаунт GitHub, сообщение увидите только вы и автор проекта. Страница не открывается? Напишите автору в Telegram: [@david1799](https://t.me/david1799).

## What to write

- What an attacker can do, and what he needs for it.
- The version, the system and the steps. A made-up example is enough. Do not send passwords, links to servers or data of other people.
- Whether somebody uses it already, if you know.

One person maintains the project in his free time, so there is no promised time for an answer. Please give a fix a reasonable time before you publish. If you wish, you are named in the text of the version that brings the fix. There is no money for reports.

## Which versions get fixes

Only the newest [release](https://github.com/DavidVoitenko/proxy-workbench/releases/latest). The installed app updates itself unless you have turned that off.

## What belongs here

- The app shows or sends an address, a password, a key or a visited site to somebody who must not have it.
- Traffic goes past the VPN although the app says that it does not.
- A web page or another device controls the app without permission.
- An update, a list or a part from the network is accepted although it was changed on the way.
- The app gets more rights on the system than it needs.

A free server or proxy belongs to a stranger who can see which sites you open. That is [a known limit](README.md#know), not a weakness of the app. A server that forges pages and is not noticed by the app does belong here.

## <a id="check"></a>How we check

Nobody independent has examined the program yet. What follows is done by the project itself, and it does not replace such a review. We look for specialists and for somebody who pays them.

| What | How often | Last result |
| --- | --- | --- |
| [Damaged and hostile input](tests/fuzz) for 37 readers: server links, subscriptions, WireGuard files, files from another computer, kits for a trip, invitations, signed spare notes, check bundles, phone server lists, proxy lists, answers of DNS servers, routers and STUN, connections to the local ports | a second for each in every change, 100 minutes every night | 2 January 2027: 156 million inputs without a finding on the 32 readers of that run. Five more readers were added afterwards (address changes, phone server lists, door invitations, spare notes, check bundles), checked locally and queued for the next nightly run. The runs before it had found nine mistakes, and all nine are repaired. In eight of them the program stopped with an unclear error instead of a clear refusal, and one kind of list could bring more addresses than allowed. None of them gave anybody access |
| CodeQL reads the whole code in Python, JavaScript, Java, Go and the workflows | after every merge and every night | 2 January 2027: it named 110 places, 92 of them as serious. All 92 were read. Six got a repair, five of them because an unusual text could keep the program or our tools busy for long. The others are no weakness, and [the reason stands beside each](packaging/code_findings.json) |
| The VPN of the whole computer on real Linux, macOS and Windows: what goes past it, what happens when a part of it is killed, whether the settings come back | every night | [list of runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/native-checks.yml) |
| The tests of the program may not open a connection to the outside. An attempt fails the test | every change | [list of runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml) |
| Everything that is published is built on GitHub from the public code, and [anybody can repeat it](docs/development/repeat-build.md) | every release | with the release |

Every mistake that is found gets a test, so that it does not come back.

## About the purpose

The app opens blocked sites and checks proxies. It contains no exploits and takes nobody else's servers or accounts. Lists come from public pages. Does your server or proxy stand in such a list against your will? [We take it out of the list that we publish](docs/terms.md#your-server). Other lists on the internet can be changed only by those who keep them.

**Have you posted something here that can harm you?** Write in the same private way and give the link. You can delete the text yourself, but only the maintainer can remove a whole page.

## Как написать

- Что может сделать злоумышленник и что ему для этого нужно.
- Версия, система и шаги. Хватит вымышленного примера. Не присылайте пароли, ссылки на серверы и чужие данные.
- Пользуется ли этим уже кто-то, если вы знаете.

Проект ведёт один человек в свободное время, поэтому срок ответа не обещаем. Дайте на исправление разумное время, прежде чем публиковать. Если захотите, мы назовём вас в описании версии с исправлением. Денег за сообщения нет.

## <a id="check-ru"></a>Как мы проверяем

Независимые специалисты программу ещё не проверяли. Всё, что ниже, проект делает сам, и такую проверку это не заменяет. Мы ищем специалистов и того, кто оплатит их работу.

| Что | Как часто | Последний результат |
| --- | --- | --- |
| [Испорченные и враждебные данные](tests/fuzz) для 37 мест, где программа читает чужое: ссылки на серверы, подписки, файлы WireGuard, файлы с другого компьютера, наборы в дорогу, приглашения, подписанные заметки запасных мест, наборы проверок, списки серверов с телефона, списки прокси, ответы DNS, роутера и STUN, соединения с локальными портами | по секунде на каждое при любом изменении, 100 минут каждую ночь | 2 января 2027 года: 156 млн вариантов без ошибок на 32 местах того прогона. Позже добавлены ещё пять мест (смена адреса, список с телефона, приглашение к порту, заметка запасного места, набор проверок); они проверены локально и ждут следующего ночного прогона. До этого такие же проверки нашли девять ошибок, все девять исправлены. В восьми программа останавливалась с непонятной ошибкой вместо ясного отказа, а один вид списков мог принести больше адресов, чем разрешено. Доступа ни одна из них не давала |
| CodeQL читает весь код на Python, JavaScript, Java, Go и сценарии сборки | после каждого слияния и каждую ночь | 2 января 2027 года: названо 110 мест, 92 из них серьёзные. Прочитаны все 92. Шесть исправлены, пять из них потому, что необычный текст мог надолго занять программу или наши инструменты. Остальные не опасны, и [рядом с каждым записана причина](packaging/code_findings.json) |
| VPN всего компьютера на настоящих Linux, macOS и Windows: что идёт мимо него, что будет, если убить одну из его частей, возвращаются ли настройки | каждую ночь | [список запусков](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/native-checks.yml) |
| Тестам программы нельзя открывать соединение наружу. Попытка — это проваленный тест | при каждом изменении | [список запусков](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml) |
| Всё, что публикуется, собрано на GitHub из открытого кода, и [сборку может повторить любой](docs/development/repeat-build.ru.md) | каждая версия | вместе с версией |

На каждую найденную ошибку пишется тест, чтобы она не вернулась.

Исправления получает только последняя [версия](https://github.com/DavidVoitenko/proxy-workbench/releases/latest). Установленная программа обновляется сама, если вы это не выключили.

Бесплатный сервер или прокси принадлежит незнакомому человеку, и он видит, какие сайты вы открываете. Это [известное ограничение](docs/readme/README.ru.md#know), а не уязвимость. А вот сервер, который подменяет страницы, и программа этого не замечает, — уязвимость.

Ваш сервер или прокси попал в список против вашей воли? [Мы уберём его из списка, который публикуем](docs/terms.ru.md#your-server). Другие списки в интернете могут изменить только их хозяева.

**Написали здесь то, что может вам навредить?** Сообщите так же закрыто и дайте ссылку. Текст вы можете стереть сами, а убрать страницу целиком может только автор проекта.
