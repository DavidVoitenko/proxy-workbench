---
layout: guide
lang: fr
title: "Wi-Fi d’hôtel, de café ou d’aéroport"
description: "Passez d’abord par la page de connexion du Wi-Fi, puis laissez Proxy Workbench se connecter tout seul."
entrance: open
order: 36
---

# Wi-Fi d’hôtel, de café ou d’aéroport

[English](hotel-wifi.md)

Le Wi-Fi d’un hôtel, d’un café ou d’un aéroport vous demande de vous connecter sur sa propre page, et un VPN peut bloquer cette page ou rester bloqué pendant la connexion.

1. Rejoignez le Wi-Fi de l’hôtel ou du café, puis ouvrez Proxy Workbench. Sur ordinateur, allez dans **Internet → Se connecter** ; sur Android, touchez **Se connecter**.
2. Quand l’application indique que le réseau demande d’abord une connexion : sur ordinateur, ouvrez n’importe quel site ordinaire dans votre navigateur pour faire apparaître la page de connexion du Wi-Fi. Sur Android, touchez **Ouvrir la page de connexion** (ou **Se connecter**) : seule cette page passe en dehors du VPN pendant que vos autres applications restent protégées.
3. Terminez la connexion (numéro de chambre, code d’accès ou bouton d’acceptation) et fermez la page de connexion.
4. Attendez quelques secondes. Sur ordinateur, la recherche reprend toute seule (l’application surveille le réseau jusqu’à 30 minutes). Sur Android, la recherche démarre toute seule après la connexion.
5. Pour vos prochains voyages sur ordinateur, ouvrez **Toutes les méthodes et réglages → Choisir les sites passant par la connexion → Réseaux inconnus**, marquez votre Wi-Fi domestique avec **Ce réseau est le mien**, et cochez **Activer le VPN sur les réseaux que je n’ai pas marqués comme les miens**. Les premières secondes sur un nouveau réseau passent encore sans le VPN.

Si vous avez activé **Toujours masquer mon adresse**, la protection **Double** ou Tor, internet reste coupé jusqu’à la connexion. Appuyez d’abord sur **Se déconnecter**, connectez-vous sur la page du Wi-Fi, puis appuyez de nouveau sur **Se connecter** ([Tout savoir sur la connexion](../vpn/connection-control.md)).

Sur un Wi-Fi public, ne saisissez jamais de mots de passe et n’ouvrez pas votre banque via les serveurs gratuits d’inconnus ([Est-ce sûr ?](is-it-safe.fr.md)).

## Si ça n’a pas marché

- **La page de connexion ne s’ouvre pas.** Appuyez sur **Se déconnecter**, ouvrez un site ordinaire dans votre navigateur pour afficher l’écran de connexion, terminez la connexion, puis appuyez de nouveau sur **Se connecter**.
- **Toujours pas de connexion après vous être connecté.** Attendez un instant et appuyez sur **Réessayer**, ou vérifiez si le Wi-Fi de l’hôtel bloque les ports VPN ([Connecté, mais rien ne s’ouvre](connected-but-nothing-opens.fr.md)).
- **L’application ne propose jamais de reprendre.** Gardez Proxy Workbench ouvert pendant la connexion. Si elle reste inactive, appuyez manuellement sur **Se connecter**.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
