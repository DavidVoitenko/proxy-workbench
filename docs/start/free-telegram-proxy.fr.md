---
layout: guide
lang: fr
title: "Proxy gratuit qui fonctionne pour Telegram"
description: "Faites fonctionner Telegram avec un pont local sans serveurs d’inconnus, des proxys SOCKS5 gratuits vérifiés toutes les 3 heures, ou le VPN en un bouton."
entrance: open
order: 7.5
---

# Proxy gratuit qui fonctionne pour Telegram

[English](free-telegram-proxy.md)

Vous avez trois solutions dans Proxy Workbench : un pont local sur ordinateur sans serveur tiers, des proxys SOCKS5 gratuits vérifiés depuis la [page des serveurs](https://proxyworkbench.com/servers.fr.html#links-proxies) ou l’application, ou le VPN complet en un bouton.

**Le bouton qu’il vous faut : Activer pour Telegram**

## 1. Pont local sur ordinateur (sans serveur tiers)

Idéal pour les messages sur un ordinateur sans faire passer votre trafic par des inconnus :

1. Ouvrez Proxy Workbench et choisissez **Internet**.
2. Ouvrez **Toutes les méthodes et réglages → Solutions gratuites : sans serveur, Telegram → Telegram**.
3. Cliquez sur **Activer pour Telegram**, puis sur **Ouvrir dans Telegram**.
4. Dans Telegram, cliquez sur **Connect Proxy** (`127.0.0.1`). Laissez Proxy Workbench ouvert pendant que vous discutez.

Étapes complètes et comment le désactiver plus tard : [Retrouver Telegram](telegram.fr.md).

## 2. Proxys SOCKS5 gratuits vérifiés

- **Depuis la page en direct :** ouvrez [servers.fr.html](https://proxyworkbench.com/servers.fr.html#links-proxies) et copiez `proxies/socks5.txt` (mis à jour toutes les 3 heures par les vérifications GitHub ; utilisez le lien **miroir** si GitHub ne s’ouvre pas). Collez une adresse dans les réglages proxy de Telegram.
- **Dans l’application ordinateur :** choisissez **Test → Plus de réglages**, sélectionnez **Page web de Telegram** sous **Quel usage du proxy ?**, puis cliquez sur **Chercher**. Cliquez sur **Copier** pour obtenir une liste d’adresses actives, ou activez **Passerelle** (`127.0.0.1:8899`) et cliquez sur **Ouvrir dans Telegram Desktop**. Voyez [Trouver des proxys gratuits](find-free-proxies.fr.md) et [Une adresse pour mon programme](one-address.fr.md).
- **Sur un téléphone Android :** dans **Workbench VPN**, ouvrez **Plus → Proxys gratuits → Trouver des proxys**, filtrez par **SOCKS5**, copiez une adresse et collez-la dans les réglages proxy de Telegram.

## En toute honnêteté sur les proxys gratuits pour Telegram

- **Appels vocaux et vidéo :** la vérification **Page web de Telegram** teste seulement la page web publique, pas les appels. La plupart des proxys SOCKS5 gratuits et la passerelle locale ne transportent pas UDP. Pour les appels, connectez-vous en un clic et activez [**Tout l’ordinateur**](whole-computer.fr.md) (ou utilisez **Workbench VPN** sur Android avec un serveur qui accepte UDP).
- **Courte durée de vie :** les proxys gratuits cessent vite de fonctionner. Revérifiez-les juste avant usage.
- **Sécurité :** des inconnus gèrent les proxys gratuits. Proxy Workbench ne vous demande jamais votre code de connexion ni votre mot de passe Telegram ([FAQ Telegram](https://telegram.org/faq)). Telegram chiffre lui-même vos messages, comme d’habitude.
- **Vos propres proxys :** si vous avez votre propre liste SOCKS5 ou MTProto, voyez [Transférer ses réglages personnels SOCKS5 et MTProto](../gateway/telegram-profile.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
