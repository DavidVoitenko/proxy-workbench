---
layout: guide
lang: fr
title: "Choisir ce qui passe par le VPN"
description: "Tout l’ordinateur ou seulement le navigateur, tous les sites ou seulement certains."
entrance: open
order: 8
---

# Choisir ce qui passe par le VPN

[English](whole-computer.md)

Au départ, le VPN protège le navigateur et la plupart des programmes. Certains l’ignorent et vont sur internet comme avant. Un seul interrupteur permet de faire passer tous les programmes par le VPN.

**L’interrupteur qu’il vous faut : Tout l’ordinateur**

## Tout l’ordinateur

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html) et [ouvrez-la en toute sécurité](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Appuyez sur **Se connecter** et attendez le message **Vous êtes connecté**.
3. Appuyez sur **Toutes les méthodes et réglages** et activez **Tout l’ordinateur**. Vous voyez **Activé, sans serveur** et l’interrupteur n’apparaît pas ? L’application fonctionne sans serveur. Appuyez sur **Se connecter par un serveur**, puis activez **Tout l’ordinateur**. Pour passer par un serveur à chaque fois, choisissez **Toutes les méthodes et réglages → Choisir les sites passant par la connexion**, cochez **Toujours masquer mon adresse**, appuyez sur **Enregistrer** et reconnectez-vous.
4. Le système demande votre autorisation. Sur Mac ou Linux, saisissez votre mot de passe ; sous Windows, appuyez sur **Oui**. Si votre compte Windows n’a pas les droits d’administrateur, Windows demande le mot de passe d’un administrateur de cet ordinateur. Sans cela, le VPN fonctionne quand même pour le navigateur. Cette fenêtre appartient au système : l’application ne voit pas votre mot de passe.
5. Attendez que **Tous les navigateurs et applis** apparaisse sous l’interrupteur.

![Le bouton Tout l’ordinateur est activé et le texte Tous les navigateurs et les applications apparaît dessous](../assets/screenshots/open/whole-computer.fr.webp)

Quand l’interrupteur est activé, l’application utilise uniquement des méthodes passant par un serveur. Désactivez-le pour que le VPN protège de nouveau seulement le navigateur et la plupart des programmes. Rien n’est installé dans le système : après avoir relancé l’application, vous devrez donc redonner votre autorisation.

## Seulement certains sites

1. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**.
2. Choisissez l’une de ces options :
   - **Tous.**
   - **Seulement les sites de ma liste.** Les autres s’ouvrent directement, sans VPN.
   - **Tous sauf.** Choisissez cette option pour votre banque et les sites qui refusent le VPN.
3. Saisissez les sites, un par ligne.
4. Appuyez sur **Enregistrer**.

Les sites qui s’ouvrent directement voient toujours votre adresse.

Sous **Règles de sites prêtes à l’emploi**, sélectionnez des ensembles, vérifiez quels sites passent en direct et enregistrez. Les sites hors du VPN voient votre adresse IP. Acceptez seulement si c’est ce que vous voulez. Vos propres règles ont la priorité. Décochez les ensembles et enregistrez pour ne garder que vos règles.

## Seulement certains programmes

Sous Windows et Linux, vous pouvez choisir le fonctionnement de la liste des programmes :

1. Appuyez sur **Toutes les méthodes et réglages**, puis sur **Choisir les sites passant par la connexion**.
2. Sous **Programmes**, choisissez l’une des deux options :
   - **Ces programmes sans VPN.** Ils se connectent directement tandis que tout le reste passe par le VPN.
   - **Seulement ces programmes via le VPN.** Tout le reste se connecte directement, y compris son DNS.
3. Ajoutez les programmes avec **Choisir un programme**. Si un programme en lance un autre, comme un lanceur de jeu ou un composant auxiliaire, ajoutez aussi ce fichier.
4. Pour **Seulement ces programmes via le VPN**, activez également **Tout l’ordinateur, tous les programmes (VPN)** et appuyez sur **Enregistrer**. Un proxy système ne permet pas de distinguer les programmes.

Lorsque **Seulement ces programmes via le VPN** est activé et qu’aucun serveur ne répond, seuls les programmes de la liste perdent la connexion. Laissez **Rester hors ligne si la connexion est perdue** coché : ils ne passeront pas non plus directement pendant le redémarrage du VPN. Un navigateur configuré manuellement sur le port local de l’application utilise aussi le VPN dans ce mode. Si la liste est vide, le bouton **Se connecter** reste désactivé jusqu’à ce que vous ajoutiez un programme.

Sur macOS, le système n’indique pas de manière fiable à l’application quel programme a ouvert une connexion, donc ce choix y est masqué. Utilisez plutôt les listes de sites ci-dessus.

En ligne de commande, passez `--device` et un ou plusieurs chemins `--only-app` :

```sh
proxy-workbench unblock up --device --only-app /usr/lib/firefox/firefox
```

## Si le VPN s’arrête

Pour que les sites ne voient pas votre vraie adresse si le VPN se coupe, ouvrez **Toutes les méthodes et réglages → Choisir les sites passant par la connexion**, cochez **Rester hors ligne si la connexion est perdue** et appuyez sur **Enregistrer**. Les sites ouverts dans le navigateur attendent alors le retour du VPN. Les programmes qui ignorent le VPN continuent de passer outre : activez aussi **Tout l’ordinateur** pour eux. Quitter l’application ou appuyer sur **Se déconnecter** désactive cette protection.

## Si ça n’a pas marché

- **Vous avez fermé la fenêtre du système.** Activez de nouveau l’interrupteur et acceptez.
- **C’est un ordinateur du travail ou de l’école.** Il peut refuser ce réglage. Laissez l’interrupteur désactivé : le navigateur fonctionne quand même.
- **Un autre VPN est actif.** Désactivez-le d’abord.
- **Sous Linux, l’interrupteur n’apparaît pas.** Le bureau a besoin de `pkexec`. Installez le paquet `polkit` (ou `pkexec` sur certains systèmes), puis relancez l’application.
- **Un site refuse de s’ouvrir.** Ajoutez-le à la liste **Tous sauf**.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
