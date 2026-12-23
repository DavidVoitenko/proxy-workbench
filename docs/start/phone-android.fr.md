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

Votre téléphone a sa propre application gratuite : Workbench VPN. Vous n’avez besoin ni d’ordinateur ni de compte. Elle fonctionne sur les téléphones équipés d’Android 10 ou d’une version plus récente.

> **L’application est récente.** Elle a été testée sur un émulateur avec Android 10 et 14, et a fonctionné sur un vrai téléphone. Personne ne l’a encore essayée sur un réseau soumis à de vrais blocages. Elle risque de ne pas fonctionner sur le vôtre. Vous pouvez la supprimer quand vous voulez.

**Le bouton qu’il vous faut : Se connecter**

## Que faire

1. Sur votre téléphone, ouvrez la [page de téléchargement](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et touchez le fichier Android. Son nom se termine par `.apk`. Téléchargez-le uniquement depuis cette page, jamais depuis une messagerie.
2. Ouvrez le fichier téléchargé. Android vous demande si le navigateur peut installer des applications. Autorisez-le, puis touchez **Installer**.
3. Ouvrez **Workbench VPN**, touchez **Commencer**, puis **Se connecter**.
4. L’application vous demande si elle peut essayer des serveurs gratuits. Touchez **Compris, se connecter** ou **Sans serveurs tiers**.
5. Android vous avertit que l’application peut surveiller votre trafic. C’est le message affiché pour tous les VPN. Acceptez.
6. Quand **Connecté** s’affiche, ouvrez le site qui ne s’ouvrait pas.
7. Retirez l’autorisation accordée à l’étape 2 : dans les réglages du téléphone, cherchez « applications inconnues », choisissez votre navigateur et désactivez l’autorisation.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN sur un téléphone : connecté, avec le pays et la vitesse" width="260">

**À savoir.** Les serveurs gratuits appartiennent à des inconnus. Leur propriétaire peut voir les sites que vous ouvrez. Vous pouvez y regarder des sites et des vidéos, mais évitez d’y saisir des mots de passe ou d’ouvrir votre banque. Quand l’application utilise une méthode sans serveur, votre fournisseur d’accès voit encore les sites que vous ouvrez.

## Ce que l’application peut aussi faire

<p><img src="../assets/screenshots/open/android-countries.webp" alt="La page Pays : le plus rapide et la liste, des barres montrent à quelle vitesse chaque pays répond" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="La page Mon proxy avec le bouton Vérifier et se connecter" width="260"></p>

- **Choisir un autre pays.** Touchez **Pays** en bas, puis faites votre choix. Au départ, le réglage est **Le plus rapide**.
- **Laisser la banque en dehors du VPN.** Touchez **Plus**, puis **Applications utilisant le VPN**, et désactivez la banque dans la liste.
- **Votre propre proxy.** Touchez **Plus**, puis **Mon proxy**. Collez la ligne du vendeur et touchez **Vérifier et se connecter**. [En savoir plus](own-proxy.fr.md).
- **ChatGPT et autres services d’IA.** Touchez **Plus**, puis **Pour les services d’IA**. Choisissez ceux dont vous avez besoin ; l’application cherche un serveur qu’ils acceptent. [En savoir plus](ai-services.fr.md).
- **Activer la connexion automatiquement.** Touchez **Plus**, puis **Activer automatiquement**.
- **Donner l’application à un proche.** Touchez **Plus**, puis **Partager l’application**. Le code nécessite internet sur l’autre téléphone. Sans internet, utilisez **Partager par Wi-Fi** ou **Envoyer en fichier**.
- **Toujours masquer votre adresse.** Touchez **Plus**, puis **Sites utilisant le VPN**, et activez **Toujours masquer mon adresse**. Les sites s’ouvrent alors uniquement par un serveur. Si Android ferme l’application, ils voient de nouveau votre adresse. Activez **Bloquer les connexions sans VPN** dans les réglages VPN d’Android pour éviter cela.
- **Obtenir les nouvelles versions.** L’application se met à jour toute seule. Android vous demande parfois de confirmer. Tout se trouve sous **Plus → Mise à jour**.

L’application vous connecte, mais ne fournit pas de liste de proxys. Pour trouver et copier des proxys, [utilisez un ordinateur](find-free-proxies.fr.md).

## Si ça n’a pas marché

- **Le téléphone vous avertit au sujet du fichier.** « Développeur inconnu » est un message courant pour une application installée en dehors du magasin. Si le téléphone signale un virus ou dit que l’application est dangereuse, arrêtez-vous et ne désactivez pas la protection.
- **Le fichier ne s’installe pas.** Dans les réglages, sous **À propos du téléphone**, vérifiez que vous avez Android 10 ou une version plus récente.
- **« Connexion impossible pour le moment ».** Touchez **Réessayer**. Si le bouton **Choisir un autre réseau** s’affiche, essayez-le.
- **Un site ne s’ouvre pas.** Touchez **Plus**, puis **Aide** et **Un site ne s’ouvre pas ?** Saisissez son adresse.
- **Un autre VPN est actif.** Android n’en autorise qu’un seul. Désactivez l’autre.
- **Seuls quelques sites s’ouvrent, comme les banques.** Consultez [Les sites autorisés sont les seuls à s’ouvrir](allowed-sites-only.fr.md).
- **L’application se comporte bizarrement.** [Dites-nous ce qui se passe](it-does-not-work.fr.md#demander-de-laide). Cela nous aide à améliorer l’application pour tout le monde.

## Pour les utilisateurs avertis

- **Votre propre serveur.** Le champ sous **Plus → Mon proxy** accepte aussi ses liens, comme `vless://…`. [Votre propre serveur](i-have-a-key.fr.md).
- **Récupérer les serveurs de votre ordinateur.** Sur l’ordinateur, appuyez sur **Connecter un téléphone**, choisissez **Android** et présentez le code à l’appareil photo : il transfère l’application. Appuyez sur **L’application est installée**. Dans l’application, scannez le code suivant, celui de vos serveurs : **Plus → Mon proxy → Scanner un code QR**.

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
