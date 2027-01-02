---
layout: guide
lang: fr
title: "Trouver des proxys gratuits qui fonctionnent"
description: "Récupérez des proxys gratuits dans des listes publiques et gardez ceux qui ouvrent le site voulu."
entrance: proxies
order: 20
---

# Trouver des proxys gratuits qui fonctionnent

[English](find-free-proxies.md)

Un proxy est l’ordinateur de quelqu’un d’autre qui transmet vos demandes. Le site voit son adresse à la place de la vôtre. Les listes publiques contiennent des milliers de proxys gratuits, mais la plupart ne fonctionnent plus. L’application les teste jusqu’à en trouver assez qui fonctionnent.

L’application commence par une liste vérifiée il y a quelques heures, puis utilise d’autres listes publiques si celle-ci n’est pas disponible. Dans les deux cas, elle teste chaque proxy une fois de plus sur votre appareil.

> **Vous voulez seulement ouvrir des sites bloqués ?** [Cliquez plutôt sur un seul bouton](connect.fr.md) : c’est plus simple et plus rapide.

Cette méthode fonctionne sur un ordinateur et [sur un téléphone Android](#sur-un-téléphone-android).

**Le bouton qu’il vous faut : Chercher**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Test** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Saisissez le site que les proxys doivent ouvrir, ou laissez le champ vide. Ne vérifiez que les sites que vous avez le droit de tester.
3. Cliquez sur **Chercher**. Le compteur affiche par exemple **Trouvés 7 / 20**. La recherche prend jusqu’à trois minutes.
4. Cliquez sur **Copier**. Les adresses qui fonctionnent sont dans le presse-papiers, une par ligne.
5. Collez l’une des adresses, ou toute la liste si votre programme accepte les listes, dans ses réglages de proxy. Ou laissez l’application passer de l’une à l’autre : [Une seule adresse pour mon programme](one-address.fr.md).

![L’application a trouvé des proxys qui fonctionnent](../assets/screenshots/open/quick-start-found.fr.webp)

## Depuis le tableau des pays

- **Dans l’application.** Ouvrez **Internet → Pays** et cliquez sur l’icône des proxys à côté d’un pays, ou sur **Proxys de ce pays** sur la page du pays. **Proxys** s’ouvre avec ce pays déjà sélectionné. Aucune recherche ne démarre automatiquement : si la liste est vide, l’application propose un bouton **Lancer la recherche**.
- **Sur le site web.** Sur la page [proxys par pays](https://proxyworkbench.com/proxies-country.fr.html), le bouton **Proxys de ce pays** d’une carte copie en un clic les adresses prêtes de ce pays, une par ligne. Cliquez sur le nom du pays pour ouvrir sa liste complète et le filtre par protocole.

## Sur un téléphone Android

1. Dans [Workbench VPN](phone-android.fr.md), touchez **Plus**, puis **Proxys gratuits**.
2. Touchez **Trouver des proxys**. Les premiers arrivent généralement en dix secondes. La recherche s’arrête à 30 proxys, après quatre minutes ou quand vous quittez la page.
3. Vous voulez un pays précis ou uniquement **HTTP** ou **SOCKS5** ? Choisissez-le au-dessus de la liste.
4. Touchez un proxy pour copier son adresse ou vous connecter avec. **Tout copier** prend toute la liste.

**À savoir.** Les proxys gratuits sont gérés par des inconnus : ne saisissez jamais de mot de passe et n’ouvrez pas le site de votre banque en les utilisant.

## Si ça n’a pas marché

- **Peu de proxys ont été trouvés, ou aucun.** Ouvrez **Plus de réglages**, videz le champ **Pays**, cochez **Toutes les sources actives** et cliquez de nouveau sur **Chercher**.
- **Ils n’ouvrent pas Telegram ou YouTube.** Dans **Plus de réglages**, choisissez ce service dans **Quel est votre besoin ?**, puis relancez la recherche.
- **Ils sont lents, ou les sites vous prennent pour un robot.** Cochez **Rapides uniquement** ou **Propres uniquement** sous **Chercher**, puis relancez la recherche. Elle prendra plus de temps.
- **« Service indisponible. »** Le site ne répond pas ou vous demande d’attendre. Vérifiez son adresse et réessayez plus tard.
- **Ils fonctionnaient il y a une heure, mais plus maintenant.** C’est normal avec les proxys gratuits. Vérifiez-les juste avant de les utiliser.
- **Vous voulez savoir pourquoi un proxy a échoué.** Choisissez **Proxys** à gauche, ouvrez **Plus de réglages** et choisissez **Échoué**.
- **L’internet à la maison ralentit pendant la recherche.** De nombreuses connexions à la fois peuvent surcharger un petit routeur. L’application ralentit quand le routeur les refuse. Attendez la fin de la recherche.
- **Les noms à gauche sont différents.** Le **Mode avancé** est activé. Cliquez dessus en haut pour revenir à la vue simple décrite ici.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
