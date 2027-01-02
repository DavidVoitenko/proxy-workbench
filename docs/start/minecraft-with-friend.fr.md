---
layout: guide
lang: fr
title: "Jouer à Minecraft avec un ami"
description: "Jouer à Minecraft avec un ami : Java, Bedrock, LAN. Laissez l’ordinateur allumé. En cas de CGNAT, un relais peut être nécessaire."
entrance: open
order: 34.5
---

# Jouer à Minecraft avec un ami

[English](minecraft-with-friend.md)

Pour un monde LAN, remplacez 51234 par le port affiché dans le chat du jeu. Lancez le monde avant de vous connecter. Pour les serveurs publics, consultez [Un serveur Minecraft refuse un VPN ou un proxy](minecraft.fr.md).

Java · `--preset minecraft_java` → `10.66.0.1:25565` (TCP)

LAN · `--port 51234` → `10.66.0.1:51234`

Bedrock · `--preset minecraft_bedrock` → `10.66.0.1:19132` (UDP)

## Depuis la fenêtre de l’application

Le chemin le plus simple se trouve dans **Internet → Toutes les méthodes et réglages → Jeux → Inviter un ami à jouer à Minecraft** :

1. Choisissez **Minecraft Java** ou **Minecraft Bedrock**. Vous pouvez aussi saisir un port LAN personnalisé (par exemple `51234`) et une adresse WireGuard joignable (`host:port`).
2. Confirmez votre accord et appuyez sur **Créer une invitation**. La fenêtre affiche l’adresse à saisir dans le jeu (`10.66.0.1:port`), des boutons pour copier le lien `wireguard://` et la configuration client, ainsi qu’un code QR WireGuard pour votre ami (le lien lui-même n’est pas affiché à l’écran, car il contient une clé privée). Votre ami verra l’adresse de cet ordinateur.
3. Gardez la configuration de l’hôte sur cet ordinateur. Autorisez d’abord uniquement le port du jeu pour les adresses `10.66.0.0/24` dans le pare-feu, puis appliquez la configuration dans WireGuard. WireGuard ne limite pas lui-même les ports. Sans cette règle, votre ami verra tout ce que cet ordinateur ouvre sur le réseau. Envoyez uniquement le lien, le code QR ou la configuration client en privé à votre ami.
4. Vous voyez la connexion de votre ami dans l’application WireGuard. L’état **Ami connecté** dans la liste des invitations n’apparaît que pour une connexion passant par la passerelle locale de l’application.
5. Après la partie, désactivez le tunnel dans WireGuard et appuyez sur **Fermer l’accès**. L’application révoque toutes les invitations Minecraft, mais elle n’arrête pas un tunnel déjà actif. Les modes de protection actifs (le coupe-circuit, « Toujours masquer mon adresse », la protection renforcée ou Tor) ont toujours la priorité et bloquent les invitations.

**Le tunnel WireGuard fonctionne indépendamment de l’application.** Une fois le temps écoulé ou l’accès fermé dans la fenêtre, désactivez aussi le tunnel dans WireGuard, ou chargez-y le nouveau profil : l’ancien reste actif tant que vous ne le supprimez pas. Les autres ports sont bloqués par le pare-feu de cet ordinateur ; configurez-le donc avant de vous connecter.

## 1. WireGuard · UDP 51820

Laissez l’ordinateur domestique allumé et sans mise en veille. Remplacez HOST par une adresse WireGuard joignable. Derrière un CGNAT, vous aurez peut-être besoin d’un relais existant (`--relay HOST:PORT` à la place de `--endpoint`). L’aperçu vérifie vos paramètres sans ouvrir aucun port ni tester l’accessibilité. Sans adresse indiquée, la valeur par défaut reste locale à cet ordinateur.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset minecraft_java --endpoint HOST:51820
```

## 2. CODE → WireGuard

Sur le même ordinateur domestique et avec le même dossier de données, remplacez CODE par le code de confirmation issu de l’aperçu dans les deux minutes. Exécutez les deux commandes dans l’ordre. Collez le ticket à usage unique lorsque la deuxième commande attend une saisie. Par défaut, il expire au bout de 15 minutes.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envoyez en privé uniquement le profil client obtenu sur l’autre appareil et importez-le dans WireGuard. Gardez le profil hôte généré par la commande suivante sur l’ordinateur domestique. Appliquez-le sur place et limitez l’accès avec votre pare-feu avant de vous connecter. Ces commandes préparent des fichiers : WireGuard, le routage et les restrictions de ports nécessitent un réglage séparé. Cette liaison directe passe hors du VPN actuel. Laissez-la désactivée si cela entre en conflit avec votre protection.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Arrêtez le tunnel, relevez l’identifiant et remplacez PEER_ID. Après révocation ou expiration, appliquez le profil hôte mis à jour ou supprimez l’appareil dans WireGuard. Une copie déjà importée reste active tant qu’elle n’est pas mise à jour.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

[Un serveur Minecraft refuse un VPN ou un proxy](minecraft.fr.md) · [Utiliser la connexion de chez soi en voyage](home-exit.fr.md)

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
