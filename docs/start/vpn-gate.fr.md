---
layout: guide
lang: fr
title: "VPN Gate et serveurs publics gratuits"
description: "Proxy Workbench n’inclut pas les relais VPN Gate : voici comment vous connecter à notre propre liste de serveurs gratuits."
entrance: open
order: 42
---

# VPN Gate et serveurs publics gratuits

[English](vpn-gate.md)

Vous cherchez des serveurs bénévoles gratuits comme [VPN Gate](https://www.vpngate.net/) (le projet de l’université de Tsukuba) ou vous essayez d’ouvrir un fichier `.ovpn` de VPN Gate dans Proxy Workbench.

Proxy Workbench **n’inclut pas** les serveurs VPN Gate et ne peut pas ouvrir les profils `.ovpn`, SoftEther, L2TP/IPsec ou MS-SSTP. À la place, il utilise son propre catalogue de serveurs publics gratuits (VLESS, VMess, Shadowsocks, Trojan, Hysteria2 et autres), mis à jour toutes les 3 heures sur la [page des serveurs en direct](https://proxyworkbench.com/servers.fr.html).

1. Ouvrez Proxy Workbench, allez dans **Internet** et cliquez sur **Se connecter**. Autorisez les serveurs gratuits une fois avec **Compris, se connecter**.
2. Vous voulez le Japon ou un autre pays ? Cliquez sur **Pays** (sur Android : **Pays**), tapez le nom du pays ou `JP`, puis sélectionnez-le ([Choisir un pays](choose-country.fr.md)).
3. Pour voir quels pays répondent en ce moment, consultez la [page des serveurs](https://proxyworkbench.com/servers.fr.html).
4. Si vous avez vraiment besoin des relais SoftEther, OpenVPN ou L2TP/IPsec de VPN Gate, téléchargez-les directement depuis [vpngate.net](https://www.vpngate.net/) et utilisez un client qui prend en charge ces protocoles.

Les relais bénévoles de VPN Gate comme nos serveurs publics gratuits sont gérés par des inconnus qui peuvent voir les sites que vous ouvrez. Ne les utilisez jamais pour des mots de passe ou votre banque en ligne ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- **Un fichier `.ovpn` est refusé.** Proxy Workbench ne prend pas en charge OpenVPN ni SoftEther. Utilisez nos serveurs gratuits intégrés, ou ouvrez les configurations VPN Gate dans le client recommandé.
- **Aucun serveur actif dans le pays voulu.** Cliquez sur **Chercher d’autres serveurs** (sur Android : **Continuer la recherche**), ou choisissez un pays voisin qui répond actuellement.
- **Vous avez besoin d’un serveur stable chaque jour.** Les serveurs publics gratuits vont et viennent ; envisagez [votre propre serveur](own-server.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
