---
layout: guide
lang: fr
title: "Préparer un fichier de routeur pour votre propre serveur VPN"
description: "Créez un profil WireGuard pour six familles de routeurs ou un profil VLESS pour OpenClash. Vérifiez le fichier hors ligne et gardez un moyen de revenir en arrière."
entrance: open
order: 34.1
---

# Préparer un fichier de routeur pour votre propre serveur VPN

[English](home-router.md)

Vous avez besoin de [votre propre serveur](own-server.fr.md) et d’un profil client distinct pour le routeur. N’utilisez pas le même profil client WireGuard en même temps sur un téléphone. Ne mettez pas de listes publiques gratuites sur le routeur. La commande lit un seul fichier local et ne peut pas vérifier à qui appartient le serveur.

## Préparer le fichier

1. **Enregistrez d’abord une sauvegarde sur votre ordinateur.** Notez le DNS, les routes, les règles par appareil et les réglages VPN actuels. Gardez une connexion filaire au routeur pendant les tests. Utilisez un nouveau nom de profil.
2. Sur Linux ou macOS avec Proxy Workbench installé, enregistrez votre profil personnel sous `input.conf` dans un dossier local privé. La limite est de 16 Kio. Utilisez un fichier ordinaire et ne mettez pas la clé sur la ligne de commande.
3. Choisissez un nom dans la première colonne ci-dessous. Par exemple, pour Keenetic, exécutez

   ```sh
   chmod 600 input.conf
   python -m proxy_workbench.vpn.home_router --own-server keenetic input.conf router-kit
   ```

4. Ouvrez `router-kit/steps.txt` avant l’importation. Le programme vérifie le profil hors ligne, écrit le fichier à importer avec les droits `0600` et ne modifie pas le routeur. Choisissez un nouveau dossier à chaque fois. Gardez le dossier et la sauvegarde privés.

WireGuard exige un fichier client standard avec une interface, un pair, une adresse IPv4 et `AllowedIPs = 0.0.0.0/0`. Si vous ajoutez une adresse IPv6, indiquez `::/0` avec elle. Un profil uniquement IPv4 peut aussi inclure `::/0` pour empêcher le trafic IPv6 de contourner le tunnel. Les scripts, les domaines de recherche, AmneziaWG et les routes qui se chevauchent sont refusés. Le programme écrit un `home.conf` propre et le relit. Vérifiez la prise en charge de l’IPv6, du DNS et des champs supplémentaires sur votre modèle avant d’importer.

VLESS est destiné à `openwrt` avec [OpenClash](https://github.com/vernesong/OpenClash) et un noyau Mihomo compatible. Enregistrez un seul lien VLESS avec vérification du certificat TLS ou Reality dans le fichier d’entrée. La commande génère `home.yaml`. Dans OpenClash, utilisez **Config Manage → Upload**. Vérifiez ses réglages de routage et de DNS avant de l’activer. C’est un paquet séparé pour OpenWrt. Aucune autre cible du tableau n’accepte VLESS avec cette commande.

## Où importer WireGuard

Suivez le guide du fabricant pour votre modèle. Si le client ou l’option d’importation indiquée est absente, arrêtez-vous là.

| Nom | Importation et routage |
| --- | --- |
| `openwrt` | [OpenWrt](https://openwrt.org/docs/guide-user/services/vpn/wireguard/client) avec [LuCI WireGuard](https://github.com/openwrt/luci/blob/master/protocols/luci-proto-wireguard/htdocs/luci-static/resources/protocol/wireguard.js). Dans Network → Interfaces, ajoutez une interface WireGuard VPN nommée `pwhome`. Utilisez Load configuration. Vérifiez la zone de pare-feu, le transfert et Route Allowed IPs. Une route par défaut peut concerner toute la maison. |
| `keenetic` | [KeeneticOS](https://support.keenetic.com/peak/kn-2710/en/16937-wireguard-vpn.html) avec WireGuard. Dans Other connections → WireGuard, sélectionnez Import from a file. Vérifiez l’[accès Internet via le tunnel](https://support.keenetic.com/peak/kn-2710/en/21424-internet-access-through-a-wireguard-vpn-tunnel.html) et les priorités de connexion. |
| `mikrotik` | [RouterOS](https://manual.mikrotik.com/docs/virtual-private-networks/wireguard/) avec `wg-import config-file`. Envoyez `home.conf` dans Files, puis utilisez la commande d’importation dans `steps.txt`. Supprimez le fichier envoyé après l’importation. Vérifiez l’adresse de l’interface, les routes, le pare-feu et le source NAT. L’importation seule ne fait pas passer le téléviseur par le VPN. |
| `asus-merlin` | [Asuswrt-Merlin](https://www.asuswrt-merlin.net/changelog) avec WireGuard Client. Dans VPN → VPN Client, choisissez WireGuard, importez le fichier et définissez la règle par appareil dans VPN Director. |
| `gl-inet` | [GL.iNet firmware 4](https://docs.gl-inet.com/router/en/4/interface_guide/wireguard_client/). Dans VPN → WireGuard Client, ajoutez un profil manuellement et envoyez le fichier. Choisissez le profil et les appareils dans VPN Dashboard. |
| `fritzbox` | [FRITZ!OS avec importation d’un profil fournisseur WireGuard](https://fritz.com/en/apps/knowledge-base/FRITZ-Box-7590/3688_Setting-up-a-WireGuard-connection-to-a-VPN-provider-in-the-FRITZ-Box/). Dans Internet → Permit Access → VPN (WireGuard), ajoutez une connexion réseau. Choisissez une configuration existante pour le côté distant et importez le fichier. Vérifiez quels appareils l’utiliseront. |

## Vérifier et annuler

Avant d’activer le profil, vérifiez le DNS, l’IPv6 et l’option qui coupe le trafic si le tunnel tombe. Sinon, le routeur peut envoyer le trafic en direct. Si possible, commencez avec un seul appareil. [Vérifiez son adresse](check-connection.fr.md) et confirmez qu’une nouvelle page cesse de se charger quand vous déconnectez le serveur VPN.

Pour annuler, retirez votre nouvelle règle par appareil, désactivez et supprimez le nouveau profil, puis restaurez les routes, le pare-feu et le DNS d’origine. Sur OpenWrt, `ifdown pwhome` n’arrête que l’interface créée sous ce nom. Pour OpenClash, arrêtez-le et restaurez son ancien fichier et son ancien mode. Sur MikroTik, vérifiez le nom de l’interface avant de la désactiver. Restaurer la sauvegarde complète annule aussi les changements ultérieurs et redémarre le routeur. Lisez d’abord les étapes distinctes dans `steps.txt`.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
