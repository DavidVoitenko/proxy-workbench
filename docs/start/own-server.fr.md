---
layout: guide
lang: fr
title: "Configurer votre propre serveur"
description: "Louez un petit serveur et l’application en fait un VPN réservé à votre usage."
entrance: expert
order: 31
---

# Configurer votre propre serveur

[English](own-server.md)

Pour les utilisateurs avertis. Vous louez un petit serveur dans un autre pays et l’application le configure. Personne d’autre ne l’utilise : la vitesse est pour vous seul.

> **C’est plus difficile que les autres guides.** Vous devrez saisir deux commandes et payer un hébergeur, c’est-à-dire une entreprise qui loue des serveurs. Vous n’avez jamais ouvert de terminal ? Demandez à quelqu’un de rester près de vous.

**Le bouton qu’il vous faut : Configurer le serveur**

## D’abord, louez le serveur

1. Ouvrez Terminal sur Mac ou PowerShell sur Windows. Saisissez `ssh-keygen -t ed25519` et appuyez sur Entrée jusqu’à ce que les questions s’arrêtent. Cela crée un fichier qui vous permettra d’ouvrir le serveur sans mot de passe. Si l’on vous demande de remplacer un fichier, saisissez `n` : vous en avez déjà un.
2. Saisissez `cat ~/.ssh/id_ed25519.pub`. Une ligne commençant par `ssh-ed25519` s’affiche. Copiez-la.
3. Commandez le plus petit serveur possible à l’étranger, avec **Debian** ou **Ubuntu**. Vérifiez d’abord le prix mensuel et payez au mois, pas à l’année. Collez la ligne à l’endroit où l’on vous demande une clé SSH.

## Ensuite, laissez l’application le configurer

