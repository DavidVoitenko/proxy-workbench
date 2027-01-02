---
layout: guide
lang: fr
title: "Ouvrir les sites bloqués sur un téléphone Android"
description: "Installez une application et appuyez sur un bouton. Ni ordinateur ni compte nécessaires."
entrance: open
order: 2
---

# Ouvrir les sites bloqués sur un téléphone Android

[English](phone-android.md)

Votre téléphone a sa propre application gratuite : Workbench VPN. Vous n’avez besoin ni d’ordinateur ni de compte. Elle est conçue pour les téléphones et [tablettes](tablet.fr.md) équipés d’Android 8 ou d’une version plus récente.

**Le bouton qu’il vous faut : Se connecter**

## Que faire

1. Sur votre téléphone, ouvrez la [page de téléchargement](https://proxyworkbench.com/download.fr.html#android) et touchez le fichier Android, `.apk`. Téléchargez-le uniquement depuis cette page, jamais depuis une messagerie. Le fichier principal (`ARM64`) convient à presque tous les téléphones. Il ne s’installe pas ? Voir [quoi faire](#does-not-install).
2. Ouvrez le fichier. Android vous demande si le navigateur peut installer des applications. Autorisez-le, puis touchez **Installer**.
3. Ouvrez **Workbench VPN**, touchez **Commencer**, puis **Se connecter**. L’application vous parle des serveurs appartenant à des inconnus : touchez **Compris, se connecter**. Si vous ne voulez pas que vos sites passent par eux, touchez plutôt **Sans serveurs gérés par des inconnus**.
4. Android vous avertit que l’application peut surveiller votre trafic. C’est le message affiché pour tous les VPN, car tout le trafic passe par eux. Le propriétaire d’un serveur gratuit peut voir les sites que vous ouvrez. Si cela vous convient, acceptez.
5. Quand **Connecté** s’affiche, ouvrez le site qui ne s’ouvrait pas.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN sur un téléphone : connecté, avec le pays et la vitesse" width="260">

**À savoir.** Les serveurs gratuits appartiennent à des inconnus. Leur propriétaire peut voir les sites que vous ouvrez. Vous pouvez y consulter des sites et regarder des vidéos, mais évitez d’y saisir des mots de passe ou d’ouvrir votre banque. Quand l’application utilise une méthode sans serveur, votre fournisseur d’accès voit encore les sites que vous ouvrez.

## Ce que l’application peut aussi faire

<p><img src="../assets/screenshots/open/android-countries.webp" alt="La page Pays : le plus rapide et la liste, des barres montrent à quelle vitesse chaque pays répond" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="La page Mon serveur ou proxy avec le bouton Vérifier et se connecter" width="260"></p>

- **Choisir un autre pays.** Touchez **Pays** en bas, puis faites votre choix. Au départ, le réglage est **Le plus rapide**. [En savoir plus](choose-country.fr.md)
- **Pour quoi faire.** Touchez **Usage : tout** sous le pays sur la page principale, puis choisissez **Tout**, **Vidéo** (priorité aux serveurs les plus rapides), **Appels** (voix stable), **Jeux** (réponse la plus rapide) ou **IA** (les services de **Pour les services d’IA**). L’application compare plusieurs serveurs. Sur le réseau mobile, le test de vitesse pour la vidéo, limité à 1 Mo par serveur, attend que vous le lanciez. Votre choix est conservé quand l’application change de serveur. Si aucun serveur ne convient, elle se connecte comme d’habitude et vous l’indique.
- **Ce serveur est-il correct ?** Touchez **Plus → Vitesse et adresse**, puis **Vérifier**. [Explication des mots](check-connection.fr.md)
- **Ce qui s’ouvre avec ce serveur.** Touchez **Plus**, puis **Sites accessibles**. L’application teste YouTube, Telegram, Instagram, les services d’IA et d’autres sites. Touchez-en un qui ne s’est pas ouvert pour que l’application cherche un serveur qui l’ouvre.
- **Protection.** Touchez **Plus**, puis **Protection**. Choisissez **Standard** (un serveur), **Cloisonnée** (un serveur avec Cloudflare WARP derrière lui : le propriétaire du serveur ne voit pas les sites que vous consultez et Cloudflare ne voit pas votre adresse) ou **Double** (deux serveurs dans deux pays). [En savoir plus](../vpn/double-protection.md)
- **Réseaux où seuls les sites autorisés s’ouvrent.** Touchez **Plus**, puis **Réseaux restreints**. Vous voyez si le réseau est de ce type et si la réserve de serveurs est prête. [En savoir plus](allowed-sites-only.fr.md)
- **Partager avec un téléviseur ou une console.** Lorsque vous êtes connecté via un serveur, touchez **Partager le VPN avec un téléviseur** sur la page principale (ou **Plus**, puis **Partager le VPN**) pour partager le VPN du téléphone en Wi-Fi ou via votre point d’accès avec une PlayStation, une Switch, un ordinateur portable, une tablette ou un téléviseur doté d’un menu proxy. [Pourquoi un point d’accès classique contourne le VPN](android-hotspot-vpn.fr.md) · [En savoir plus](tv-console-router.fr.md)
- **Laisser la banque en dehors du VPN.** Touchez **Plus**, puis **Applications utilisant le VPN**, et désactivez la banque dans la liste. Toutes les applications du téléphone y figurent et la recherche permet de les trouver par leur nom.
- **Android Auto, messages, appels Wi-Fi et paiements.** Ils cessent souvent de fonctionner quand un VPN est actif. Après la connexion, la page principale vous demande une fois s’il faut les laisser en dehors du VPN : touchez **Laisser hors du VPN**. Avec **Seulement les sites bloqués**, ils passent automatiquement en dehors. [Quoi exactement et quand](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Jeux et appels.** Touchez **Plus**, puis **Jeux et appels**. Vous voyez le temps de réponse du serveur et les paquets perdus pour les appels et les jeux, pouvez chercher un serveur avec une latence plus faible et moins de pertes, et laisser uniquement un jeu choisi utiliser le VPN. Un VPN réduit rarement la latence ; il aide quand un jeu ou ses serveurs sont bloqués.
- **Votre propre proxy.** Touchez **Plus**, puis **Mon serveur ou proxy**. Collez la ligne du vendeur et touchez **Vérifier et se connecter**. [En savoir plus](own-proxy.fr.md)
- **ChatGPT et autres services d’IA.** Touchez **Plus**, puis **Pour les services d’IA**. Choisissez ceux dont vous avez besoin ; l’application cherche un serveur qu’ils acceptent. [En savoir plus](ai-services.fr.md)
- **Activer la connexion automatiquement.** Touchez **Plus**, puis **Activer automatiquement**. La page présente trois étapes dans les réglages Android.
- **Activer la connexion sur un Wi-Fi inconnu.** Dans **Plus → Activer automatiquement → Activer sur un Wi-Fi inconnu** (désactivé par défaut), le VPN se connecte automatiquement sur tout Wi-Fi qui n’est pas marqué **C’est chez moi**, en reprenant vos derniers choix de pays, de protection et de sites. Les réseaux mobiles ont leur propre interrupteur. Les réseaux sont reconnus sans autorisation de localisation ni nom du Wi-Fi ; si vous changez de routeur, marquez de nouveau **C’est chez moi**. Si vous désactivez le VPN manuellement, il reste désactivé jusqu’au changement de réseau. Sur un Wi-Fi avec une page de connexion, il attend que vous vous connectiez. Quand l’application est fermée, le VPN permanent d’Android est plus fiable ; sans restriction de batterie, l’application peut aussi démarrer en arrière-plan. Si Android l’en empêche, une notification avec un bouton **Se connecter** s’affiche.
- **Pause et désactivation automatique.** Une fois connecté, touchez **Pause** pour désactiver le VPN pendant 5 minutes, 15 minutes ou 1 heure, puis le réactiver automatiquement. Vous pouvez aussi choisir **Désactiver dans une heure**.
- **Boutons de la notification.** Une fois connecté, la notification affiche **Déconnecter**, **Autre serveur** et **Pause** (15 minutes). Sur un téléphone verrouillé, **Déconnecter** et **Pause** nécessitent votre code PIN ou votre empreinte digitale (Android 12 et versions ultérieures).
- **Widget d’écran d’accueil.** Ajoutez le bouton 2 × 1 depuis **Plus → Activer automatiquement → Ajouter un bouton à l’écran d’accueil** pour voir l’état du VPN et l’activer ou le désactiver.
- **Pays récents.** Sur la page principale, touchez l’un des drapeaux des trois derniers pays pour vous y connecter. Faites un appui long pour le retirer.
- **Donner l’application à un proche.** Touchez **Plus**, puis **Partager l’application**. Le code nécessite internet sur l’autre téléphone. Sans internet, touchez **GitHub ne s’ouvre pas ?** sur la même page, puis **Partager par Wi-Fi** ou **Envoyer en fichier**.
- **Transférer sur un autre téléphone.** Touchez **Plus**, puis **Transférer sur un autre téléphone** (ou **J’ai déjà cette application** sur la première page d’une nouvelle installation). Voir ci-dessous.
- **Toujours masquer votre adresse.** Touchez **Plus → Pour les utilisateurs avertis → Sites utilisant le VPN**, puis activez **Toujours masquer mon adresse**. Les sites s’ouvrent alors uniquement par un serveur. Si Android ferme l’application, ils voient de nouveau votre adresse. **Bloquer les connexions sans VPN** dans les réglages VPN d’Android empêche cela.
- **Tout va bien ?** Touchez **Plus → Aide → Tout va bien ?** pour vérifier le téléphone, le réseau et l’application en une seule fois, puis copier un rapport sans données personnelles. [En savoir plus](it-does-not-work.fr.md#health)
- **Obtenir les nouvelles versions.** L’application se met à jour toute seule. Android vous demande parfois de confirmer. Tout se trouve sous **Plus → Pour les utilisateurs avertis → Mise à jour** (et sous **Plus → Mise à jour** lorsqu’une mise à jour est prête).
- **Proxys gratuits pour une autre application.** Touchez **Plus**, puis **Proxys gratuits**. [En savoir plus](find-free-proxies.fr.md#sur-un-téléphone-android)
- **Une application discrète.** Sous **Plus → Une application qui passe inaperçue**, vous pouvez choisir une icône et un nom neutres sur l’écran d’accueil (Calculatrice, Notes, Météo ou Horloge), activer un verrouillage avec le code PIN, le schéma, l’empreinte ou le visage de votre téléphone, ou toucher **Tout effacer** pour supprimer les données enregistrées et fermer l’application. Android conserve tout de même le vrai nom dans ses réglages, l’icône VPN dans la barre d’état pendant la connexion et la notification exigée par le système.
- **Votre langue.** L’application parle 24 langues et suit celle du téléphone. **Plus → Langue et thème** ne change que l’application.

**Après l’installation.** Retirez l’autorisation accordée à l’étape 2 : dans les réglages du téléphone, cherchez « applications inconnues », choisissez votre navigateur et désactivez l’autorisation.

**Ce que l’application peut faire.** Appareil photo : uniquement pour scanner un code, avec l’accord d’Android. Verrouillage du téléphone : uniquement lorsque vous activez le verrouillage de l’application. Installer des applications : uniquement ses propres mises à jour. Elle ne demande pas vos contacts, votre position, vos fichiers ni vos messages.

Ouvrez **Plus → Téléphone → Réglages du téléphone**. Chaque option peut y être désactivée.

- **Vue simple** ne laisse qu’un seul grand bouton. Touchez **Toutes les fonctions** pour revenir.
- **Mémoriser un serveur par réseau** essaie d’abord le dernier serveur qui a fonctionné. Désactiver cette option efface les choix enregistrés.
- Sous **Sur la route**, vérifiez la liste avant d’autoriser **Cartes et musique hors du VPN**. Ces applications voient votre adresse IP. Laissez l’interrupteur désactivé pour conserver vos règles habituelles. Une protection plus forte reste prioritaire.
- **Économiser les données** reporte les mises à jour automatiques au retour du Wi-Fi. Touchez **Mettre à jour les listes maintenant** pour vérifier tout de suite.
- Pour Tasker, autorisez d’abord l’accès VPN dans Android, puis activez **Autoriser Tasker à contrôler le VPN** et copiez le code avant de quitter l’écran. Désactivez l’option pour révoquer l’accès.

## Transférer sur un autre téléphone

Une seule étape transfère vos serveurs personnels et leurs noms, le pays et le niveau de protection choisis, les serveurs favoris et masqués, les règles pour les applications et les sites, la rotation, la langue et le thème. Les listes publiques, résultats des vérifications, journaux et appareils enregistrés (y compris Cloudflare) restent sur l’ancien téléphone.

1. Sur l’ancien téléphone, ouvrez **Plus → Transférer sur un autre téléphone** (également accessible depuis **Plus → Aide**), touchez **Envoyer depuis ce téléphone**, puis choisissez **Code à l’écran**, **Fichier** ou **Par Wi-Fi sans internet**. L’application crée une phrase à usage unique et ne l’affiche qu’une fois.
2. Sur le nouveau téléphone, touchez **J’ai déjà cette application** sur la première page (ou ouvrez **Plus → Transférer sur un autre téléphone → Transférer vers ce téléphone**), puis scannez le code ou ouvrez le fichier et saisissez la phrase.
3. Lisez ce qui sera transféré, puis choisissez **Tout remplacer sur ce téléphone** ou **Ajouter à l’existant**. Rien ne se connecte automatiquement après le transfert.

N’envoyez jamais le fichier avec sa phrase. Une ancienne version de l’application refuse poliment les codes de transfert plus récents. Le même fichier `.pwopen` peut aussi être ouvert dans le programme pour ordinateur : il importe vos serveurs personnels et ignore les réglages du téléphone sans afficher d’erreur.

<a id="does-not-install"></a>

## Le fichier ne s’installe pas

Regardez ce qu’affiche le téléphone.

- **« Un problème est survenu lors de l'analyse du package ».** Le plus souvent, le téléphone est trop ancien. Ouvrez **Paramètres**, puis **À propos du téléphone** : il faut Android 8 ou une version plus récente. L’application ne fonctionnera pas sur une version plus ancienne, mais le téléphone peut [passer par un ordinateur](tv-console-router.fr.md). Si la version d’Android convient, le téléchargement est incomplet : supprimez le fichier et téléchargez-le de nouveau.
- **« L'application n'a pas été installée, car elle est incompatible avec votre téléphone ».** Ce n’est pas le bon fichier. Sur la [page de téléchargement](https://proxyworkbench.com/download.fr.html#android), touchez le gros bouton : ce fichier convient à presque tous les téléphones. S’il ne s’installe pas non plus, et que le téléphone est ancien ou que c’est une box TV, ouvrez les autres fichiers sous le bouton et prenez `ARMv7`. Pour un Chromebook ou un émulateur, il faut `x86-64`.
- **« L'application n'a pas été installée, car le package est en conflit avec un package déjà présent ».** Le téléphone a déjà un Workbench VPN venant d’un autre endroit. Désinstallez-le et installez le fichier depuis notre page.
- **Un téléphone Samsung vous empêche d’installer ou de mettre à jour.** Sa protection Auto Blocker bloque l’installation. Ouvrez **Paramètres**, puis **Sécurité et confidentialité**, puis **Auto Blocker**. Désactivez-la, installez l’application, puis réactivez-la.
- **Le téléphone indique que cette source n’est pas autorisée à installer des applications.** Touchez **Paramètres** dans ce message et autorisez le navigateur à installer. Ensuite, retirez cette autorisation.
- **Le téléphone vous fait attendre ou bloque une application venue de l’extérieur du magasin.** Vous pouvez [installer sur le téléphone par câble](#by-cable) depuis Proxy Workbench sur un ordinateur via USB.
- **Espace insuffisant.** Libérez au moins 200 Mo.

Rien n’a fonctionné ? [Écrivez-nous](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose) : le modèle du téléphone, la version d’Android et le message affiché à l’écran.

<a id="by-cable"></a>

## Installer sur le téléphone par câble

Google a introduit la [vérification des développeurs Android](https://developer.android.com/developer-verification) (déploiement initial en 2026 dans certaines régions, puis élargi à l’échelle mondiale en 2027). Quand Android demande de vérifier un fichier `.apk` ne provenant pas de Google Play, vous avez deux options :

1. Si Android propose le parcours d’installation avancé pour les applications non vérifiées, effectuez la configuration unique dans les Options pour les développeurs (y compris son délai d’attente) et installez le fichier `.apk` depuis notre page de téléchargement. Vérifiez toujours le SHA-256 à cet endroit et ne désactivez jamais les avertissements contre les logiciels malveillants.
2. Pour installer par câble USB depuis un ordinateur sans ce délai d’attente, suivez les étapes ci-dessous. Google continue d’autoriser l’installation USB via `adb` comme auparavant.

Dans Proxy Workbench sur votre ordinateur, ouvrez **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur → Téléphone Android**, puis appuyez sur **Installer sur le téléphone par câble**. La fiche surveille le téléphone et indique à quelle étape vous vous trouvez.

1. **Branchez le téléphone avec le câble.** Utilisez un câble USB de données, pas seulement de charge.
2. **Activez le débogage USB.**
   - **Android :** **Paramètres → À propos du téléphone** → appuyez 7 fois sur **Numéro de build** → retour dans **Paramètres → Système → Options pour les développeurs** → activez **Débogage USB**.
   - **Samsung :** **Paramètres → À propos du téléphone → Informations sur le logiciel** → appuyez 7 fois sur **Numéro de build**, puis **Options pour les développeurs → Débogage USB** (désactivez **Auto Blocker** dans **Sécurité et confidentialité** si Samsung bloque l’installation).
   - **Xiaomi :** **Paramètres → À propos du téléphone** → appuyez 7 fois sur **Version de l’OS**, puis **Paramètres supplémentaires → Options pour les développeurs** → activez **Débogage USB** et **Installer via USB**.
3. **Autorisez cet ordinateur sur le téléphone.** Déverrouillez l’écran et touchez **Autoriser** quand le téléphone demande l’autorisation pour le débogage USB.
4. **Appuyez sur Installer.** Le programme demande au téléphone le type de processeur, télécharge l’APK correspondant uniquement après votre clic, et vérifie à la fois le SHA-256 et le certificat de signature du projet.

Si l’ordinateur ne dispose pas d’Android Platform Tools (`adb`), la fiche affiche le lien officiel de Google ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). Téléchargez le fichier ZIP, décompressez-le dans votre dossier **Téléchargements** pour que `platform-tools` s’y trouve, puis appuyez sur **Revérifier** (ou placez `platform-tools` dans le dossier standard du SDK Android : `%USERPROFILE%\AppData\Local\Android\Sdk\` sous Windows, `~/Library/Android/sdk/` sous macOS, `~/Android/Sdk/` sous Linux). Le programme ne télécharge jamais `adb` sans vous le dire.

Le téléphone doit avoir Android 8 ou une version plus récente. Si la même version ou une version plus récente est déjà installée, la fiche vous l’indique. Une copie signée par quelqu’un d’autre n’est jamais supprimée automatiquement. Une fois l’application installée et ouverte sur le téléphone, désactivez de nouveau **Débogage USB** dans **Options pour les développeurs**.

## Si ça n’a pas marché

- **Le téléphone vous avertit au sujet du fichier.** « Développeur inconnu » est un message courant pour une application installée en dehors du magasin. Si le téléphone signale un virus ou dit que l’application est dangereuse, arrêtez-vous et ne désactivez pas la protection.
- **« Échec de la connexion ».** Touchez **Réessayer**. Si le bouton **Choisir un autre réseau** s’affiche, essayez-le.
- **Un site ne s’ouvre pas.** Touchez **Plus**, puis **Un site ne s’ouvre pas ?** Saisissez son adresse.
- **Un autre VPN est actif.** Android n’en autorise qu’un seul. Désactivez l’autre.
- **Android Auto ne démarre pas, ou les chats RCS et les appels Wi-Fi n’arrivent pas.** Touchez **Plus**, puis **Applications utilisant le VPN**, et désactivez **Android Auto** ou **SMS, chats RCS et appels Wi-Fi** au-dessus de la liste. [En savoir plus](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay ou une banque demande une vérification supplémentaire ou bloque le compte.** Ne vous y connectez pas via un serveur gratuit. Activez [**Banques, paiements et comptes vendeur**](../phone/phone-extras.md#banks-payments-and-seller-accounts), et ces sites passeront en dehors.
- **Une application manque dans la liste.** Activez **Afficher les applications système** au-dessus ou saisissez son nom. [En savoir plus](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Seuls quelques sites s’ouvrent, comme les banques.** Consultez [Seuls les sites autorisés s’ouvrent](allowed-sites-only.fr.md).

## Pour les utilisateurs avertis

- **Changer d’adresse automatiquement.** Dans **Plus → Pour les utilisateurs avertis → Changer d’adresse automatiquement**, choisissez un intervalle de 10, 30 ou 60 minutes. L’application cherche un autre serveur en parallèle de la connexion et ne bascule que s’il fonctionne.
- **Votre propre serveur.** Le champ sous **Plus → Mon serveur ou proxy** accepte aussi ses liens, comme `vless://…`. [Votre propre serveur](i-have-a-key.fr.md)
- **Récupérer les serveurs de votre ordinateur.** Sur l’ordinateur, appuyez sur **Toutes les méthodes et réglages**, puis sur **Connecter un téléphone, une télé, une console ou un routeur**, choisissez **Android** et présentez le code à l’appareil photo : il transfère l’application. Appuyez sur **L’application est installée**. Dans l’application, scannez le code suivant, celui de vos serveurs : **Plus → Mon serveur ou proxy → Scanner un code QR**.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
