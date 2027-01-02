---
layout: guide
lang: fr
title: "Transmettre l’application sans internet"
description: "Transmettez l’application et des serveurs sur une clé USB, par Bluetooth ou sur le même Wi-Fi. Vérifiez un fichier signé pour quatre systèmes."
entrance: open
order: 15
---

# Transmettre l’application sans internet

[English](without-internet.md)

L’autre personne ne peut pas ouvrir la page de téléchargement. Donnez-lui l’application et des serveurs qui fonctionnent.

> **Quelqu’un vous donne l’application ?** Acceptez-la uniquement d’une personne que vous connaissez. Un programme reçu d’un inconnu peut tout faire sur votre appareil.

**Le bouton qu’il vous faut : Partager l’application**

Pour préparer en un clic un kit de voyage avec un pays choisi, les installateurs, les profils iPhone et un mémo, consultez [Se préparer avant un voyage](before-a-trip.fr.md).

## Un seul fichier pour quatre systèmes

Un fichier `.pwpack` contient les installateurs pour Windows, Mac, Linux et Android ainsi qu’une liste de serveurs publics vérifiés par le projet. N’importe qui peut le copier par clé USB, par Bluetooth ou sur un réseau local. Vous pouvez le vérifier sans internet. Un VPN a quand même besoin d’une connexion internet qui fonctionne.

À partir de la mise à jour suivante après 4.8.0, le projet publie le début signé (`one/head`) et la liste de serveurs (`one/fresh.txt`) sur la branche `spare`. Toute personne ayant accès à GitHub peut assembler le fichier `.pwpack` complet avec `python -m proxy_workbench.delivery.offline_pack make --output proxy-workbench.pwpack --allow-network` (ou préparer une [trousse de voyage](before-a-trip.fr.md)). Les versions standard à partir de 4.8.0 intègrent déjà la clé publique de mise à jour du projet ; `--public-key-file publisher.pub` ne sert qu’à une clé personnelle. N’utilisez jamais une clé ni un programme de vérification livrés avec un fichier inconnu.

1. Copiez le fichier sur l’ordinateur. Ces commandes utilisent le nom `one.pwpack`. Vérifiez les signatures, la date d’expiration et les sommes SHA-256 avant de le transmettre.

   ```sh
   python -m proxy_workbench.delivery.offline_pack verify one.pwpack --public-key-file publisher.pub
   ```

