---
layout: guide
lang: fr
title: "Accéder à son ordinateur à distance"
description: "Accès à distance à votre ordinateur personnel · WireGuard · moonlight"
entrance: open
order: 34.4
---

# Accéder à son ordinateur à distance

[English](home-pc-remote.md)

| Préréglage | Ports autorisés | Ce qui reste fermé |
| --- | --- | --- |
| `desktop` | TCP `3389` (ou un port personnalisé, par ex. `5900` pour VNC) | Tous les autres ports, réseau local domestique, internet |
| `files` | TCP `22` (ou un port personnalisé, par ex. `445` pour SMB) | Tous les autres ports, réseau local domestique, internet |
| `single` | Un port au choix (`tcp`, `udp` ou les deux) | Tous les autres ports, réseau local domestique, internet |
| `moonlight` | TCP `47984, 47989, 48010`; UDP `47998, 47999, 48000` | Tous les autres ports, réseau local domestique, internet |
| `steam_link` | TCP `27036`; UDP `27031, 27036` | Tous les autres ports, réseau local domestique, internet |

Moonlight · `--preset moonlight` → `10.66.0.1`

Steam Link · `--preset steam_link` → `10.66.0.1`

TCP · `--preset single --port 3389 --protocol tcp`

## Gérer depuis la fenêtre

Ouvrez **Internet → Toutes les méthodes et réglages → Ordinateur personnel depuis une autre ville** (ou recherchez **Ordinateur à la maison** sur la page **Outils**).

1. **Fermé par défaut.** Tant que vous n’avez pas consulté un aperçu et activé l’accès, l’application ne crée aucun fichier de stockage et n’ouvre aucun port.
2. **Choisissez ce que vous voulez ouvrir :** bureau (`RDP · TCP 3389` ou `VNC · TCP 5900`), fichiers (`SFTP / SSH · TCP 22` ou `SMB · TCP 445`), **Moonlight**, **Steam Link**, ou un port personnalisé (`TCP`, `UDP`, ou les deux).
3. **Définissez une durée d’expiration obligatoire.** L’accès ne peut pas être activé sans une durée comprise entre 1 heure et 30 jours (720 heures). Passé ce délai, l’application révoque l’appareil, et vous le retirez vous-même de WireGuard (étape 7).
4. **Consultez l’aperçu.** Cliquez sur **Voir ce qui va changer**, vérifiez les ports, la durée, la remarque sur le NAT et ce que les autres voient (votre fournisseur voit l’adresse du domicile et la connexion directe hors du VPN actuel, tandis que le trafic dans WireGuard reste chiffré). Cliquez ensuite sur **Activer l’accès et obtenir un code**.
5. **Connectez votre deuxième appareil.** Envoyez le code à usage unique en privé, ou cliquez sur **Préparer le profil WireGuard** et importez le fichier `.conf` (ou le code QR) dans WireGuard sur votre deuxième appareil. Vous pouvez aussi utiliser un code à usage unique déjà créé depuis le terminal dans **Activer un code à usage unique existant**.
6. **Fermez les autres ports et lancez le tunnel chez vous.** Cliquez sur **Profil pour cet ordinateur**. Autorisez d’abord uniquement les ports choisis pour les adresses `10.66.0.0/24` dans le pare-feu de cet ordinateur, puis appliquez le profil dans WireGuard. WireGuard lui-même ne limite pas les ports : sans cette règle, le deuxième appareil voit tout ce que cet ordinateur expose sur le réseau.
7. **Désactivez l’accès.** **Déconnecter** révoque un seul appareil, **Désactiver l’accès** les révoque tous. Un tunnel WireGuard déjà actif ne le sait pas : arrêtez-le ou appliquez le nouveau profil pour cet ordinateur. Faites de même lorsque le délai expire. La liste affiche quels appareils attendent d’être activés et lesquels ont un accès valide. Les connexions passant par WireGuard lui-même n’y apparaissent pas : vous les voyez dans l’application WireGuard.

Si une protection active est activée (coupe-circuit, « Toujours masquer », double protection ou Tor), l’application refuse tout nouvel accès et arrête sa propre session. Coupez vous-même dans WireGuard un tunnel que vous y avez lancé. Derrière le NAT du fournisseur, les connexions entrantes directes peuvent échouer ; dans ce cas, utilisez votre propre relais joignable (`HOST:PORT`).

## Depuis le terminal

### 1. WireGuard · UDP 51820

Laissez l’ordinateur à la maison allumé sans mise en veille. Remplacez HOST par une adresse WireGuard joignable. Derrière un CGNAT, vous aurez peut-être besoin d’un relais existant (`--relay HOST:PORT` au lieu de `--endpoint`). L’aperçu vérifie vos paramètres sans ouvrir de port ni tester l’accessibilité. Sans adresse, la valeur par défaut reste locale à cet ordinateur.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset moonlight --endpoint HOST:51820
```

### 2. CODE → WireGuard

Sur le même ordinateur à la maison et avec le même dossier de données, remplacez CODE par la confirmation affichée par l’aperçu dans les deux minutes. Exécutez les deux commandes dans l’ordre. Collez le ticket à usage unique lorsque la deuxième commande attend une saisie. Il expire au bout de 15 minutes par défaut.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envoyez en privé uniquement le profil client généré vers l’autre appareil et importez-le dans WireGuard. Gardez le profil hôte de la commande suivante sur l’ordinateur à la maison. Appliquez-le sur cet ordinateur et limitez l’accès avec votre pare-feu avant de vous connecter. Les commandes préparent les fichiers ; WireGuard, le routage et les restrictions de ports doivent être configurés séparément. Cette connexion directe passe hors du VPN actuel : laissez-la désactivée si cela entre en conflit avec votre protection.

```sh
proxy-workbench peers wg-host
```

### 3. PEER_ID

Coupez le tunnel, relevez l’identifiant et remplacez PEER_ID. Après révocation ou expiration, appliquez le profil hôte mis à jour ou retirez l’appareil dans WireGuard. Une copie déjà importée reste active tant qu’elle n’est pas mise à jour.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