1. Ouvrez Proxy Workbench et choisissez **Internet** à gauche. Vous n’avez pas encore l’application ? [Téléchargez-la](https://proxyworkbench.com/download.fr.html), puis [ouvrez-la sans risque](../program/download-warnings.md#if-your-system-warns-about-a-download).
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Pour les utilisateurs avertis** et **Configurer mon propre serveur**.
3. Collez l’adresse du nouveau serveur dans **Adresse du serveur**. Dans **Fichier de clé SSH sur cet ordinateur**, saisissez `~/.ssh/id_ed25519`.
4. Dans **Site de couverture**, saisissez l’adresse d’un grand site étranger accessible depuis chez vous. Les autres le verront à la place de votre serveur.
5. Cliquez sur **Voir ce qui va changer**. Comparez l’empreinte avec celle du site de l’hébergeur. Elles sont différentes ? Arrêtez-vous là.
6. Cliquez sur **Configurer le serveur** et attendez le message **Terminé**.
7. Cliquez sur **Se connecter**.

<!-- screenshot: ../assets/screenshots/open/own-server-review.png | alt: La liste des changements prévus sur le serveur et son empreinte -->

**À savoir.** L’hébergeur sait qui paie, et l’adresse peut être bloquée plus tard. Le fichier `id_ed25519` permet d’ouvrir votre serveur : ne l’envoyez jamais à personne.

## Trois modes de connexion sur un seul serveur

Choisissez cette installation à la place du bouton ci-dessus si vous voulez des modes de connexion de secours pour un ordinateur et un téléphone Android. Une même adresse héberge VLESS Reality avec échange de clés ML-KEM-768 et X25519, Hysteria 2 avec obscurcissement Salamander, ainsi qu’AmneziaWG. Changer de mode ne peut pas aider si toute l’adresse est bloquée.

Sur votre ordinateur, ouvrez le dossier source de Proxy Workbench. Il vous faut Python 3.11 ou une version ultérieure avec les paquets de `requirements.txt`, OpenSSH et la version de Go indiquée dans `native/android-vpn/engine/go.mod`. Go n’est nécessaire que pour l’installation. Le serveur doit fonctionner sous Debian ou Ubuntu avec un processeur x86-64 ou ARM64, Python 3, systemd et nftables ou iptables.

Dans la fenêtre 4.6, ouvrez **Configurer mon propre serveur**. Sous **Méthode d’installation**, sélectionnez **Votre propre serveur avec trois modes de connexion**. Si Go ou les fichiers source manquent, sélectionnez **Choisir l’installation standard**.

1. Remplissez les champs comme ci-dessus. Appuyez sur **Voir ce qui va changer**. Quand le VPN est déconnecté, l’application vérifie directement le site de couverture et demande la clé du serveur si vous avez laissé ce champ vide.
2. Vérifiez les ports, les programmes et l’empreinte SSH. Si l’empreinte correspond à celle du panneau de votre hébergeur, confirmez les changements et appuyez sur **Configurer les trois modes de connexion**. L’application attend votre confirmation avant de se connecter.
3. Pour l’ordinateur, appuyez sur **Copier les trois clés** et collez la ligne dans le champ de clé. Sur le téléphone, scannez son code QR. Appuyez sur **Masquer les clés**. Les deux jeux de clés restent dans le dossier affiché à l’écran.

### Depuis le terminal

Remplacez `SERVER` par l’adresse du serveur et `COVER` par le nom d’un site de couverture sans `https://`. Exécutez cette commande sur votre ordinateur.

```sh
python3 -m proxy_workbench.unblock.servers.strong install SERVER --cover COVER
```

1. Comparez l’empreinte SSH avec celle du panneau de l’hébergeur. Si elle correspond, saisissez `yes`. Par défaut, l’application utilise `root`, le port 22 et `~/.ssh/id_ed25519`. Pour les modifier, ajoutez `--user ubuntu`, `--ssh-port 2222` ou `--identity PATH` avec vos propres valeurs à chaque commande. L’utilisateur doit disposer des droits d’administrateur sans demande de mot de passe.
2. Vérifiez les changements prévus. Les ports par défaut sont 443 pour TCP et UDP, et 51820 pour UDP. Pour en choisir d’autres, utilisez `--port` et `--awg-port`. Le programme adapte le pare-feu du serveur. Si votre hébergeur dispose d’un pare-feu distinct, ouvrez-y les mêmes ports. Saisissez `yes` pour installer. L’ordinateur télécharge les modules Go manquants et le serveur récupère Mihomo depuis GitHub. Les deux services s’exécutent sous un compte séparé nommé `pwb-strong`.
3. Ouvrez le dossier indiqué. Collez la ligne entière de `computer.txt` dans le champ de clé sous **Internet**. Pour la bascule automatique, sélectionnez **Le premier qui fonctionne, dans l’ordre**. Sur Android, ouvrez le lecteur de codes QR dans Workbench VPN et scannez `phone.svg` sur l’écran de votre ordinateur. Vérifiez que vous avez bien trois entrées et laissez la sélection automatique activée. Si votre liste contient déjà d’autres serveurs, l’application peut aussi les choisir.
4. Chaque appareil reçoit son propre jeu. Ses fichiers `.txt` et `.svg` donnent le même accès. Traitez-les comme des mots de passe et ne les placez pas dans des dossiers partagés.

### Changer les ports, le site de couverture et les clés

Choisissez deux nouveaux ports libres et remplacez `NEW-COVER` par le nom d’un autre site.

```sh
python3 -m proxy_workbench.unblock.servers.strong rotate SERVER --cover NEW-COVER --port 8443 --awg-port 51821
```

Les anciens modes de connexion restent ouverts. Ajoutez les nouveaux jeux sur les deux appareils et essayez les nouveaux accès un par un. Les anciennes clés restent valides tant que vous ne les retirez pas. Choisissez ensuite l’une des deux commandes :

- Pour retirer les anciens modes de connexion et garder les nouveaux, exécutez `python3 -m proxy_workbench.unblock.servers.strong finish SERVER`.
- Pour garder uniquement les anciens modes de connexion, exécutez `python3 -m proxy_workbench.unblock.servers.strong rollback SERVER`.

### Mises à jour et suppression

Les mises à jour automatiques sont désactivées. Exécutez `python3 -m proxy_workbench.unblock.servers.strong updates-on SERVER` pour vérifier chaque jour la liste du projet sur GitHub à la recherche d’une nouvelle version de Mihomo. Le serveur vérifie les sommes de contrôle SHA-256 de l’archive et du programme, ainsi que la configuration. Le redémarrage peut interrompre les connexions Reality et Hysteria 2. Si le nouveau noyau ne parvient pas à ouvrir les ports, la version précédente est rétablie. Une nouvelle installation recompile AmneziaWG séparément. Pour désactiver les mises à jour, exécutez `python3 -m proxy_workbench.unblock.servers.strong updates-off SERVER`.

Exécutez `python3 -m proxy_workbench.unblock.servers.strong remove SERVER` pour supprimer du serveur les services, le minuteur, les fichiers, les règles de pare-feu et le compte liés à cette installation. Supprimez les anciennes entrées et les fichiers sur vos appareils, et fermez les ports que vous avez ouverts dans le panneau de l’hébergeur. La facturation de l’hébergeur continue tant que vous ne résiliez pas la location.

## Si ça n’a pas marché

- **« Impossible de travailler avec le serveur. »** Vérifiez l’adresse. Certains hébergeurs utilisent un autre nom que `root`, par exemple `ubuntu` : saisissez-le dans **Utilisateur**.
- **Vous n’avez reçu qu’un mot de passe.** Ouvrez la console du serveur sur le site de l’hébergeur et connectez-vous. Exécutez cette commande en remplaçant `LINE` par votre ligne : `umask 077; mkdir -p ~/.ssh; echo 'LINE' >> ~/.ssh/authorized_keys`
- **Le site de l’hébergeur n’affiche pas d’empreinte.** Dans la même console, exécutez `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub`.
- **« Ce site de couverture ne convient pas. »** Saisissez l’adresse d’un autre grand site.
- **Ça a fonctionné, puis ça s’est arrêté.** Cliquez sur **Vérifier le serveur**. S’il fonctionne, son adresse est peut-être bloquée : demandez-en une autre à l’hébergeur.
- **Vous n’en avez plus besoin.** Cliquez sur **Retirer du serveur**. Supprimez ensuite le serveur sur le site de l’hébergeur, sinon vous continuerez à payer.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