2. Vérifiez que la réponse affiche `"ok": true`. Le champ `bytes` indique la taille totale. Vérifiez les noms dans `files` pour choisir le bon processeur. Pour enregistrer les installateurs dans un nouveau dossier nommé `apps`, exécutez :

   ```sh
   python -m proxy_workbench.delivery.offline_pack unpack one.pwpack --public-key-file publisher.pub --output apps
   ```

   Rien ne démarre automatiquement. [Ouvrez le fichier correspondant sans risque](../program/download-warnings.md#step-3-open-the-file). Pour Android, copiez l’APK correspondant sur le téléphone.

3. Quand internet revient, vous pouvez tester les serveurs sur l’ordinateur de réception. Cela nécessite le composant réseau de Workbench.

   **Les vérifications s’exécutent en dehors du VPN Workbench.** Les serveurs publics peuvent voir votre adresse. Seulement si vous acceptez, exécutez :

   ```sh
   python -m proxy_workbench.delivery.offline_pack check-servers one.pwpack --public-key-file publisher.pub --allow-network
   ```

   Seuls les serveurs qui répondent ici peuvent rejoindre la réserve publique. La commande s’arrête si l’application utilise le profil ou si des règles de protection empêchent les vérifications. Laissez votre protection activée.

Le fichier expire trois jours après la signature de la liste de serveurs par le projet. Si la vérification échoue, contrôlez l’heure de votre appareil et demandez un fichier plus récent. Utilisez le même profil Workbench à chaque fois afin qu’il garde en mémoire les versions et les listes plus récentes.

### Si vous préparez le fichier ou si GitHub est indisponible

L’éditeur place les installateurs d’une même version, son fichier `SHA256SUMS` et le fichier signé `fresh.txt` dans un même dossier. Dans l’arborescence du code source, exécutez `python packaging/offline_pack.py --help` pour voir les options. Indiquez le numéro de version et un SHA-256 de `SHA256SUMS` vérifié séparément. Omettez `--output` pour voir la taille exacte avant signature. Seul l’éditeur a besoin de signer. Tout le monde peut ensuite transmettre le même fichier.

Les commandes facultatives `fetch-list` et `fetch-update` nécessitent `--allow-network` pour télécharger en dehors du VPN Workbench. Par exemple, pour récupérer une nouvelle liste signée dans le dossier courant, exécutez :

```sh
python -m proxy_workbench.delivery.offline_pack fetch-list --output fresh.txt --allow-network --allow-backup
```

Avec `--allow-backup`, la commande essaie d’abord GitHub, puis les adresses de secours configurées par le projet. Elle conserve un basculement réussi pendant une heure. Vous pouvez aussi indiquer votre propre adresse avec `--mirror https://…` (cela active automatiquement `--allow-backup`). Omettez l’option pour utiliser uniquement GitHub. Si aucune adresse de secours n’est configurée, seul GitHub est disponible. Une signature invalide arrête le téléchargement. Pour Windows et Mac, `python -m proxy_workbench.delivery.offline_pack fetch-update --help` affiche les options permettant d’enregistrer une mise à jour signée. Il vous faut le numéro de version et un SHA-256 de `updates.json` vérifié séparément.

### Emplacements de secours sur ordinateur et Android

Sans aucun réglage, l’application lit les listes de serveurs depuis GitHub et, s’il ne répond pas, depuis ses copies sur jsDelivr et d’autres sites. Par défaut, les mises à jour ne viennent que de GitHub. Les emplacements de secours ajoutent `raw.githubusercontent.com`, `cdn.jsdelivr.net` et votre propre adresse HTTPS pour les mises à jour, ainsi que `proxyworkbench.com` et votre propre adresse pour les listes de serveurs.

À partir de la mise à jour suivante après 4.8.0, lorsque GitHub ne répond pas, l’application y recherche aussi une nouvelle version. Chaque emplacement ne contient qu’une courte note signée avec la clé dédiée aux mises à jour du projet (séparée de la clé des listes de serveurs). Elle indique la version la plus récente, la somme de chaque fichier et de chaque morceau, ainsi que les versions retirées. L’application ne fait confiance qu’à cette note et ne propose jamais une version ancienne ou retirée. Si ces emplacements sont aussi bloqués, demandez le fichier à quelqu’un pouvant ouvrir GitHub, ou partagez-le [par Wi-Fi](#vous-êtes-dans-la-même-pièce--par-wi-fi) ou [sur une clé USB](#vous-lapportez-sur-une-clé-usb).

- **Sur ordinateur :** ouvrez **Comment ça marche → Mises à jour → Emplacements de téléchargement de secours**, activez l’option et saisissez éventuellement votre propre adresse HTTPS. Nos listes provenant d’une autre adresse ne sont acceptées qu’avec notre signature. Une mise à jour n’est acceptée qu’avec la signature du projet et la bonne somme SHA-256. Les gros fichiers arrivent par morceaux vérifiés et un téléchargement interrompu reprend au morceau suivant. **Diagnostics** affiche la source de la dernière liste et de la dernière mise à jour (votre propre adresse n’est jamais écrite dans un paquet de diagnostic).
- **Sur Android :** ouvrez **Plus → Pour les utilisateurs avertis → Mise à jour → En savoir plus → Emplacements de téléchargement de secours**. L’application ne sollicite les emplacements du projet que si GitHub ne répond pas ou si GitHub annonce une nouvelle version sans fournir son fichier. Elle interroge votre propre adresse à chaque vérification. Un emplacement interrogé voit votre adresse IP. Un fichier n’est accepté qu’avec la signature de notre application. La source des dernières listes de serveurs et des mises à jour apparaît dans **Tout va bien ?** et dans son rapport texte (sans votre propre adresse).

## Vous êtes dans la même pièce : par Wi-Fi

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Partager l’application**.
   Ouvrez **GitHub ne s’ouvre pas ?** et cliquez sur **Transmettre sans Internet**.
3. Dans **Ajouter l’application pour**, choisissez le système de l’autre appareil.
4. Cliquez sur **Partager par Wi-Fi**. Un code QR et un numéro s’affichent.
5. L’autre personne se connecte au même Wi-Fi, pointe l’appareil photo vers le code QR et ouvre la page. Le navigateur peut signaler un problème de certificat : c’est normal, la page se trouve sur votre ordinateur. Elle saisit ensuite le numéro.
6. Elle télécharge l’application depuis cette page et l’ouvre.

<img src="../assets/screenshots/open/handoff-page.webp" alt="Un code et un numéro à saisir sur l’autre appareil" width="440">

C’est plus rapide depuis un téléphone Android : touchez **Plus**, puis **Partager l’application**, **GitHub ne s’ouvre pas ?** et **Partager par Wi-Fi**. Le Wi-Fi n’a pas besoin d’internet : le point d’accès d’un téléphone suffit.

## Vous l’apportez sur une clé USB

1. Téléchargez l’application pour l’autre ordinateur depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html). [Vérifiez sa somme de contrôle](../program/download-warnings.md#step-2-compare-the-checksum), puis copiez le fichier sur la clé.
2. Ouvrez Proxy Workbench, choisissez **Internet**, puis **Toutes les méthodes et réglages** et **Partager l’application**. Ouvrez **GitHub ne s’ouvre pas ?**, cliquez sur **Transmettre sans Internet** et choisissez les serveurs dans **Quels serveurs donner**.
3. Cliquez sur **Créer un fichier**. Un fichier dont le nom se termine par `.pwopen` et un mot de passe s’affichent.
4. Copiez ce fichier sur la clé. Notez le mot de passe sur papier et gardez-le à part.
5. Sur l’autre ordinateur, copiez les deux fichiers de la clé et [ouvrez l’application sans risque](../program/download-warnings.md#step-3-open-the-file).
6. Dans l’application, ouvrez le même emplacement : **Partager l’application → GitHub ne s’ouvre pas ? → Transmettre sans Internet**. Cliquez sur **On m’a donné un fichier**, choisissez le fichier qui se termine par `.pwopen` et saisissez le mot de passe.
7. Cliquez sur **Vérifier le fichier**, puis sur **Ajouter les serveurs et enregistrer les fichiers**. Cliquez ensuite sur **Se connecter**.

<!-- screenshot: ../assets/screenshots/open/handoff-saved.png | alt: Le fichier est enregistré et l’application affiche son mot de passe -->

**À savoir.** La personne qui reçoit vos serveurs les utilise comme vous. Ne les transmettez qu’à des personnes de confiance.

## Si ça n’a pas marché

- **Vous ne trouvez pas le fichier enregistré.** Cliquez sur **Copier** à côté de son chemin. Sur Mac, dans le Finder, appuyez sur Cmd+Shift+G et collez le chemin. Sur Windows, collez-le dans la barre d’adresse d’un dossier, effacez le nom du fichier à la fin et appuyez sur Entrée.
- **L’autre ordinateur indique qu’un élément de l’application manque.** Un antivirus l’a probablement supprimé : [voici quoi faire](../program/download-warnings.md#the-antivirus-removes-only-the-network-component). Ou cliquez sur **Le prendre dans un fichier** et choisissez le fichier `.pwopen`, si vous aviez ajouté l’application pour ce système.
- **Le mot de passe ne fonctionne pas.** Comparez-le au papier, groupe par groupe. Il ne contient jamais les lettres I, L, O ou U.
- **Le navigateur signale un problème de certificat pour la page.** C’est normal : la page se trouve sur votre ordinateur. Comparez le numéro.
- **L’autre personne a un iPhone.** Consultez [Connecter un iPhone](phone-iphone.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
