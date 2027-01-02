---
layout: guide
lang: fr
title: "Un VPN gratuit sur iPhone sans ordinateur"
description: "Ajoutez en un geste notre liste ouverte de serveurs à une application gratuite de l’App Store pour ouvrir les sites bloqués sur iPhone ou iPad."
entrance: open
order: 14
---

# Un VPN gratuit sur iPhone sans ordinateur

[English](iphone-without-computer.md)

Nous n’avons pas notre propre application sur l’App Store. Installez l’application gratuite sing-box et ajoutez notre profil, ou utilisez le VPN intégré. Les serveurs publics sont gérés par d’autres personnes ; nous n’en sommes pas responsables.

[sing-box · Profil avec options](iphone-auto-switch.fr.md) · [Sans application ni App Store](iphone-built-in-vpn.fr.md) · [Ajouter Proxy Workbench à l’écran d’accueil](iphone-home-screen.fr.md)

## sing-box

Ouvrez la [page du VPN pour iPhone](https://proxyworkbench.com/iphone.fr.html) dans Safari.

1. Touchez **Installer sing-box depuis l’App Store**. Si l’application est déjà installée, passez à l’étape suivante.
2. Gardez **Tous les pays** ou touchez **Choisir un pays**. Touchez **Ajouter à sing-box**, puis **Ouvrir** et confirmez l’importation. Dans sing-box, touchez **Import**, puis **Create**.
3. La première fois, touchez **Install Network Extension** dans sing-box, puis **Autoriser**, et saisissez le code de votre iPhone. Sélectionnez le nouveau profil et touchez ▶︎. Sur la page de configuration, touchez **Vérifier le VPN**.

Pour arrêter, désactivez le VPN dans sing-box. S’il se reconnecte, désactivez **Connexion à la demande** dans les réglages VPN.

[Votre iPhone : la solution adaptée](iphone.fr.md) · [VPN pour tablette : Android et iPad](tablet.fr.md)

Des inconnus gèrent ces serveurs et voient les sites que vous ouvrez. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via ces serveurs.

## Configurer avec Hiddify

1. Installez **Hiddify Proxy & VPN** depuis l’[App Store](https://apps.apple.com/app/id6596777532), développeur Holistic Resilience. L’application est gratuite et nécessite iOS ou iPadOS 15.5 ou une version plus récente.
2. Ouvrez Hiddify. Au premier lancement, choisissez le pays où vous vous trouvez sous **Région** (Region), ou **Autre** (Other) s’il n’y figure pas, puis touchez **Commencer** (Start).
3. Sur l’iPhone, ouvrez la [page des serveurs](https://proxyworkbench.com/servers.fr.html) et faites défiler jusqu’au tableau **Pays**. Touchez **Hiddify** sur la ligne de n’importe quel pays sauf le vôtre et autorisez l’ouverture de l’application.
4. Hiddify demande **Ajouter un profil ?** (Add profile?). Touchez **OK** et attendez que la liste soit ajoutée.
5. Touchez le grand bouton rond **Appuyez pour vous connecter** (Tap to connect). Hiddify choisit automatiquement le serveur le plus rapide.
6. L’iPhone demande l’autorisation d’ajouter une configuration VPN : touchez **Autoriser**, puis saisissez le code de votre iPhone. Vous n’aurez à le faire qu’une seule fois.
7. Attendez que **Connecté** (Connected) s’affiche et ouvrez le site qui ne s’ouvrait pas.

Pour désactiver le VPN, touchez le même grand bouton. Les serveurs gratuits cessent vite de fonctionner. Si les sites ne s’ouvrent plus, touchez le bouton à deux flèches sur la carte du profil pour que Hiddify récupère une liste à jour.

## Si Hiddify n’est pas dans votre App Store

La disponibilité des applications dépend du pays de votre compte Apple. Si Hiddify est absent, utilisez **Karing** (développeur Supernova Nebula LLC, gratuit, iOS ou iPadOS 15.0 ou une version plus récente).

1. Installez [Karing](https://apps.apple.com/app/id6472431552) depuis l’App Store. Ouvrez ensuite la [page des serveurs](https://proxyworkbench.com/servers.fr.html) et touchez **Copier le lien** sur la ligne du pays souhaité.
2. Ouvrez Karing et touchez **Accepter et continuer** (Accept & Continue). Choisissez votre langue et touchez **Suivant** (Next) en haut à droite. Sous **Pays ou région** (Country Or Region), choisissez le lieu où vous vous trouvez. Touchez ensuite **Suivant**, puis **Terminé** (Done) sur le dernier écran, sans rien modifier d’autre. Le menu d’ajout d’une liste s’ouvre tout seul.
3. Touchez **Importer depuis le presse-papiers** (Import From Clipboard) et autorisez le collage si l’iPhone le demande.
4. Sur l’écran **Ajouter un lien de profil** (Add Profile Link), l’adresse est déjà remplie. Si **Remarque** (Remark) est vide, saisissez-y n’importe quel nom. Touchez la coche en haut à droite, attendez **Ajouté avec succès** (Added successfully) et touchez **OK**.
5. Touchez la flèche en haut à gauche pour revenir à l’écran principal, puis le bouton rond avec le bouclier rouge en bas. L’iPhone demande l’autorisation d’ajouter une configuration VPN : touchez **Autoriser** et saisissez le code de votre iPhone.
6. Quand le bouclier devient vert, ouvrez le site qui ne s’ouvrait pas.

Pour désactiver le VPN, touchez le même bouclier. Karing met à jour la liste automatiquement toutes les 12 heures.

## Si ça n’a pas marché

- **Le lien Hiddify sur la page des serveurs n’ouvre rien.** Touchez **Copier le lien** sur la même ligne. Puis, dans Hiddify, touchez **+** en haut à droite et **Presse-papiers** (Clipboard). Si l’iPhone vous demande d’autoriser le collage, autorisez-le.
- **L’application indique qu’elle n’a pas pu ajouter le profil.** À côté de **Copier le lien** sur la page des serveurs se trouve un lien **miroir** contenant la même liste à une autre adresse. Maintenez le doigt dessus, copiez le lien et ajoutez-le plutôt dans l’application.
- **La connexion tourne en boucle, ou elle fonctionnait avant et ne marche plus.** Les serveurs gratuits de votre liste ne fonctionnent peut-être plus ; récupérez une liste à jour. Dans Hiddify, touchez le bouton à deux flèches sur la carte du profil. Dans Karing, ouvrez **Mes profils** (My Profiles) et touchez le nuage avec une flèche. Aucun changement ? Copiez le lien d’un autre pays et ajoutez-le de la même manière. Dans Karing, saisissez un autre nom dans **Remarque** (Remark) pour ce profil.
- **Le VPN est connecté, mais un site ne s’ouvre pas.** Choisissez vous-même un autre serveur. Dans Hiddify, touchez la carte du serveur sous le grand bouton. Dans Karing, touchez la ligne du serveur tout en bas.
- **Ni Hiddify ni Karing ne sont dans votre App Store.** La disponibilité dépend du pays de votre compte Apple. Si vous avez accès à un ordinateur, essayez les [trois méthodes avec un ordinateur](phone-iphone.fr.md), dont une sans aucune application.
- **L’application demande de l’argent.** Hiddify Proxy & VPN et Karing sont toutes les deux gratuites. Vérifiez le nom du développeur dans l’App Store (Holistic Resilience pour Hiddify, Supernova Nebula LLC pour Karing) : il existe des imitations.

Voir aussi : [profil VPN qui change de serveur tout seul](iphone-auto-switch.fr.md) · [tableau des cinq applications gratuites](iphone-apps.fr.md) · [guide pour ancien iPhone](iphone-old.fr.md) · [aide après une mise à jour iOS](iphone-after-update.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
