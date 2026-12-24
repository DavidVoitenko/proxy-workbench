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

## About the purpose

The app opens blocked sites and checks proxies. It contains no exploits and takes nobody else's servers or accounts. Lists come from public pages. Does your server or proxy stand in such a list against your will? [We take it out of the list that we publish](docs/terms.md#your-server). Other lists on the internet can be changed only by those who keep them.

**Have you posted something here that can harm you?** Write in the same private way and give the link. You can delete the text yourself, but only the maintainer can remove a whole page.

## Как написать

- Что может сделать злоумышленник и что ему для этого нужно.
- Версия, система и шаги. Хватит вымышленного примера. Не присылайте пароли, ссылки на серверы и чужие данные.
- Пользуется ли этим уже кто-то, если вы знаете.

Проект ведёт один человек в свободное время, поэтому срок ответа не обещаем. Дайте на исправление разумное время, прежде чем публиковать. Если захотите, мы назовём вас в описании версии с исправлением. Денег за сообщения нет.

Исправления получает только последняя [версия](https://github.com/DavidVoitenko/proxy-workbench/releases/latest). Установленная программа обновляется сама, если вы это не выключили.

Бесплатный сервер или прокси принадлежит незнакомому человеку, и он видит, какие сайты вы открываете. Это [известное ограничение](docs/readme/README.ru.md#know), а не уязвимость. А вот сервер, который подменяет страницы, и программа этого не замечает, — уязвимость.

Ваш сервер или прокси попал в список против вашей воли? [Мы уберём его из списка, который публикуем](docs/terms.ru.md#your-server). Другие списки в интернете могут изменить только их хозяева.

**Написали здесь то, что может вам навредить?** Сообщите так же закрыто и дайте ссылку. Текст вы можете стереть сами, а убрать страницу целиком может только автор проекта.
