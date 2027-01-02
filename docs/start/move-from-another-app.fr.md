---
layout: guide
lang: fr
title: "Passer d’une autre application VPN"
description: "Importez vos liens de serveurs, abonnements et exceptions de sites compatibles dans Proxy Workbench."
entrance: both
order: 4.5
---

# Passer d’une autre application VPN

[English](move-from-another-app.md)

Vous passez à Proxy Workbench depuis une autre application VPN ou proxy et vous voulez transférer vos serveurs et vos listes de sites sans couper votre connexion.

**Ce qui se transfère :** les liens (`vless://`, `vmess://`, `ss://` y compris Outline, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`, `vpn://` d’AmneziaVPN), les abonnements `https://`, les fichiers YAML Clash/Mihomo, JSON sing-box, JSON Xray/V2Ray et JSON SIP008, les fichiers `.conf` WireGuard/AmneziaWG, les listes Base64 et les fichiers `.pwopen`.

**Ce qui ne se transfère pas :** OpenVPN (`.ovpn`), IKEv2, SoftEther, et les applications VPN payantes fermées qui se connectent uniquement par e-mail et mot de passe. Si un fournisseur propose un fichier WireGuard `.conf` dans votre compte, vous pouvez importer ce fichier à la place.

1. Dans votre ancienne application (comme Hiddify, v2rayN, Nekobox, Clash, Outline, WireGuard ou AmneziaVPN), copiez vos liens de serveurs ou votre URL d’abonnement, ou exportez le fichier de configuration. Ne partagez pas vos clés.
2. Déconnectez et fermez l’ancienne application VPN pour que les deux ne se gênent pas ([Comment désactiver ou supprimer n’importe quel VPN](turn-off-vpn.fr.md)).
3. Ouvrez Proxy Workbench, allez dans **Internet** et cliquez sur **J’ai déjà un proxy**.
4. Collez vos liens ou votre abonnement `https://`, ou cliquez sur **Quels autres liens ? → Ouvrir le fichier** pour charger un fichier `.conf`, YAML ou JSON. Sur Android, ouvrez **Plus → Mon serveur ou proxy**, puis collez, touchez **Scanner un code QR** ou **Ouvrir un fichier**.
5. Cliquez sur **Vérifier et se connecter**. Si vous aviez des sites qui passaient en direct (comme votre banque), ajoutez-les sous **Toutes les méthodes et réglages → Choisir les sites passant par la connexion → Tous sauf** ([Choisir ce qui passe par le VPN](whole-computer.fr.md)).

## Si ça n’a pas marché

- **L’application ne reconnaît pas le fichier.** Les configurations `.ovpn`, IKEv2 et SoftEther ne sont pas prises en charge par notre moteur. Vérifiez si votre fournisseur propose un export VLESS, Shadowsocks ou WireGuard.
- **Aucun serveur ne répond.** Vérifiez que l’ancien VPN est bien désactivé et que votre clé n’a pas expiré ([Connecter son serveur](i-have-a-key.fr.md)).
- **Transférer Proxy Workbench lui-même vers un autre ordinateur.** Utilisez plutôt [Passer à un nouvel ordinateur](new-computer.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
