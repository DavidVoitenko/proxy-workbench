---
layout: guide
lang: fr
title: "Extension VPN gratuite pour Chrome, Edge et Firefox"
description: "Chargez l’extension de navigateur open source sans installer de logiciel ni avoir de droits administrateur dans Chrome, Edge, Brave, Opera ou Firefox."
entrance: open
order: 66
---

# Extension VPN gratuite pour Chrome, Edge et Firefox

[English](free-vpn-browser.md)

L’extension de navigateur Proxy Workbench fait passer uniquement ce navigateur par des proxys gratuits vérifiés, votre propre proxy ou la passerelle locale. Elle est gratuite, open source, sans compte et fonctionne sans installer de logiciel de bureau ni avoir besoin de droits administrateur.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment charger l’extension de navigateur

1. Téléchargez l’archive ZIP pour votre navigateur depuis le [guide de l’extension](extension.fr.md#télécharger-larchive) (Chrome/Edge/Brave/Opera/Vivaldi/Yandex, ou Firefox 109+) et extrayez-la dans un dossier que vous conserverez.
2. **Chrome, Edge, Brave, Opera :** ouvrez `chrome://extensions` (ou `edge://extensions`, `brave://extensions`, `opera://extensions`), activez le **Mode développeur**, cliquez sur **Charger l’extension non empaquetée** et choisissez le dossier contenant `manifest.json`.
3. **Firefox :** ouvrez `about:debugging#/runtime/this-firefox`, cliquez sur **Charger un module complémentaire temporaire** et choisissez `manifest.json` (Firefox supprime les modules temporaires à la fermeture : il faudra donc le recharger à chaque redémarrage).
4. Cliquez sur l’icône de l’extension, choisissez **Gratuits vérifiés** (ou **Mon proxy** / **Passerelle locale**), choisissez un **Pays** et cliquez sur **Se connecter**.
5. Lisez l’avertissement sur les proxys gratuits (affiché une seule fois), attendez que le badge affiche **ON**, puis cliquez sur **Se déconnecter** lorsque vous avez terminé.

Les proxys gratuits appartiennent à des inconnus et transportent uniquement `https://` et `wss://` (le `http://` non chiffré est bloqué sur les sites sélectionnés). Ne saisissez jamais de mots de passe et n’ouvrez pas votre banque via ces proxys ([Est-ce sûr ?](is-it-safe.fr.md)). Vous pouvez aussi choisir **Ce site uniquement**, **Cet onglet uniquement** (Firefox), **Sites indiqués uniquement**, **Contourner le proxy** et **Limiter WebRTC pendant la connexion** ([guide complet](extension.fr.md)).

## L’extension protège-t-elle les autres programmes sur mon ordinateur ?

Non. Une extension de navigateur est un proxy réservé à ce seul navigateur, pas un VPN pour tout l’appareil. Les autres navigateurs et applications de bureau se connectent directement. Pour tout l’ordinateur, installez l’application de bureau ([guide Connexion](connect.fr.md), [Tout l’ordinateur](whole-computer.fr.md)).

## Pourquoi n’est-elle pas encore dans le Chrome Web Store ni sur Firefox Add-ons ?

L’extension n’est pas encore publiée dans les boutiques de navigateurs : vous la chargez donc manuellement depuis l’archive ZIP officielle. Les mises à jour ne sont pas automatiques : téléchargez la nouvelle archive, remplacez les fichiers dans le même dossier et rechargez la carte de l’extension.

## Qu’en est-il de Safari sur Mac ?

Aucune des deux archives ne fonctionne dans Safari, car Safari exige une extension native séparée et une signature Apple. Installez plutôt l’application de bureau pour Mac ; Safari utilise automatiquement le proxy système réglé par l’application ([guide Safari sur Mac](safari-mac.fr.md)).

## Si ça n’a pas marché

- **Impossible d’activer le Mode développeur.** Une règle d’entreprise ou d’école bloque les extensions manuelles dans ce navigateur.
- **Aucun proxy fonctionnel trouvé après 12 essais.** Choisissez un autre pays, cliquez sur **Actualiser la liste** ou réessayez plus tard.
- **Votre banque ou un site local ne fonctionne pas.** Ajoutez son domaine dans **Contourner le proxy** et cliquez sur **Enregistrer**.
- **GitHub et les miroirs sont bloqués.** Utilisez plutôt **Mon proxy** ou le mode **Passerelle locale**.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
