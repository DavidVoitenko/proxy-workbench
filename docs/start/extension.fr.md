---
layout: guide
lang: fr
title: "Extension de navigateur avec un seul bouton"
description: "Chargez l’extension dans Chrome, Edge, Brave, Opera ou Firefox pour faire passer uniquement ce navigateur par des proxys gratuits vérifiés, votre propre proxy ou la passerelle locale."
entrance: open
order: 3.5
---

# Extension de navigateur avec un seul bouton

[English](extension.md)

Cette extension est conçue pour un ordinateur où rien ne peut être installé. Elle ne modifie l’adresse que pour ce navigateur et ne demande pas de droits d’administrateur.

**Le bouton qu’il vous faut : Se connecter**

## Créer l’archive

Créez à partir des sources des archives ZIP reproductibles :

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Cette commande crée les archives pour Chrome et Firefox dans `dist/extension`, les fichiers `.sha256` correspondants et les dossiers décompressés `chrome` et `firefox`. Vérifiez la somme de contrôle avant le chargement.

## Installer dans Chrome, Edge, Brave et Opera

1. Décompressez `proxy-workbench-extension-chrome-*.zip` dans un dossier ou utilisez `dist/extension/chrome`.
2. Ouvrez la page des extensions : `chrome://extensions`, `edge://extensions`, `brave://extensions` ou `opera://extensions`.
3. Activez le **Mode développeur**.
4. Cliquez sur **Charger l’extension non empaquetée** et choisissez le dossier qui contient `manifest.json`.
5. Épinglez Proxy Workbench à la barre d’outils.

## Installer dans Firefox

1. Décompressez `proxy-workbench-extension-firefox-*.zip` dans un dossier ou utilisez `dist/extension/firefox`.
2. Ouvrez `about:debugging#/runtime/this-firefox`.
3. Cliquez sur **Charger un module complémentaire temporaire** et choisissez le fichier `manifest.json` de ce dossier.

Tant que l’extension n’est pas publiée dans les boutiques, Firefox oublie les modules complémentaires temporaires après chaque redémarrage. Après avoir rouvert Firefox, chargez de nouveau `manifest.json`.

## Utiliser l’extension

1. Cliquez sur l’icône de l’extension et choisissez une source :
   - **Gratuits vérifiés** : proxys HTTP et SOCKS5 vérifiés toutes les trois heures par GitHub Actions pour ce projet, avec des miroirs de secours.
   - **Mon proxy** : hôte, port, identifiant et mot de passe facultatifs. Pour un proxy avec identifiant, cliquez sur **Autoriser l’authentification du proxy**.
   - **Passerelle** : Proxy Workbench en cours d’exécution sur cet ordinateur (`127.0.0.1:8899` par défaut).
2. Pour les proxys gratuits, choisissez un **Pays** (le choix initial est **Le plus rapide**), puis cliquez sur **Se connecter**.
3. Avant le premier proxy gratuit, l’extension affiche un avertissement. Lisez-le, puis cliquez sur **Compris, se connecter**.
4. L’extension vérifie les adresses dans l’ordre, jusqu’à 12 adresses avec une limite de 6 s chacune, et affiche l’avancement : **Vérification du proxy 3 sur 12**.
5. Quand le badge affiche **ON**, ouvrez votre site. Quand vous avez terminé, cliquez sur **Déconnecter**.

## Quels sites passent par le proxy

Ouvrez **Réglages** dans la fenêtre de l’extension :

- **Tous les sites** ou **Sites indiqués uniquement** (avec des boutons rapides pour YouTube, Instagram, X, ChatGPT, Discord et Spotify, ainsi qu’un champ pour vos propres domaines).
- **Contourner le proxy** : domaines, comme ceux des banques, qui doivent accéder directement à Internet. `localhost` et les plages d’adresses IP privées passent toujours directement.

## À savoir

- **Ce navigateur uniquement.** L’extension ne modifie pas tout l’ordinateur et n’est pas un VPN système. Les autres programmes accèdent directement à Internet.
- **Serveurs d’inconnus.** Les proxys gratuits appartiennent à des inconnus. Leur propriétaire voit les sites que vous ouvrez. N’y saisissez pas de mots de passe et n’y ouvrez pas votre banque.
- **HTTPS uniquement.** Seules les adresses `https://` et `wss://` passent par un proxy gratuit. Les pages `http://` sans chiffrement sont bloquées au lieu d’être envoyées en clair.
- **WebRTC.** Quand l’extension est connectée, elle règle `webRTCIPHandlingPolicy` sur `disable_non_proxied_udp` si le navigateur l’autorise. Si une règle du navigateur bloque ce réglage, WebRTC peut tout de même révéler votre adresse réelle.
- **Pays affichés.** Le fichier `proxies.txt` n’indique pas le pays de chaque ligne. Si les métadonnées ne donnent que le nombre de proxys par pays, l’extension le précise.
- **Aucune collecte.** Aucune donnée n’est collectée ni envoyée. Les réglages restent dans ce navigateur.

## Si ça n’a pas marché

- **Aucun proxy fonctionnel trouvé.** L’extension a essayé jusqu’à 12 adresses, puis désactivé le proxy. Essayez un autre pays, cliquez sur **Actualiser la liste** ou réessayez plus tard.
- **Impossible de charger la liste de proxys depuis GitHub ou ses miroirs.** Ce réseau bloque GitHub et ses miroirs. Utilisez **Mon proxy** ou **Passerelle**.
- **Un proxy cesse de fonctionner en cours d’utilisation.** Avec les proxys gratuits, l’extension essaie le suivant et actualise le badge (`...` pendant la recherche, `ON` quand la connexion fonctionne, `X` en cas d’échec). Votre propre proxy et la passerelle locale ne basculent jamais sur le serveur d’un inconnu.
- **Votre banque ou un site local ne fonctionne pas.** Ajoutez son domaine à **Contourner le proxy**, puis cliquez sur **Enregistrer**.
- **Votre proxy avec mot de passe ne fonctionne pas.** Vérifiez l’identifiant et le mot de passe, puis cliquez sur **Autoriser l’authentification du proxy**.
- **Vous avez besoin d’un VPN pour tout l’ordinateur.** Utilisez l’application Proxy Workbench pour ordinateur : [Ouvrir les sites bloqués en appuyant sur un bouton](connect.fr.md).

Un problème ? Demandez à une IA ou [écrivez au projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
