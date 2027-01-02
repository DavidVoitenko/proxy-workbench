---
layout: guide
lang: fr
title: "Un proxy gratuit qui fonctionne pour Telegram"
description: "Ouvrez un proxy SOCKS5 ou MTProto vérifié dans Telegram, utilisez un pont local sur votre ordinateur ou connectez-vous à un VPN."
entrance: open
order: 7.5
---

# Un proxy gratuit qui fonctionne pour Telegram

[English](free-telegram-proxy.md)

## Ouvrir un proxy dans Telegram

1. Ouvrez la page [Proxys gratuits pour Telegram](https://proxyworkbench.com/telegram-proxy.fr.html). Vérifiez l’heure du dernier test de la liste.
2. Touchez **Ouvrir dans Telegram**, puis confirmez dans l’application avec **Connecter le proxy**. Si l’application ne s’ouvre pas, essayez **Ouvrir via t.me**.
3. Pour garder des proxys de secours, choisissez plutôt **Ajouter un par un**. Chaque appui ouvre l’un des trois proxys disponibles les plus rapides. Confirmez-le dans Telegram et revenez sur la page pour le suivant. Un seul proxy est actif à la fois.

Le propriétaire du proxy peut voir votre adresse IP et l’heure de votre connexion. Telegram chiffre vos messages, ce qui empêche le propriétaire de les lire. Ne communiquez jamais votre code de connexion.

Si un proxy MTProto fait la promotion d’une chaîne, elle apparaîtra dans votre liste de discussions. Le test ne peut pas le vérifier avant la connexion à votre compte. Vous pouvez changer de proxy ou le désactiver.

## Si les messages n’arrivent plus

Dans les paramètres du proxy dans Telegram, choisissez une adresse de secours enregistrée. Vous pouvez aussi revenir sur la page, toucher **Suivant**, ouvrir la nouvelle adresse et confirmer à nouveau. Si aucun proxy ne répond, actualisez la page pour voir si une liste plus récente est disponible ou essayez le pont local présenté ci-dessous.

## Désactiver ou supprimer un proxy

Sur votre téléphone, ouvrez **Paramètres → Données et stockage → Paramètres du proxy**. Dans Telegram Desktop, ouvrez **Paramètres → Avancé → Type de connexion**.

Désactivez l’option **Utiliser un proxy** ou choisissez **Désactiver le proxy**. Pour retirer une adresse enregistrée, ouvrez son menu et choisissez **Supprimer**. Les réglages des autres applications restent inchangés.

## Comment nous vérifions la liste

Le programme sur GitHub envoie deux fois la requête initiale de Telegram via chaque proxy SOCKS5 ou MTProto, à au moins 10 secondes d’intervalle. La page affiche jusqu’à 20 adresses et, pour chacune, le plus long des deux temps de réponse. Les résultats peuvent varier sur votre réseau. La vérification s’arrête avant la connexion au compte. Elle ne teste pas les appels et ne confirme pas l’identité du serveur.

Les listes publiques proviennent de [monosans/proxy-list](https://github.com/monosans/proxy-list) ([MIT](https://github.com/monosans/proxy-list/blob/main/LICENSE)) et de [0xRadikal/Free-Telegram-Proxy](https://github.com/0xRadikal/Free-Telegram-Proxy) ([MIT](https://github.com/0xRadikal/Free-Telegram-Proxy/blob/main/LICENSE)).

## Pont local sur ordinateur (sans serveur tiers)

C’est la solution idéale pour échanger des messages sur ordinateur sans faire passer le trafic par des serveurs tiers.

1. Ouvrez Proxy Workbench et choisissez **Internet**.
2. Ouvrez **Toutes les méthodes et réglages → Solutions gratuites : sans serveur, Telegram → Telegram**.
3. Cliquez sur **Activer pour Telegram**, puis sur **Ouvrir dans Telegram**.
4. Dans Telegram, cliquez sur **Connecter le proxy** (`127.0.0.1`). Laissez Proxy Workbench ouvert pendant que vous discutez.

Le guide [Retrouver l’accès à Telegram](telegram.fr.md) détaille les étapes et explique comment désactiver le pont.

## Autres façons de trouver des proxys SOCKS5

Les tests de ces listes portent sur des pages web. Il faut encore essayer le proxy dans Telegram.

- **Sur la page des serveurs**, ouvrez [servers.fr.html](https://proxyworkbench.com/servers.fr.html#links-proxies) et copiez `proxies/socks5.txt`. Les tests sur GitHub mettent le fichier à jour toutes les 3 heures. Si GitHub est inaccessible, utilisez le lien **miroir**. Collez une adresse dans les paramètres du proxy dans Telegram.
- **Dans l’application pour ordinateur :** choisissez **Test → Plus de réglages**, sélectionnez **Page web de Telegram** sous **Quel est votre besoin ?**, puis cliquez sur **Chercher**. Cliquez sur **Copier** pour obtenir une liste d’adresses actives, ou activez **Passerelle** (`127.0.0.1:8899`) et cliquez sur **Ouvrir dans Telegram Desktop**. Consultez les guides [Trouver des proxys gratuits](find-free-proxies.fr.md) et [Une adresse pour mon programme](one-address.fr.md).
- **Sur un téléphone Android :** dans **Workbench VPN**, ouvrez **Plus → Proxys gratuits → Trouver des proxys**, filtrez par **SOCKS5**, copiez une adresse et collez-la dans les paramètres du proxy dans Telegram.

## Ce qu’il faut savoir sur les proxys gratuits pour Telegram

- **Appels vocaux et vidéo :** la vérification **Page web de Telegram** teste seulement la page web publique, pas les appels. La plupart des proxys SOCKS5 gratuits et la passerelle locale ne prennent pas en charge le protocole UDP. Pour les appels, connectez-vous en un clic et activez [**Tout l’ordinateur**](whole-computer.fr.md) (ou utilisez **Workbench VPN** sur Android avec un serveur qui accepte le protocole UDP).
- **Courte durée de vie :** les proxys gratuits cessent vite de fonctionner. Revérifiez-les juste avant usage.
- **Sécurité :** des inconnus gèrent les proxys gratuits. Proxy Workbench ne vous demande jamais votre code de connexion ni votre mot de passe Telegram ([FAQ Telegram](https://telegram.org/faq)). Telegram chiffre lui-même vos messages, comme d’habitude.
- **Vos propres proxys :** si vous avez votre propre liste SOCKS5 ou MTProto, consultez le guide [Transférer ses réglages personnels SOCKS5 et MTProto](../gateway/telegram-profile.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
