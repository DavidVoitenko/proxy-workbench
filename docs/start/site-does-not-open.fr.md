---
layout: guide
lang: fr
title: "Un site ou une messagerie ne s’ouvre pas"
description: "Saisissez l’adresse pour comprendre le problème et trouver un bouton qui peut aider."
entrance: both
order: 2
---

# Un site ou une messagerie ne s’ouvre pas

[English](site-does-not-open.md)

Saisissez l’adresse. L’application cherche ce qui bloque le site et propose un bouton qui peut aider.

**Le bouton qu’il vous faut : Savoir pourquoi un site ne s’ouvre pas**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download). Sur un téléphone Android, ouvrez [Workbench VPN](phone-android.fr.md), touchez **Plus**, puis **Un site ne s’ouvre pas ?**. Saisissez le site et touchez **Vérifier** : l’application vous indique quoi faire.
2. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Savoir pourquoi un site ne s’ouvre pas**.
3. Saisissez l’adresse du site, par exemple `example.org`. Pour une messagerie, saisissez l’adresse de son site : `whatsapp.com`, `signal.org` ou `discord.com`. Telegram a [son propre bouton](telegram.fr.md).
4. Appuyez sur **Chercher la cause**. Après un court instant, l’application explique le problème en termes simples, par exemple **Votre réseau bloque ce site**.
5. Appuyez sur le gros bouton vert qui apparaît dessous, par exemple **Ouvrir par un serveur**.
6. Rechargez la page du site.

<img src="../assets/screenshots/open/why-result.webp" alt="La raison pour laquelle un site ne s’ouvre pas et un bouton vert qui peut aider" width="440">

## Les boutons que vous pouvez voir

- **Ouvrir par un serveur.** Le site est bloqué sur ce réseau. L’application se connecte et l’ouvre.
- **Ouvrir un site sans serveur**, sous **Autres solutions**. L’application cherche gratuitement un moyen de contourner le blocage, sans serveur intermédiaire. Le site voit alors votre adresse.
- **Changer d’adresse IP**, ou **Solutions sans serveur personnel** si vous n’avez pas votre propre serveur. Le réseau fonctionne. C’est le site lui-même qui refuse votre adresse ; une autre peut aider.

**À savoir.** Pour vérifier un site, l’application le consulte depuis votre ordinateur. Votre réseau voit cette demande comme une visite ordinaire.

## Si ça n’a pas marché

- **« Le site s’ouvre d’ici ».** Votre réseau ne le bloque pas. Rechargez la page ou désactivez les extensions du navigateur.
- **Le site s’ouvre, mais pas la messagerie.** Elle utilise aussi d’autres adresses. Appuyez sur [**Se connecter**](connect.fr.md).
- **« C’est une supposition ».** Certains tests n’ont pas reçu de réponse. Attendez une minute, puis appuyez de nouveau sur **Chercher la cause**.
- **Seuls quelques sites s’ouvrent, comme les banques.** Consultez [Les sites autorisés sont les seuls à s’ouvrir](allowed-sites-only.fr.md).
- **Un service d’IA vous refuse l’accès.** Consultez [ChatGPT et les autres services d’IA](ai-services.fr.md).
- **Autre problème.** Consultez [Ça ne marche pas : que faire ?](it-does-not-work.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
