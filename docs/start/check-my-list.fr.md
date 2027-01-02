---
layout: guide
lang: fr
title: "Vérifier ma propre liste de proxys"
description: "Collez votre liste et voyez quels proxys ouvrent le site dont vous avez besoin."
entrance: proxies
order: 21
---

# Vérifier ma propre liste de proxys

[English](check-my-list.md)

Vous avez une liste de proxys et voulez savoir lesquels ouvrent le site dont vous avez besoin.

**Le bouton qu’il vous faut : Chercher**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Sources** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Désactivez **Toutes les listes publiques**. L’application n’ajoutera alors rien depuis les listes publiques.
3. Ouvrez **Plus de réglages**. Sous **Ajouter votre propre liste**, collez vos proxys, un par ligne. Ils ressemblent à `203.0.113.5:8080` ou `socks5://203.0.113.5:1080`. Vous pouvez aussi cliquer sur **↑ Choisir un fichier TXT**.
4. Choisissez **Test** à gauche.
5. Saisissez l’adresse d’un site que vous avez le droit de vérifier.
6. Cliquez sur **Chercher**. Le compteur indique le nombre de proxys fonctionnels.
7. Cliquez sur **Copier** pour les récupérer, ou choisissez **Proxys** à gauche pour voir leur vitesse.

![La page Sources : les listes publiques regroupées, chacune avec un interrupteur](../assets/screenshots/open/sources.webp)

## Proxys qui falsifient des sites

Certains proxys gratuits affichent une copie falsifiée du site à la place du vrai, pour lire ce que vous saisissez. L’application les recherche d’elle-même : à chaque proxy qui a ouvert votre site, elle demande les certificats de deux sites connus. Un proxy qui en présente de faux passe dans **Échoué** avec la raison « Falsifie des sites web : présente un faux certificat ». Ne l’utilisez pas, même pour des sites sans mot de passe.

## Si ça n’a pas marché

- **Vos proxys demandent un identifiant et un mot de passe.** Cette liste ne les accepte pas. Utilisez [Mon propre proxy](own-proxy.fr.md) pour vous connecter par leur intermédiaire, ou [Mes proxys](../proxies/personal.md) pour en vérifier plusieurs.
- **L’application s’est arrêtée à 20.** Sur la page **Test**, ouvrez **Plus de réglages** et saisissez dans **Arrêter après avoir trouvé** le nombre de proxys de votre liste.
- **Aucun proxy n’a été trouvé.** Choisissez **Proxys** à gauche, ouvrez **Plus de réglages** et choisissez **Échoué** pour voir les raisons. Si les lignes n’indiquent pas de protocole, ouvrez **Plus de réglages** dans **Sources** et cochez **Essayer HTTP, SOCKS4 et SOCKS5 pour les adresses sans protocole**.
- **Il y a des adresses qui ne sont pas les vôtres.** L’application garde en mémoire les adresses collectées auparavant.
- **Tout n’a pas été vérifié à temps.** Cette vérification rapide s’arrête au bout de trois minutes. Pour une longue liste, utilisez le formulaire complet sous **Plus de réglages** sur la page **Test**. Le [manuel](../program/manual.en.md#check) l’explique (en anglais).
- **Les noms à gauche sont différents.** Le mode **Mode avancé** est activé. Cliquez dessus en haut pour revenir à la vue simple décrite ici.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
