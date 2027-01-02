---
layout: guide
lang: fr
title: "Faire passer tout Linux par une seule adresse"
description: "Acheminez tout le système Linux via une seule adresse de proxy ou de serveur, avec essai et vérification."
entrance: expert
order: 36
---

# Faire passer tout Linux par une seule adresse

[English](linux-whole-system.md)

Les réglages de proxy du navigateur laissent les outils en ligne de commande, les services en arrière-plan et de nombreuses applications Linux se connecter directement. Vous pouvez faire passer tout le trafic de votre machine Linux par une seule adresse grâce à une commande prête à l’emploi et une vérification.

Sur un ordinateur de bureau Linux, lancez l’application avec votre compte utilisateur ordinaire. Sous **Internet → Toutes les méthodes et réglages**, choisissez [Tout l’ordinateur](whole-computer.fr.md). Le système demande votre autorisation via polkit uniquement pour la partie qui configure le réseau.

Les commandes ci-dessous s’adressent à un serveur équipé d’une installation système de `proxy-workbench`. Ne lancez pas l’AppImage en tant que root. La protection complète (`--device --kill-switch`) nécessite le noyau Linux 5.12 ou plus récent, la prise en charge de nftables (`nf_tables`) et la commande `ip`. Vous n’avez pas besoin de modifier les règles iptables à la main. Le démarrage automatique nécessite `systemd`. Chaque utilisateur garde des clés séparées : utilisez donc le même compte à chaque étape.

1. Installez le composant Mihomo pour root : `sudo proxy-workbench unblock install`.
2. Enregistrez votre adresse (un proxy comme `socks5://user:pass@host:port`, `http://...`, ou un lien de serveur comme `vless://...`, `wireguard://...`) : `sudo proxy-workbench unblock add`, collez la ligne et appuyez sur Ctrl+D. Pour un simple proxy `host:port` sans préfixe, ajoutez `--kind socks5` ou `--kind http`.
3. Commencez par un essai de cinq minutes pour que tout revienne à la normale automatiquement si vous perdez l’accès :

   ```sh
   sudo proxy-workbench unblock up --device --own --kill-switch --try-minutes 5
   ```

   En SSH, l’application repère le port SSH et le garde joignable. Si elle ne détecte pas le port, ajoutez `--open-port 22`. Après vérification, retirez `--try-minutes 5` (ou remplacez `--own` par `--auto --agree` pour les serveurs publics).
4. Dans un second terminal, vérifiez l’état et l’adresse de sortie visible :

   ```sh
   sudo proxy-workbench unblock status
   curl -s https://www.cloudflare.com/cdn-cgi/trace | grep -E '^(ip|loc)='
   ```

5. Déconnectez-vous avec `Ctrl+C` ou `sudo proxy-workbench unblock down`. Pour démarrer automatiquement avec Linux :

   ```sh
   sudo proxy-workbench unblock service --device --own --kill-switch | sudo tee /etc/systemd/system/proxy-workbench-vpn.service
   sudo systemctl daemon-reload
   sudo systemctl enable --now proxy-workbench-vpn.service
   ```

## Si ça n’a pas marché

- **Un autre VPN (WireGuard, Tailscale) est actif.** `--device` refuse de démarrer pour préserver ce tunnel ; coupez-le d’abord ou connectez-vous en SSH direct.
- **Root indique qu’il n’y a aucune clé.** Lancer `add` sans `sudo` enregistre les clés pour votre utilisateur ordinaire ; lancez `sudo proxy-workbench unblock add`.
- **Un port de service entrant doit rester ouvert.** Ajoutez `--open-port PORT` (TCP sur l’hôte lui-même ; les conteneurs Docker restent bloqués par le kill switch).
- **Plus de détails.** Consultez [Un serveur Linux sans écran](../vpn/linux-server.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
