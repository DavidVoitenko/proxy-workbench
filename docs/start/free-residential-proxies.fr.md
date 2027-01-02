---
layout: guide
lang: fr
title: "Proxys résidentiels gratuits : d’où ils viennent et pourquoi ils sont risqués"
description: "Comment apparaissent les adresses de proxy domestiques gratuites, quels risques elles comportent et quelles options sont plus sûres."
entrance: proxies
order: 20.5
---

# Proxys résidentiels gratuits : d’où ils viennent et pourquoi ils sont risqués

[English](free-residential-proxies.md)

Des listes, des chaînes et des applications promettent parfois des « proxys résidentiels (domestiques) gratuits », ou proposent un accès VPN gratuit et de petits paiements si vous partagez votre connexion domestique. Ces adresses appartiennent rarement à des volontaires qui ont accepté en connaissance de cause d’héberger des inconnus.

- **D’où ils viennent :** (1) des modules de monétisation intégrés à des VPN gratuits, extensions de navigateur, jeux ou utilitaires qui font passer le trafic d’inconnus par la connexion domestique des utilisateurs ; (2) des routeurs domestiques, caméras et boîtiers TV bon marché infectés et transformés en nœuds proxy à l’insu de leurs propriétaires ; (3) des appareils domestiques mal configurés laissés ouverts sur internet.
- **Pourquoi ils sont risqués :** si vous utilisez un tel proxy, celui qui contrôle le nœud voit quels sites vous ouvrez et peut lire ou modifier les pages non chiffrées (`http://`). Si votre propre appareil devient un nœud, le spam, l’extraction de données ou les abus d’inconnus partent de votre adresse IP domestique et peuvent entraîner des blocages de comptes ou des questions de votre fournisseur.

1. Ne transmettez jamais de mots de passe, de cookies, de données de carte bancaire ni d’identifiants personnels via un proxy gratuit, quel qu’il soit ([Est-ce sûr ?](is-it-safe.fr.md)).
2. Pour lire des pages publiques sans vous connecter, utilisez [Trouver des proxys gratuits qui fonctionnent](find-free-proxies.fr.md) : Proxy Workbench vérifie les certificats et écarte les proxys pris en train de falsifier des pages.
3. Pour un accès stable ou de confiance, louez [votre propre serveur](buy-own-vpn.fr.md) ou choisissez un fournisseur de proxys payant qui explique comment ses adresses sont obtenues avec l’accord des propriétaires.
4. Protégez votre réseau domestique : supprimez les applications et extensions inconnues de « VPN gratuit » ou de « revenus grâce à votre trafic inutilisé », changez les mots de passe par défaut du routeur et installez ses mises à jour.

## Si ça n’a pas marché

- **Les sites publics bloquent les proxys de centres de données.** Comparez les types de proxys, les prix et les vérifications dans [Votre propre VPN sécurisé](buy-own-vpn.fr.md#si-vous-avez-besoin-dun-proxy-pas-dun-vpn).
- **Les proxys gratuits échouent avec 403, 407 ou un délai dépassé.** Consultez [Pourquoi les proxys gratuits ne fonctionnent pas](../proxies/free-proxies-not-working.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
