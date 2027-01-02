---
layout: guide
lang: fr
title: "Extension de navigateur avec un seul bouton"
description: "Chargez l’extension dans Chrome, Edge, Brave, Opera ou Firefox pour faire passer uniquement ce navigateur par des proxys gratuits vérifiés, votre propre proxy ou la passerelle locale."
entrance: open
order: 12
---

# Extension de navigateur avec un seul bouton

[English](extension.md)

Cette extension est conçue pour un ordinateur où rien ne peut être installé. Elle ne modifie l’adresse que pour ce navigateur et ne demande pas de droits d’administrateur.

**Le bouton qu’il vous faut : Se connecter**

## Télécharger l’archive

- Pour Chrome, Edge, Brave et Opera : [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Pour Firefox 109 ou une version plus récente, y compris Firefox 115 ESR : [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip)

Les boutiques des navigateurs n’ont pas encore l’extension, vous devez donc la charger manuellement. Vous n’avez besoin ni de Python ni d’un autre programme. Si le téléchargement ne démarre pas, récupérez les mêmes fichiers [sur GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Installer dans Chrome, Edge, Brave et Opera

1. Décompressez l’archive dans un dossier qui restera à sa place, par exemple dans vos documents. Le navigateur lit l’extension depuis ce dossier, donc ne supprimez pas le dossier et ne le déplacez pas.
2. Ouvrez la page des extensions : `chrome://extensions`, `edge://extensions`, `brave://extensions` ou `opera://extensions`.
3. Activez le **Mode développeur**.
4. Cliquez sur **Charger l’extension non empaquetée** et choisissez le dossier qui contient `manifest.json`.
5. Épinglez Proxy Workbench à la barre d’outils.

Une nouvelle version n’arrive pas toute seule. Téléchargez de nouveau l’archive, remplacez les fichiers dans le même dossier et cliquez sur la flèche ronde de la carte de l’extension.

### Autres navigateurs sur ordinateur

| Navigateur | Ce qu’il vous faut |
| --- | --- |
| Edge | Archive Chrome, mode développeur sur `edge://extensions`. |
| Opera | Archive Chrome, `opera://extensions`. Vérifiez l’accès aux sites dont vous avez besoin. Les outils VPN ou proxy intégrés peuvent bloquer le contrôle du proxy. |
| Brave | Archive Chrome, `brave://extensions`. Vérifiez quelle extension contrôle le proxy. |
| Yandex Browser | Essayez l’archive Chrome sur `browser://extensions` si le chargement d’un dossier est disponible. |
| Vivaldi | Archive Chrome, `vivaldi://extensions`. |
| Safari | Aucune des deux archives ne convient. Safari demande une version séparée avec une autre façon de contrôler le réseau et une signature Apple. |

Les variantes de Chrome ont besoin de Manifest V3 et de l’autorisation de contrôler le proxy. La connexion par mot de passe demande Chrome 108 ou un navigateur compatible avec `webRequestAuthProvider`. Laissez les protections du navigateur et de l’administrateur actives si elles l’empêchent.

## Installer dans Firefox

La même archive fonctionne avec Firefox 115 ESR sur Windows 7, 8 et 8.1 ainsi que sur les anciens Mac. Firefox accorde l’accès à tous les sites dès l’installation pour que l’extension puisse acheminer les requêtes. Vous n’avez pas à autoriser chaque site séparément. Le proxy reste désactivé tant que vous ne cliquez pas sur **Se connecter**.

1. Décompressez l’archive dans un dossier.
2. Ouvrez `about:debugging#/runtime/this-firefox`.
3. Cliquez sur **Charger un module complémentaire temporaire** et choisissez le fichier `manifest.json` de ce dossier.

Firefox ne garde un module complémentaire chargé de cette façon que jusqu’à la fermeture du navigateur. Après chaque démarrage, chargez de nouveau `manifest.json`. Cela restera ainsi jusqu’à ce que l’extension soit dans la boutique.

Pour mettre à jour l’extension, déconnectez-vous, remplacez les fichiers dans le même dossier puis cliquez sur **Actualiser** sur la carte de l’extension dans `about:debugging#/runtime/this-firefox`. Conservez le même profil de navigateur et laissez le module installé pour garder vos réglages et vos listes de sites.

## Utiliser l’extension

1. Cliquez sur l’icône de l’extension et choisissez une source :
   - **Gratuits vérifiés** : proxys HTTP et SOCKS5 vérifiés toutes les trois heures par GitHub Actions pour ce projet, avec des miroirs de secours.
   - **Mon proxy** : hôte, port, identifiant et mot de passe facultatifs. Pour un proxy avec identifiant, cliquez sur **Autoriser l’authentification du proxy**.
   - **Passerelle locale** : Proxy Workbench en cours d’exécution sur cet ordinateur (`127.0.0.1:8899` par défaut).
2. Pour les proxys gratuits, choisissez un **Pays** (le choix initial est **Le plus rapide**), puis cliquez sur **Se connecter**.
3. Avant le premier proxy gratuit, l’extension affiche un avertissement. Lisez-le, puis cliquez sur **Compris, se connecter**.
4. L’extension vérifie les adresses dans l’ordre, jusqu’à 12 adresses avec une limite de 6 s chacune, et affiche l’avancement : **Vérification du proxy 3 sur 12**.
5. Quand le badge affiche **ON**, ouvrez votre site. Quand vous avez terminé, cliquez sur **Se déconnecter**.

## Quels sites passent par le proxy

**Tous les sites** est le choix par défaut. Localhost, les adresses privées et les entrées de **Contourner le proxy** passent en direct. Les règles de domaine incluent les sous-domaines.

**Quand vous choisissez un site, une liste ou un onglet, le reste du trafic passe en direct sans la protection de ce proxy.** Les images et les vidéos peuvent utiliser d’autres domaines. La vérification de connexion passe quand même par le proxy. Dans Chrome, cela inclut toutes les requêtes HTTPS vers `www.gstatic.com`, car le navigateur masque le chemin de la page.

1. Ouvrez une page web classique et cliquez sur l’icône de l’extension. Choisissez **Ce site uniquement** pour faire passer le domaine affiché par le proxy dans tous les onglets. Dans Chrome, `activeTab` permet à l’extension de lire l’adresse de la page actuelle quand vous ouvrez la fenêtre.
2. Dans Firefox, **Cet onglet uniquement** suit la navigation dans cet onglet. Les autres onglets et les requêtes sans identifiant d’onglet passent en direct.
3. Vérifiez votre choix, cliquez sur **Se connecter** et rechargez la page. Cliquez de nouveau sur une sélection avant de vous connecter pour l’annuler. **Se déconnecter** rétablit les réglages précédents du navigateur. Fermer un onglet sélectionné déconnecte aussi le proxy.
4. Pour une liste enregistrée, ouvrez **Paramètres → Sites indiqués uniquement**. Choisissez **Vidéo**, **IA**, **Réseaux sociaux** ou des services individuels. Ajoutez vos propres domaines, un par ligne, et cliquez sur **Enregistrer**. Les changements s’appliquent à la connexion suivante. Pour revenir au mode normal, sélectionnez **Tous les sites** et vérifiez les exceptions.

## Choisir un pays pour un site ou un onglet

Sous **Gratuits vérifiés**, cliquez sur **Actualiser la liste**. Le menu **Pays** affiche les codes à deux lettres à côté des noms. Le pays correspond à la dernière vérification de la liste ; la sortie a pu changer depuis.

1. Ouvrez **Paramètres → Pays par site**. Saisissez un domaine, une espace et un code pays. Mettez une ligne par domaine, jusqu’à 20 domaines.
2. Cliquez sur **Enregistrer**. Les règles s’appliquent à la connexion suivante. Elles incluent les sous-domaines. Un sous-domaine plus précis est prioritaire. **Contourner le proxy** est prioritaire sur les deux.
3. Dans **Sites indiqués uniquement**, les domaines avec un pays passent aussi par le proxy. **Ce site uniquement** et **Cet onglet uniquement** utilisent le choix de pays principal. Pour supprimer une règle, effacez sa ligne et enregistrez.
4. Chrome et Edge appliquent une règle de domaine à tous les onglets. Dans Firefox, connectez-vous en mode **Tous les sites**, ouvrez un onglet et cliquez sur l’icône de l’extension. Choisissez **Pays pour cet onglet** et rechargez la page. Vous pouvez utiliser des pays différents pour le même site dans deux onglets.

Dans Firefox, le badge affiche le code du pays choisi pour l’onglet. Les requêtes de cet onglet utilisent son pays avant toute règle de site. Les exceptions continuent de s’appliquer. Les requêtes sans identifiant d’onglet suivent les règles générales. Choisissez **Utiliser les réglages du site et du navigateur** pour annuler ce choix. Fermer l’onglet ou vous déconnecter efface aussi ce choix. Vous pouvez configurer jusqu’à 20 onglets à la fois.

Le navigateur reçoit jusqu’à quatre adresses dans le même pays pour un site ou un onglet. Si elles échouent, la page peut cesser de se charger. L’extension ne propose ni connexion directe ni autre pays pour cette règle. Si un nouveau choix d’onglet n’a aucune adresse disponible, l’extension signale le problème et garde le choix précédent.

## Utiliser la passerelle de l’application de bureau

Si la passerelle HTTP fonctionne déjà dans Proxy Workbench, choisissez **Passerelle locale**, vérifiez l’hôte et le port par rapport à l’application de bureau, puis cliquez sur **Se connecter** dans l’extension. L’extension ne cherche pas l’application et ne la lance pas. Changez la sortie dans les réglages de la passerelle. Cliquez sur **Se déconnecter** pour rétablir les réglages de votre navigateur.

## Transférer des règles depuis SwitchyOmega ou ZeroOmega

1. Dans l’ancienne extension, choisissez « Import/Export -> Make backup ». Gardez ce fichier privé.
2. Dans Proxy Workbench, choisissez **Paramètres → Importer des règles** et sélectionnez un fichier `.bak` (JSON schéma 2) ou une liste AutoProxy en UTF-8 ou Base64. Les limites sont 1 Mio, 256 profils et 4096 règles en comptant la liste existante.
3. Vérifiez le mode proposé, les domaines du proxy et les exceptions. Les entrées ignorées affichent les numéros de ligne ou les numéros de profil et de règle comme `#2/3`. Les domaines simples, y compris `*.example.org`, `||example.org^` et les exceptions comme `@@||example.org^`, sont pris en charge. Les domaines de différents profils utilisent tous le seul proxy sélectionné. Les chemins, motifs complexes, serveurs, mots de passe, abonnements et scripts ne sont pas importés.
4. Cliquez sur **Ajouter à la liste**, vérifiez les champs et cliquez sur **Enregistrer**. Ajouter des domaines de proxy sélectionne **Sites indiqués uniquement**. Les entrées existantes restent en place. **Annuler** dans l’aperçu ne change rien. Après l’enregistrement, supprimez les lignes ajoutées et rétablissez l’ancien mode pour annuler la modification.

## Utiliser un proxy Workbench dans Omega

Sauvegardez d’abord Omega. Dans l’application de bureau, vérifiez l’adresse et le port de votre passerelle HTTP en cours d’exécution. Dans SwitchyOmega ou ZeroOmega, créez un profil « Proxy », saisissez HTTP, `127.0.0.1` et ce port, appliquez les changements et sélectionnez le profil. Une seule extension doit contrôler le proxy.

Pour ZeroOmega, vous pouvez [télécharger un profil de passerelle](../gateway/omega-profile.md#download-from-desktop) sous « Passerelle -> Outils de développement -> ZeroOmega ». Choisissez de conserver les paramètres existants, vérifiez les changements et chargez le nouveau fichier avec « Import/Export -> Restore from file ». La restauration remplace les paramètres. Pour revenir en arrière, restaurez la sauvegarde d’origine et sélectionnez le profil précédent.

## Mots de passe de proxy dans Chrome

Sous **Mon proxy**, sélectionnez HTTP et saisissez l’hôte, le port, l’identifiant et le mot de passe. Cliquez sur **Autoriser l’authentification du proxy**. L’accès à tous les sites permet au navigateur de signaler les demandes d’identification du proxy pour n’importe quelle destination. L’extension répond uniquement à l’hôte et au port du proxy sélectionné, une fois par requête. Vérifiez vos informations en cas de refus. Chrome ne prend pas en charge cette méthode de connexion pour SOCKS5.

Le profil du navigateur enregistre ces informations. Pour garder le mot de passe dans l’application de bureau, utilisez **Passerelle locale** avec un port local privé sans mot de passe. Gardez ce port fermé aux autres appareils.

## Ce que voient les sites

Ouvrez **Ce que voient les sites** pour le fuseau horaire et les langues du navigateur. L’extension ne les modifie pas. **Vérifier IP et WebRTC** contacte `api64.ipify.org`. Le service voit l’IP de la requête de la page d’extension. En mode site, liste ou onglet, cette requête peut passer en direct, la page sélectionnée peut donc afficher une adresse différente.

La vérification WebRTC recherche des adresses locales sans serveur externe. Le navigateur peut afficher un nom en `.local` ou masquer les adresses. Un résultat vide ne garantit pas la protection. **Limiter WebRTC pendant la connexion** contrôle le réglage du navigateur pour tous les onglets. Décochez la case pour retirer la restriction de l’extension.

Firefox propose aussi **Désactiver WebRTC pendant la connexion. Les appels peuvent être interrompus.** Ce réglage s’applique à tous les onglets, y compris les exceptions. Il est décoché au départ. Décochez-le ou déconnectez-vous pour rétablir le réglage précédent. Chrome et Edge permettent à l’extension de limiter le trafic WebRTC sur UDP.

Si votre navigateur ne propose pas de réglage WebRTC, l’extension remplace cette case par une courte explication.

## À savoir

- **Ce navigateur uniquement.** L’extension ne modifie pas tout l’ordinateur et n’est pas un VPN système. Les autres programmes accèdent directement à Internet.
- **Serveurs d’inconnus.** Les proxys gratuits appartiennent à des inconnus. Leur propriétaire voit les sites que vous ouvrez. N’y saisissez pas de mots de passe et n’y ouvrez pas votre banque.
- **HTTPS uniquement.** Seules les adresses `https://` et `wss://` passent par un proxy gratuit. Les pages `http://` sans chiffrement sur les sites sélectionnés sont bloquées.
- **WebRTC.** Lorsque la case est cochée, l’extension règle `webRTCIPHandlingPolicy` sur `disable_non_proxied_udp` si le navigateur l’autorise. Si une règle du navigateur bloque ce réglage, WebRTC peut tout de même révéler votre adresse réelle.
- **Pays affichés.** Les pays proviennent de `proxies/countries.json` ou d’indications propres à chaque adresse. Le nombre total de proxys par pays ne suffit pas à lui seul pour identifier un proxy dans le pays choisi.
- **Stockage local.** Les réglages et les règles restent dans le navigateur. Les listes et les vérifications utilisent des services externes.

## Si ça n’a pas marché

- **Le mode développeur ne peut pas être activé.** La personne qui gère cet ordinateur l’a interdit, et l’extension ne peut pas y être chargée.
- **Aucun proxy fonctionnel trouvé.** L’extension a essayé jusqu’à 12 adresses, puis désactivé le proxy. Essayez un autre pays, cliquez sur **Actualiser la liste** ou réessayez plus tard.
- **Impossible de charger la liste de proxys depuis GitHub ou ses miroirs.** Ce réseau bloque GitHub et ses miroirs. Utilisez **Mon proxy** ou **Passerelle locale**.
- **Un proxy cesse de fonctionner en cours d’utilisation.** L’extension cherche un autre proxy gratuit de remplacement. Le badge affiche `...` pendant la recherche, `ON` quand la connexion fonctionne et `X` si la connexion initiale échoue. Si aucun remplacement ne fonctionne, `STOP` indique que le trafic du proxy principal est mis en pause. L’extension réessaie chaque minute. Les règles par pays et les exceptions continuent de s’appliquer. Cliquez sur **Se déconnecter** pour rétablir les réglages de votre navigateur. Votre propre proxy et la passerelle locale ne basculent jamais sur le serveur d’un inconnu.
- **Votre banque ou un site local ne fonctionne pas.** Ajoutez son domaine à **Contourner le proxy**, puis cliquez sur **Enregistrer**.
- **Votre proxy avec mot de passe ne fonctionne pas.** Vérifiez l’identifiant et le mot de passe, puis cliquez sur **Autoriser l’authentification du proxy**.
- **Vous avez besoin d’un VPN pour tout l’ordinateur.** Utilisez l’application Proxy Workbench pour ordinateur : [Ouvrir les sites bloqués en appuyant sur un bouton](connect.fr.md).

## Créer soi-même

Les archives sont créées à partir du dossier [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Si vous voulez les créer vous-même, prenez le code source et exécutez cette commande avec Python 3.11 ou une version plus récente. Si l’archive ne contient pas encore les nouveaux boutons, compilez à partir des sources actuelles.

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
