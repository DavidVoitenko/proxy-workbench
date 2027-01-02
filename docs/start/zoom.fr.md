---
layout: guide
lang: fr
title: "Zoom et réunions vidéo"
description: "Corrigez les appels Zoom qui se figent ou ne se connectent pas, et choisissez un serveur adapté aux réunions vidéo."
entrance: open
order: 32
---

# Zoom et réunions vidéo

[English](zoom.md)

Les réunions Zoom se figent, ont des coupures de son ou ne se connectent pas sur votre réseau.

## Que faire

1. Le [guide réseau de Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548) recommande d’éviter les proxys web pour l’audio et la vidéo en temps réel, car les proxys ajoutent de la latence. Si vous acceptez que Zoom voie votre adresse IP, vous pouvez l’exclure en suivant [Faire passer un programme par le VPN](one-program.fr.md).
2. Si votre réseau bloque Zoom, ouvrez Proxy Workbench, choisissez **Internet**, cliquez sur **Se connecter** et activez **Tout l’ordinateur** ([Choisir ce qui passe par le VPN](whole-computer.fr.md)) pour que les flux média UDP de Zoom (ports 3478, 3479 et 8801 à 8810 selon l’[Aide Zoom](https://support.zoom.com/hc/en/article?id=zm_kb&sysparm_article=KB0060548)) passent par le VPN.
3. Choisissez un pays proche dans **Pays** ([Choisir un pays](choose-country.fr.md)).
4. Cliquez sur **Vitesse et réputation** avant la réunion pour vérifier le débit et la stabilité ([Vérifier la vitesse et l’adresse](check-connection.fr.md)).
5. Rejoignez un rapide appel de test pour vérifier votre micro et votre caméra.

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md), touchez **Usage : tout**, puis choisissez **Appels**.
2. Touchez **Se connecter**, puis vérifiez la latence UDP dans **Plus** → **Jeux et appels** si le son a du retard.

Les serveurs publics gratuits peuvent ralentir ou se déconnecter en plein appel. Pour des appels professionnels ou de longues réunions, [votre propre serveur](own-server.fr.md) est plus stable.

## Si ça n’a pas marché

- Son haché ou vidéo saccadée. Choisissez un pays plus proche ou cliquez sur **Un autre serveur**, et désactivez la vidéo HD pendant l’appel.
- Zoom affiche une erreur réseau. Vérifiez que **Tout l’ordinateur** est activé. Sur les réseaux d’entreprise ou d’école, des pare-feu stricts peuvent bloquer entièrement l’UDP.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
