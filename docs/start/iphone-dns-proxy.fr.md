---
layout: guide
lang: fr
title: "DNS chiffré en un fichier et proxy Wi-Fi en une ligne"
description: "Ce que Proxy Workbench propose déjà pour un iPhone sans application : un profil DNS chiffré et un proxy Wi-Fi automatique en une ligne."
entrance: open
order: 14.6
---

# DNS chiffré en un fichier et proxy Wi-Fi en une ligne

[English](iphone-dns-proxy.md)

Les deux options existent déjà dans Proxy Workbench et passent par un ordinateur sur le même Wi-Fi : le profil DNS chiffré est fourni depuis le terminal, et le proxy Wi-Fi en une ligne est directement dans l’application de bureau. Ni l’une ni l’autre ne remplace un vrai VPN hors de votre Wi-Fi domestique.

## DNS chiffré en un fichier (iOS 14 et plus récent)

Un profil `.mobileconfig` chiffre les requêtes DNS via Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) ou AdGuard (`adguard`). Ce n’est pas un VPN : il protège seulement les requêtes DNS contre les blocages simples et ne change pas votre adresse IP ([Proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.fr.md)).

1. Dans un terminal sur l’ordinateur, exécutez :

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Vous pouvez remplacer `cloudflare` par `google`, `quad9` ou `adguard`.
2. Scannez le code QR avec l’appareil photo de l’iPhone sur le même Wi-Fi et ouvrez la page dans **Safari** (les autres navigateurs n’installent pas le profil). L’avertissement concernant le certificat de votre ordinateur est normal : continuez seulement si l’adresse correspond.
3. Touchez **Télécharger le réglage** et **Autoriser**.
4. Dans les 8 minutes, ouvrez **Réglages → Profil téléchargé** et touchez **Installer** ([Apple](https://support.apple.com/102400)).

Pour supprimer le profil plus tard, ouvrez **Réglages → Général → VPN et gestion de l’appareil** et touchez **Supprimer le profil** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Il n’y a pas encore de bouton dans l’application de bureau ni de téléchargement direct du fichier `.mobileconfig` sur le site : cela fonctionne uniquement depuis le terminal pour le moment. Plus de détails : [Connecter des téléphones depuis l’ordinateur](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone).

## Proxy en une ligne dans le Wi-Fi

Cela fait passer Safari et la plupart des applications de l’iPhone par la connexion Proxy Workbench de votre ordinateur sans installer d’application sur l’iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. Sur l’ordinateur, ouvrez **Internet**, appuyez sur **Se connecter** et attendez **Vous êtes connecté**.
2. Appuyez sur **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur → iPhone → Sans application, par ce Wi‑Fi**. (Terminal : `proxy-workbench unblock share --wifi`.)
3. Scannez le code QR sur l’iPhone et touchez **Copier l’adresse**.
4. Ouvrez **Réglages → Wi-Fi**, touchez le « i » à côté de votre réseau, ouvrez **Configurer le proxy** en bas, choisissez **Automatique**, collez l’adresse dans **URL** et touchez **Enregistrer**.
5. Revenez sur la page du téléphone et touchez **Vérifier**.

**Limites :** cela ne fonctionne que tant que l’ordinateur reste allumé sur le même Wi-Fi (il n’existe pas de proxy distant en une ligne sans ordinateur à proximité). Les appels, les jeux, la messagerie électronique et certaines applications de messagerie ne passent pas par l’ordinateur. Quand vous avez fini, remettez **Configurer le proxy** sur **Désactivé**, sinon les sites ne s’ouvriront plus quand l’ordinateur sera éteint. Plus de détails : [Connecter un iPhone : trois méthodes](phone-iphone.fr.md#2-sans-application-sur-ce-wi-fi).

Si votre ordinateur utilise des serveurs gratuits, des inconnus les gèrent et voient les sites que vous ouvrez. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via ces serveurs.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
