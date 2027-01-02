---
layout: guide
lang: fr
title: "Discord : voix et partage d’écran"
description: "Corrigez les erreurs vocales de Discord via un VPN compatible UDP et faites passer uniquement Discord par le VPN."
entrance: open
order: 33
---

# Discord : voix et partage d’écran

[English](discord.md)

Le chat Discord ne s’ouvre pas, la voix reste bloquée sur RTC Connecting ou No Route, ou le partage d’écran échoue.

La page [Discord Voice Connection Errors](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors) précise que la voix Discord a besoin de l’UDP et ne fonctionne qu’avec les VPN qui prennent en charge l’UDP. Un proxy limité au navigateur ne transporte pas le trafic vocal de Discord.

## Uniquement Discord via le VPN (Windows et Linux)

1. Ouvrez Proxy Workbench et choisissez **Internet**. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**.
2. Continuez uniquement si vous acceptez que les autres programmes utilisent votre vraie adresse. Sous **Programmes**, sélectionnez **Seulement ces programmes via le VPN**, cliquez sur **Choisir un programme** et choisissez Discord (si les mises à jour le placent dans un dossier de version, sélectionnez le fichier programme de Discord à l’intérieur).
3. Activez **Tout l’ordinateur, tous les programmes (VPN)** afin que l’application puisse trier le trafic par programme et transporter l’UDP.
4. Cliquez sur **Enregistrer**, puis sur **Se connecter** ([Choisir ce qui passe par le VPN](whole-computer.fr.md)).

Si votre Mac n’a pas de sélecteur de programmes, activez **Tout l’ordinateur** pour les appels vocaux, ou utilisez **Seulement les sites de ma liste** pour le chat web.

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md), touchez **Usage : tout** et choisissez **Appels** (ou ouvrez **Plus** → **Jeux et appels**).
2. Touchez **Se connecter**. Si vous acceptez que les autres applications se connectent directement et montrent votre adresse aux sites, ouvrez **Plus → Applications utilisant le VPN → Seulement celles choisies** et ne laissez que Discord sélectionné.
3. Revenez en arrière et touchez **Reconnecter** si cela vous est demandé. Si Android bloque les connexions sans VPN, les autres applications n’auront pas accès à Internet.

Certains serveurs gratuits bloquent l’UDP. Pour de longs appels vocaux et le partage d’écran, envisagez [votre propre serveur](own-server.fr.md). Ne saisissez pas votre mot de passe Discord sur des serveurs publics gratuits ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- La voix reste sur RTC Connecting ou No Route. Vérifiez que **Tout l’ordinateur** est activé, puis cliquez sur **Autre serveur** pour en trouver un qui laisse passer l’UDP.
- Discord a cessé de fonctionner après une mise à jour. Une mise à jour peut déplacer le fichier du programme. Supprimez l’ancienne ligne et sélectionnez à nouveau le fichier de Discord.
- La voix fonctionne uniquement dans le navigateur. Vérifiez les règles du pare-feu local ou de l’antivirus pour Discord comme conseillé par le [support Discord](https://support.discord.com/hc/articles/360028038312-Voice-Connection-Errors).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
