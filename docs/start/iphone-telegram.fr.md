---
layout: guide
lang: fr
title: "Configurer le VPN sur iPhone via Telegram"
description: "Obtenez un profil ou un code QR depuis un bot, ouvrez la page de configuration dans Safari ou ajoutez un serveur partagé par un proche."
entrance: open
order: 14.8
---

# Configurer le VPN sur iPhone via Telegram

[Telegram · @ProxyWorkbenchBot](https://t.me/ProxyWorkbenchBot)

[English](iphone-telegram.md)

Ouvrez la [Mini App](https://t.me/ProxyWorkbenchBot?startapp), ou envoyez `/start` et touchez **iPhone**. La commande `/iphone` ouvre directement la fiche. Si Telegram est inaccessible, ouvrez la [page iPhone](https://proxyworkbench.com/iphone.fr.html) dans Safari.

## VPN gratuit en trois étapes

1. Touchez **1. Installer l’application**. Installez l’application gratuite **sing-box** depuis l’App Store.
2. Revenez dans Telegram et touchez **2. Ajouter à sing-box**. Si la page reste dans Telegram, ouvrez le menu du navigateur et choisissez **Ouvrir dans Safari**. Touchez **Ajouter à sing-box**, autorisez Safari à ouvrir l’application et confirmez l’importation. Dans sing-box, touchez **Import**, puis **Create**.
3. La première fois, touchez **Install Network Extension** dans sing-box, puis **Autoriser**, et saisissez le code de votre iPhone. Sélectionnez le nouveau profil et touchez ▶︎. L’application change de serveur automatiquement. Utilisez le même interrupteur pour désactiver le VPN.

Dans la Mini App, touchez les numéros des étapes pour les marquer comme terminées. Le bouton vert ouvre l’étape suivante. Activez le VPN dans sing-box.

**Besoin d’un pays précis ?** Avant l’étape 2, touchez **Choisissez un pays** ou envoyez `/country`. Les pays aux temps de réponse les plus courts lors de la dernière vérification apparaissent en premier. Le nombre à côté de chaque pays indique combien de serveurs ont répondu. Saisissez un nom ou un code de pays. Sélectionnez le pays, puis touchez **Ajouter à sing-box**. Pour effacer votre choix, sélectionnez **Tous les pays**. Dans la Mini App, touchez une étoile pour enregistrer un favori sur cet appareil. Touchez-la de nouveau pour le retirer.

Le bot affiche le nombre de serveurs ayant répondu et depuis combien de temps ils ont été vérifiés, à l’heure UTC de la vérification. Le [profil](iphone-auto-switch.fr.md) contient une sélection de serveurs. Si la liste date de plus d’un jour, actualisez-la. Si un pays disparaît, choisissez-en un autre ou réessayez plus tard.

**Vous configurez un autre téléphone ?** Touchez **QR** sur la fiche iPhone. Sur l’autre téléphone, scannez le code avec l’appareil photo ou, dans sing-box, choisissez **New Profile** → **Scan QR Code**. Vous pouvez aussi ajouter l’adresse indiquée en légende comme profil distant : `iphone.json` pour tous les pays ou `servers/CC.json` pour un seul pays.

**Ça ne marche pas ?** Touchez **Ça ne marche pas ?** ou envoyez `/help`, puis essayez une étape à la fois. Consultez le [guide](it-does-not-work.fr.md) ou essayez [d’autres applications sur iPhone](iphone-without-computer.fr.md).

Utilisez `/check` pour comparer les adresses. Touchez la première ligne avant de vous connecter, activez le VPN dans sing-box et vérifiez la seconde ligne. Un simple changement d’adresse ne prouve pas qu’un VPN est actif. La commande `/proxy` propose un proxy réservé à Telegram. Confirmez-le dans Telegram. Pour le désactiver, ouvrez les réglages proxy de Telegram.

**En parler à un proche** ouvre le sélecteur de discussion. La fiche contient uniquement un lien public vers le bot : vous choisissez le destinataire et confirmez avant d’envoyer. Pour les autres appareils, utilisez `/android` et `/desktop`.

**Où trouver le canal ?** Les actualités et les nouvelles versions sont publiées sur le canal Telegram [@ProxyWorkbench](https://t.me/ProxyWorkbench). Ce n’est pas le bot : le bot sert à configurer la connexion, le canal publie uniquement des actualités. Touchez **Actus du canal** sur le premier écran du bot (à côté de **Site web**) ou à côté de **En parler à un proche** après **Ça marche**. Dans la Mini App, ouvrez **Aide** et cherchez **Retrouvez-nous en ligne**. La commande `/links` affiche le canal, le [site web](https://proxyworkbench.com/), GitHub, YouTube, TikTok et Instagram. Un lien ne s’ouvre que lorsque vous le touchez.

## Utiliser le serveur d’un proche

Le propriétaire d’un bot privé vous donne une invitation séparée à usage unique. Dans une conversation privée, saisissez `/start`, une espace et ce code. Copiez le lien du serveur dans la réponse. Dans Karing, choisissez **Add Profile** puis **Import From Clipboard**, ou scannez le code QR dans l’application depuis un autre écran. Ce lien contient déjà la clé : gardez-le confidentiel et ne le collez sur aucun site web.

Le bot fonctionne tant que l’ordinateur du propriétaire reste allumé, pendant 8 heures au maximum. Envoyez `/stop` pour renoncer à l’accès : vous ne recevrez plus de réponses contenant des serveurs. Seul le propriétaire du serveur peut révoquer une clé déjà reçue. Pour héberger votre propre bot, consultez le [guide du propriétaire](../../packaging/community/telegram-bot.md).

## Confidentialité et aide

- Des inconnus gèrent les serveurs gratuits. Ils peuvent voir quels sites vous consultez. Évitez les mots de passe et les opérations bancaires via ces serveurs.
- Ce bot fonctionne sur les serveurs de Telegram. Il utilise votre numéro de discussion et votre langue pour répondre et conserve un compteur de requêtes pendant une minute. Une fois que vous touchez **Ça marche**, le menu de discussion s’en souvient pour ne plus demander d’étoile. Le bot ne conserve aucun journal de conversation.
- La Mini App charge le script Telegram Web App depuis `telegram.org` et lit les listes de serveurs depuis GitHub, qui voit votre adresse IP. Cloudflare ne la voit que lorsque vous touchez **Vérifier**. Les résultats restent uniquement dans la mémoire de la fenêtre ouverte. Le bot ne demande jamais votre numéro de téléphone, votre mot de passe ni votre code de connexion.
- Si Telegram ne s’ouvre pas, utilisez [Safari](https://proxyworkbench.com/iphone.fr.html) ou le [guide du proxy gratuit pour Telegram](free-telegram-proxy.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
