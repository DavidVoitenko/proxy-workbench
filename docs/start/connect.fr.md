---
layout: guide
lang: fr
title: "Ouvrir les sites bloqués en appuyant sur un bouton"
description: "Appuyez sur Se connecter. L’application cherche une solution, gratuitement et sans compte."
entrance: open
order: 1
---

# Ouvrir les sites bloqués en appuyant sur un bouton

[English](connect.md)

C’est un VPN gratuit pour votre ordinateur. Appuyez sur un bouton et l’application cherche une solution. Vous n’avez besoin ni de compte ni de réglages.

**Le bouton qu’il vous faut : Se connecter**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Appuyez sur **Se connecter**. La première fois, l’application vous demande si elle peut essayer des serveurs gratuits. Des inconnus les gèrent et voient les sites que vous ouvrez : ils conviennent pour les sites et les vidéos, mais pas pour les mots de passe ni la banque. Choisissez **Compris, se connecter** ou **Seulement sans serveurs d’inconnus** pour vous en passer.
3. Attendez, généralement moins d’une minute.
4. Quand le message **Vous êtes connecté** ou **Activé, sans serveur** apparaît, ouvrez le site qui ne s’ouvrait pas.
5. Quand vous avez fini, appuyez sur **Se déconnecter**.

![L’application est connectée : le gros bouton rond, le pays et la vitesse](../assets/screenshots/open/connected.fr.webp)

> **À savoir.** Quand l’application se connecte avec un proxy gratuit ou sans serveur, votre fournisseur internet voit toujours les sites que vous ouvrez.

## Si ça n’a pas marché

