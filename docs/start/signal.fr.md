---
layout: guide
lang: fr
title: "Messages, appels et proxy TLS Signal"
description: "Connectez Signal via un VPN, ouvrez un lien de proxy ou lancez votre propre proxy TLS Signal sur Linux."
entrance: open
order: 31
---

# Messages, appels et proxy TLS Signal

[English](signal.md)

Signal n’envoie pas de messages ou ne parvient pas à connecter les appels audio et vidéo sur votre réseau.

## Que faire

1. Essayez d’abord le contournement de la censure intégré à Signal (Réglages Signal → Confidentialité → Avancé → Contournement de la censure) s’il est disponible sur votre appareil.
2. Sur un ordinateur, ouvrez Proxy Workbench, choisissez **Internet**, appuyez sur **Se connecter** et activez **Tout l’ordinateur** ([Choisir ce qui passe par le VPN](whole-computer.fr.md)) pour que Signal Desktop et les appels UDP passent par le VPN.
3. Sur votre téléphone, ouvrez un lien de proxy Signal (`https://signal.tube/#...`) reçu d’une personne de confiance et confirmez dans Signal ([Aide proxy Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Lancer votre propre proxy Signal

1. Il vous faut Docker sur Linux, un nom de domaine pointant vers le serveur et un certificat déjà présent pour ce domaine dans `/etc/letsencrypt/live/`. Utilisez une adresse dont le port TCP 443 est libre. Toute personne pouvant joindre ce port peut utiliser ce proxy pour Signal.
2. Remplacez les deux exemples par l’adresse IPv4 et le domaine de votre serveur, puis exécutez cette commande dans le terminal du serveur.

   ```sh
   proxy-workbench chat-proxy signal --host 192.168.40.3 --domain relay.example.org --confirm
   ```

3. Vérifiez le plan affiché et saisissez `yes` pour démarrer. Sans `--confirm`, vous ne voyez que le plan. Scannez le code QR ou ouvrez le lien affiché sur votre téléphone, confirmez dans Signal, puis partagez ce lien uniquement en privé.
4. Pour arrêter, désactivez le proxy dans Signal et exécutez la commande affichée avec `--stop`. Consultez le [guide serveur](../gateway/whatsapp-proxy.md) pour le renouvellement du certificat et le [projet officiel Signal](https://github.com/signalapp/Signal-TLS-Proxy) pour ses propres étapes d’installation.

## Sur un téléphone Android

1. Ouvrez [Workbench VPN](phone-android.fr.md), touchez **Usage : tout**, puis choisissez **Appels**.
2. Touchez **Se connecter** et ouvrez **Plus** → **Jeux et appels** si la qualité vocale est instable.

Signal chiffre les messages et les appels de bout en bout : un proxy ou un serveur VPN ne lit pas le contenu des messages, mais un proxy voit votre adresse IP. Les appels Signal utilisent le port TCP 443 et fonctionnent mieux lorsque l’UDP (y compris les ports 3478 et 10000 pour les appels de groupe) est autorisé ([Aide Signal](https://support.signal.org/hc/articles/360056058012-Proxy-Support)).

## Si ça n’a pas marché

- Les messages passent, mais les appels échouent. Le serveur bloque peut-être l’UDP. Appuyez sur **Autre serveur** sur un ordinateur, ou utilisez **Jeux et appels** sur Android.
- Signal Desktop reste hors ligne. Vérifiez que **Tout l’ordinateur** est activé.
- Un lien de proxy TLS ne se connecte pas. Vérifiez auprès de la personne qui le gère, ou passez plutôt par le VPN.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
