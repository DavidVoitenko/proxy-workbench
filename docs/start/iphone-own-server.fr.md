---
layout: guide
lang: fr
title: "Votre serveur IKEv2 pour les appareils Apple"
description: "Votre serveur IKEv2 pour les appareils Apple · iPhone, iPad, Mac, Apple TV · strongSwan, Debian / Ubuntu, SSH, UDP 500/4500"
entrance: open
order: 14.95
---

# Votre serveur IKEv2 pour les appareils Apple

[English](iphone-own-server.md)

iPhone · iPad · Mac · Apple TV

## 1. Debian / Ubuntu · systemd · SSH · UDP 500/4500

Comparez l’empreinte à celle affichée par votre hébergeur. Remplacez l’adresse, le chemin de la clé SSH et la clé publique du serveur. Lisez le plan avant de confirmer l’installation.

```sh
proxy-workbench unblock server host-key SERVER_IP
```

**1.** `preview`

```sh
proxy-workbench unblock ikev2 preview --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..."
```

**2.** `install` · strongSwan

```sh
proxy-workbench unblock ikev2 install --host SERVER_IP --identity ~/.ssh/id_ed25519 --host-key "ssh-ed25519 AAAA..." --output iphone.mobileconfig
```

## 2. iPhone / iPad · QR

Scannez le code sur le même réseau Wi-Fi et gardez-le secret. Connectez-vous dans les réglages VPN. Pour une connexion uniquement manuelle, ajoutez `--no-always` à la création du profil.

```sh
proxy-workbench unblock ikev2 profile iPhone --page
```

Si votre serveur IKEv2 vous fournit un fichier `.mobileconfig`, ouvrez-le dans **Safari** (les autres navigateurs ne font qu’enregistrer le fichier), touchez **Autoriser**, puis dans les 8 minutes ouvrez **Réglages → Profil téléchargé → Installer** ([Apple](https://support.apple.com/102400)).

- Mac · `proxy-workbench unblock ikev2 add Mac --platform mac --output mac.mobileconfig` → System Settings → General → Device Management
- Apple TV · `proxy-workbench unblock ikev2 add TV --platform appletv --output tv.mobileconfig` → Apple Configurator / MDM

## 3. VPN · iPhone

```sh
proxy-workbench unblock ikev2 status
proxy-workbench unblock ikev2 devices
```

Pour révoquer l’accès de l’iPhone, déconnectez le VPN, supprimez le profil et lancez la dernière commande.

```sh
proxy-workbench unblock ikev2 revoke iPhone
```

[VPN intégré de l’iPhone : ce qu’il peut faire et ce qu’il ne peut pas faire](iphone-built-in-vpn.fr.md) · [Un VPN sur iPhone qui change de serveur tout seul](iphone-auto-switch.fr.md)

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