[Trois questions, une étape](it-does-not-work.fr.md#tree)

- **« Pas encore ».** Internet fonctionne, mais ce réseau bloque toutes les solutions trouvées. Appuyez sur **Réessayer**.
- **Ça n’a rien changé.** Laissez l’application ouverte et connectez-vous à un autre Wi-Fi ou au partage de connexion d’un téléphone. Pendant une heure et demie, l’application détecte un nouveau réseau et relance seule la recherche. Rien ne se passe ? Appuyez sur **Réessayer**.
- **« Ce réseau vous demande d’abord de vous connecter ou de payer. Ouvrez un site dans le navigateur et faites-le : la recherche reprendra automatiquement. »**
- **Rien ne marche.** Réessayez plus tard ou depuis un autre réseau : les serveurs gratuits apparaissent et disparaissent. Si vous avez acheté un proxy, [utilisez-le pour vous connecter](own-proxy.fr.md).
- **Un site ne s’ouvre toujours pas.** Appuyez sur **Toutes les méthodes et réglages**, puis sur **Savoir pourquoi un site ne s’ouvre pas**, et [saisissez son adresse](site-does-not-open.fr.md).
- **Un programme ne passe pas par le VPN.** Activez [**Tout l’ordinateur**](whole-computer.fr.md).
- **Le site de votre banque ne fonctionne pas.** Appuyez sur **Se déconnecter** le temps de l’utiliser, ou [faites passer la banque en dehors du VPN](whole-computer.fr.md#seulement-certains-sites).
- **Internet ne fonctionne plus après un plantage.** Relancez l’application. [En savoir plus](it-does-not-work.fr.md#internet-ne-marche-plus-du-tout).

## Ce que vous pouvez aussi faire

- **Choisir un pays.** Appuyez sur **Pays**. Au départ, le choix est **Le plus rapide**. Une fois connecté, appuyez sur la carte avec le nom du pays.
- **Vue simple et prochaines étapes.** Le premier écran précise que les deux parties restent dans le menu et que la page de démarrage se change en bas de la fenêtre. **Vue simple** ne garde qu’un grand bouton de connexion et les messages de sécurité. Les écrans vides et les messages d’erreur affichent un seul bouton clair pour l’étape suivante.
- **Ne rien faire si un serveur ne répond plus.** Elle passe toute seule au suivant. Si aucun de vos serveurs ou proxys ne répond, elle vous demande avant d’utiliser le serveur de quelqu’un d’autre. Aucun site ne s’ouvre tant que vous n’avez pas répondu.
- **Fermer la page.** La connexion reste active. Pour vous déconnecter, rouvrez Proxy Workbench. Sur Mac, le menu près de l’horloge permet aussi de le faire.
- **Redémarrer l’ordinateur.** Cochez **Se connecter au démarrage de l’ordinateur** dans **Toutes les méthodes et réglages → Choisir les sites passant par la connexion** : l’application démarre et se connecte de nouveau. Avec **Tout l’ordinateur** activé, appuyez vous-même sur **Se connecter** : le système demande une autorisation à chaque fois.
- **Indiquer les sites qui doivent s’ouvrir.** Appuyez sur **Toutes les méthodes et réglages**, puis sur **Indiquer les sites qui doivent s’ouvrir** et **Quels sites doivent s’ouvrir ?** Saisissez-en jusqu’à huit et appuyez sur **Enregistrer**. L’application ne se connecte qu’avec une solution qui les ouvre tous.
- **Toujours cacher votre adresse.** <a id="always-hide"></a>Certaines solutions ouvrent un site sans passer par un serveur : le site voit alors votre adresse. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**, cochez **Toujours masquer mon adresse** et appuyez sur **Enregistrer**. L’application ignorera ces solutions. Les appels dans le navigateur et certains programmes peuvent tout de même contourner le VPN : activez aussi [**Tout l’ordinateur**](whole-computer.fr.md).

<a id="one-command"></a>

## Installer en une commande

Fermez d’abord Proxy Workbench. Pour lire le script avant de le lancer, exécutez uniquement la partie avant `|`.

**macOS et Linux**

```sh
curl -fsSL https://proxyworkbench.com/install.sh | sh
```

**Windows PowerShell 5.1 ou plus récent**

```powershell
irm https://proxyworkbench.com/install.ps1 | iex
```

Le script choisit la dernière version pour votre ordinateur et vérifie son SHA-256 par rapport à GitHub. Cela ne vérifie pas l’éditeur. Sur Mac, regardez dans `~/Applications` et [lisez l’avertissement du premier lancement](../program/download-warnings.md). Sous Linux, le script ajoute une entrée dans le menu et `~/.local/bin/proxy-workbench`. Sous Windows, il lance l’installateur pour votre compte.

- **Aperçu** : remplacez `| sh` par `| PW_DRY_RUN=1 sh`. Dans PowerShell, exécutez d’abord `$env:PW_DRY_RUN='1'`.
- **Choisir une version** : de la même façon, remplacez `PW_DRY_RUN` par `PW_VERSION` et `1` par un numéro comme `4.2.0`.
- **Supprimer l’application en gardant vos données** : remplacez `| sh` par `| sh -s -- --uninstall`. Dans une nouvelle fenêtre PowerShell, exécutez `$env:PW_UNINSTALL='1'` puis la commande Windows ci-dessus. Fermez cette fenêtre pour effacer le réglage. L’application rétablit d’abord les réglages du système. Si cela échoue, elle reste installée et le script indique [quoi faire](remove-the-app.fr.md).

Sous Linux et macOS, le script lance une fois la nouvelle application avant d’indiquer que tout a réussi. Si votre système ne peut pas l’exécuter, il indique la raison et la solution. La commande fonctionne toujours après une [mise à jour automatique](../program/auto-update.md) de l’application. Un fichier qui ne vient ni de ce script ni d’une de nos versions reste en place.

## Pour les utilisateurs avertis

- **Tor.** Appuyez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Tor**. Appuyez sur **Télécharger Tor** si l’application vous le propose, puis sur **Activer**. Revenez à la première page et appuyez sur **Se connecter**. Tor est lent. Votre fournisseur peut savoir que vous l’utilisez, mais pas quels sites vous ouvrez.
- **Cloudflare WARP.** Une autre solution gratuite, proposée par l’entreprise Cloudflare. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Cloudflare WARP**. Cochez **J’accepte les conditions de Cloudflare**, puis appuyez sur **Obtenir une clé**. Ensuite, appuyez de nouveau sur **Se connecter**.
- **Plus.** [Connecter votre propre serveur](i-have-a-key.fr.md) ou [partager votre internet](help-relatives.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
