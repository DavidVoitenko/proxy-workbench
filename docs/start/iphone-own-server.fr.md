---
layout: guide
lang: fr
title: "Votre serveur IKEv2 pour les appareils Apple"
description: "Installez strongSwan IKEv2 sur votre serveur Linux et configurez un profil VPN .mobileconfig prêt à l’emploi, sans application supplémentaire."
entrance: open
order: 14.95
---

# Votre serveur IKEv2 pour les appareils Apple

[English](iphone-own-server.md)

Vous voulez un VPN sur votre iPhone, iPad, Mac ou Apple TV en utilisant uniquement **Réglages → VPN** intégré par Apple, sans installer d’application depuis l’App Store. Une seule commande installe strongSwan IKEv2 à partir des paquets système sur votre serveur Debian ou Ubuntu et crée un profil `.mobileconfig`.

- **Ce qu’il vous faut :** un serveur Linux abordable (Debian ou Ubuntu avec systemd), un accès par clé SSH et les ports UDP 500 et 4500 ouverts dans le panneau de votre hébergeur. Si vous voulez un certificat Let's Encrypt, faites aussi pointer un nom de domaine vers le serveur et ouvrez le port TCP 80.
- **Deux choix de certificat :** `--cert ca` crée votre propre autorité de certification sur votre ordinateur (sa clé privée ne quitte jamais votre ordinateur) et fonctionne avec une simple adresse IP ou un domaine. `--cert letsencrypt --domain vpn.example.org` obtient un certificat public Let's Encrypt et configure son renouvellement automatique.
- **Limite à connaître :** IKEv2 ne masque pas le trafic. Sur les réseaux qui bloquent les protocoles VPN (UDP 500/4500), il peut rester bloqué sur la connexion ou se couper. Utilisez alors un serveur avec protocole camouflé : voir [Votre iPhone : la solution adaptée](iphone.fr.md) et [VPN intégré de l’iPhone](iphone-built-in-vpn.fr.md).

## 1. Vérifier le plan et installer le serveur

Commencez par afficher la clé d’hôte du serveur et comparez son empreinte avec celle indiquée dans le panneau de votre hébergeur :

```sh
proxy-workbench unblock server host-key YOUR_SERVER_IP
```

Consultez chaque modification prévue sans rien changer sur le serveur :

```sh
proxy-workbench unblock ikev2 preview \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone
```

Installez strongSwan et enregistrez votre premier profil `.mobileconfig` (la commande demande confirmation avant de modifier quoi que ce soit) :

```sh
proxy-workbench unblock ikev2 install \
  --host YOUR_SERVER_IP --identity ~/.ssh/id_ed25519 \
  --host-key "ssh-ed25519 AAAA..." --device iPhone --platform iphone \
  --output iphone.mobileconfig
```

Pour Let's Encrypt, ajoutez `--cert letsencrypt --domain vpn.example.org`.

Chaque profil fait passer tout le trafic par votre VPN (`IncludeAllNetworks`, tout en laissant les appareils de votre réseau domestique joignables) et s’active automatiquement à la demande. Ajoutez `--except-wifi "Home"` pour ne pas l’activer sur votre Wi-Fi domestique, ou `--no-always` pour vous connecter uniquement à la main.

## 2. Installer le profil sur les appareils Apple

Pour envoyer le profil sur votre Wi-Fi local sous forme de code QR, exécutez :

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

- **iPhone et iPad :** ouvrez le lien dans **Safari** (les autres navigateurs ne font qu’enregistrer le fichier), touchez **Autoriser**, puis dans les 8 minutes ouvrez **Réglages → Profil téléchargé → Installer**. Activez le VPN dans **Réglages → VPN**.
- **Mac :** ouvrez le fichier `.mobileconfig`, puis allez dans **Réglages Système → Général → Gestion de l’appareil** pour l’installer. Activez le VPN dans **Réglages Système → Réseau → VPN**.
- **Apple TV :** tvOS n’a pas de navigateur pour télécharger des profils directement. Installez le fichier `.mobileconfig` avec Apple Configurator ou via une adresse de profil MDM, puis activez le VPN dans **Réglages → Général → Réseau → VPN**.

## 3. Ajouter ou révoquer un appareil

Chaque appareil reçoit son propre identifiant et son propre mot de passe : la perte d’un téléphone n’affecte pas les autres :

```sh
proxy-workbench unblock ikev2 add iPad --platform ipad --output ipad.mobileconfig
proxy-workbench unblock ikev2 devices
proxy-workbench unblock ikev2 revoke iPad
```

La révocation met à jour le serveur et déconnecte immédiatement uniquement la session active de cet appareil.

## 4. Vérifier le fonctionnement ou tout supprimer

Vérifiez que strongSwan fonctionne et écoute sur les ports UDP 500 et 4500 :

```sh
proxy-workbench unblock ikev2 status
```

Supprimez la configuration, les règles de pare-feu et de NAT, rétablissez le transfert réseau et désinstallez uniquement les paquets ajoutés par cette commande :

```sh
proxy-workbench unblock ikev2 remove
```

Sur chaque appareil Apple, ouvrez **Réglages → Général → VPN et gestion de l’appareil** et touchez **Supprimer le profil**.

## Si ça n’a pas marché

- **Le VPN reste sur « Connexion ».** Vérifiez que les ports UDP 500 et 4500 sont ouverts dans le panneau de votre hébergeur. Si le réseau filtre IKEv2, passez à un protocole camouflé dans [Votre iPhone : la solution adaptée](iphone.fr.md).
- **Let's Encrypt échoue.** Vérifiez que votre domaine pointe vers l’adresse IP du serveur et que le port TCP 80 est libre et ouvert. Sinon, utilisez `--cert ca`.
- **Le profil téléchargé a disparu.** Installez-le via **Safari** et, dans les 8 minutes, ouvrez **Réglages → Profil téléchargé**.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
