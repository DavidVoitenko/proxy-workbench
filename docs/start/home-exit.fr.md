---
layout: guide
lang: fr
title: "Utiliser la connexion de chez soi en voyage"
description: "Laissez l’ordinateur allumé. Remplacez HOST par une adresse joignable de l’extérieur. L’aperçu n’ouvre aucun port. En cas de CGNAT, un relais peut être nécessaire."
entrance: open
order: 34.3
---

# Utiliser la connexion de chez soi en voyage

[English](home-exit.md)

Le trafic IPv4 passe par votre domicile. IPv6 peut sortir directement. Configurez le transfert des paquets, le NAT et le DNS chez vous.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Laissez l’ordinateur allumé. Remplacez HOST par une adresse joignable de l’extérieur. L’aperçu n’ouvre aucun port. En cas de CGNAT, un relais peut être nécessaire.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Sur le même ordinateur, remplacez CODE par le code de confirmation dans les deux minutes. Saisissez l’invitation à usage unique quand la deuxième commande attend une réponse.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Transférez en privé le seul profil client sur l’autre appareil. Appliquez le profil suivant chez vous. Configurez WireGuard et le pare-feu des deux côtés. La liaison directe passe hors du VPN.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Arrêtez le tunnel. Remplacez PEER_ID par l’identifiant de l’appareil. Après révocation ou expiration, appliquez le nouveau profil chez vous.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[VPN pour toute la maison : console, télé, iPhone](home-gateway.fr.md) · [Configurer votre propre serveur](own-server.fr.md)

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
