---
layout: guide
lang: fr
title: "Désactiver le VPN pour une application sur iPhone"
description: "Pourquoi iOS ne permet généralement pas d’exclure une application d’un VPN, et quelles solutions pratiques existent sur iPhone."
entrance: open
order: 14.4
---

# Désactiver le VPN pour une application sur iPhone

[English](iphone-exclude-app.md)

iOS ne permet généralement pas à une application VPN classique d’exclure une autre application par son nom. Apple réserve les règles Per-App VPN aux appareils gérés par une organisation via MDM ([Apple](https://support.apple.com/guide/deployment/depae3d361d0/web)). C’est pourquoi ni [Hiddify](https://apps.apple.com/app/id6596777532) ni [Karing](https://apps.apple.com/app/id6472431552) ne proposent de liste d’exclusions d’applications comme sur Android.

## Que faire à la place

### 1. Une règle par nom de site (domaine)

Si un service refuse le VPN, ajoutez son domaine (par exemple celui de votre banque) dans les règles de routage direct de [Karing](https://apps.apple.com/app/id6472431552) ou de [Streisand](https://apps.apple.com/app/id6450534064). Les requêtes vers ce domaine passent directement tandis que le reste du trafic continue de passer par le VPN.

### 2. Désactiver le VPN tant que cette application est ouverte

Avec l’application **Raccourcis** d’Apple ([Apple](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios)) et **Karing**, créez deux automatisations :

1. **Automatisation → + → App** : choisissez l’application, sélectionnez **Est ouverte**, choisissez **Exécuter immédiatement** et ajoutez l’action **Karing** pour désactiver le VPN.
2. Créez une seconde automatisation avec **Est fermée** qui réactive **Karing**.

Consultez les étapes complètes dans [Démarrage automatique du VPN sur iPhone](iphone-auto-vpn.fr.md). Notez que tant que cette application est ouverte, tout le trafic de l’iPhone passe directement sans VPN.

### 3. Règles régionales dans l’application

Choisissez votre pays actuel lors de la configuration : **Région** (Region) dans [Hiddify](https://apps.apple.com/app/id6596777532) ou **Pays ou région** (Country Or Region) dans [Karing](https://apps.apple.com/app/id6472431552). Cela fait passer automatiquement de nombreux sites locaux directement, sans avoir à créer votre propre liste.

### 4. Par un ordinateur à la maison

Quand votre iPhone se connecte via Proxy Workbench avec **Sans application, par ce Wi‑Fi** ([guide](phone-iphone.fr.md#2-sans-application-sur-ce-wi-fi)), ouvrez **Toutes les méthodes et réglages → Choisir les sites passant par la connexion → Tous sauf** sur l’ordinateur, ajoutez les domaines et appuyez sur **Enregistrer**.

Sur Android et sur les ordinateurs de bureau, exclure une seule application par son nom fonctionne directement ([Un programme par le VPN](one-program.fr.md)).

## À garder en tête

Tout site ou application qui passe directement voit votre vraie adresse IP, et votre fournisseur d’accès voit que vous l’ouvrez. Pour la banque, les mots de passe et les paiements, la connexion directe est généralement plus sûre que d’utiliser des serveurs gratuits gérés par des inconnus.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
