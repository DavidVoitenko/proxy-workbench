---
layout: guide
lang: fr
title: "Rétablir Internet après un VPN"
description: "Trouvez ce qu’un VPN désactivé ou supprimé a laissé sur Windows, macOS ou Linux, rétablissez les réglages avec votre accord et consultez les codes d’erreur VPN Windows."
entrance: both
order: 6.5
---

# Rétablir Internet après un VPN

[English](fix-internet.md)

Vous avez désactivé ou supprimé un VPN et les sites ne s’ouvrent plus. Un autre programme a peut-être laissé un proxy ou une adresse DNS derrière lui. Pour commencer par désactiver ou supprimer une application VPN, voyez [Comment désactiver ou supprimer n’importe quel VPN](turn-off-vpn.fr.md).

**La carte qu’il vous faut : Rétablir Internet après un VPN**

## 1. Examiner sans rien modifier

Ouvrez la carte **Rétablir Internet après un VPN** et cliquez sur **Examiner**. La vérification reste sur votre ordinateur, ne modifie rien et n’ouvre aucun site.

Elle vérifie :
- Le proxy système et la sélection automatique du proxy (PAC ou WPAD) sous Windows, macOS et Linux.
- Les adresses DNS, y compris celles qui pointent vers `127.0.0.1` ou une adresse inutilisable quand aucun service DNS local n’écoute.
- Les routes par défaut et les adaptateurs réseau laissés par des applications VPN.
- Les services en arrière-plan d’outils VPN et proxy connus.
- Les variables d’environnement proxy (`HTTP_PROXY`, `HTTPS_PROXY`, `ALL_PROXY`, `FTP_PROXY`, `NO_PROXY`).
- Le proxy des services Windows (WinHTTP) et les règles DNS de Windows (NRPT).
- Les applications au démarrage et les tâches planifiées qui peuvent réactiver le proxy.

Les noms d’applications affichés près d’une ligne sont des indices. La vraie cause peut être différente.

## 2. Corriger avec votre accord et annuler

Après l’examen, l’application affiche une liste de changements sûrs qu’elle peut faire. Rien n’est coché à votre place.

1. Lisez la liste et cochez uniquement les étapes souhaitées.
2. Cliquez sur **Appliquer la sélection**. Avant chaque étape, l’application enregistre la valeur précédente dans `~/.proxy-workbench/repair/undo.json`.
3. Pour rétablir les réglages, cliquez sur **Examiner**, cochez les étapes enregistrées et cliquez sur **Annuler**.

Relancer l’examen n’endommage jamais les sauvegardes. Si un outil externe a modifié un réglage après votre sauvegarde, l’application laisse le réglage et la sauvegarde intacts.

**Ordinateur professionnel ou géré.** Si des stratégies de groupe, des profils MDM ou des règles NRPT sont présents, la carte passe en examen uniquement. Demandez à votre administrateur.

**Proxy Workbench lui-même.** Si la connexion, la protection ou la récupération de l’application est active, la carte ne fait qu’examiner afin de ne pas gêner sa propre restauration. Pour retirer tout ce que Proxy Workbench a configuré, voyez [Supprimer l’application](remove-the-app.fr.md).

## 3. Le proxy se réactive tout seul

Certains programmes réactivent le proxy système à l’ouverture de session ou selon un horaire. L’examen signale :
- **Windows :** les éléments au démarrage et les tâches planifiées activées dont les noms ou commandes mentionnent un VPN ou l’écriture d’un proxy (`ProxyEnable`, `ProxyServer`, `AutoConfigURL`, `winhttp set proxy`, `Set-ItemProperty` ou `reg add`).
- **macOS :** les fichiers plist activés dans `~/Library/LaunchAgents`.
- **Linux :** les fichiers `.desktop` activés dans `~/.config/autostart`.

Une ligne signalée comme écrivant un proxy signifie que la commande semble modifier les réglages de proxy. Ouvrez le Démarrage, le Planificateur de tâches, Ouverture ou les réglages de démarrage automatique du bureau, trouvez ce nom et désactivez la configuration automatique du proxy dans le programme.

## 4. WSL 2 et Docker

Ces deux réglages sont proposés séparément et s’appliquent uniquement si vous les cochez.

- **WSL 2 (Windows 11 build 22621 ou plus récent) :** ajoute `dnsTunneling=true` et `autoProxy=true` sous `[wsl2]` dans `~/.wslconfig`, en gardant les commentaires, les fins de ligne et les autres sections intacts. Enregistrez votre travail et redémarrez WSL après avoir appliqué ou annulé.
- **Docker :** crée `~/.proxy-workbench/repair/docker-proxy.list` pour `docker run --env-file`, pointant vers `http://host.docker.internal:<port>`. L’application n’ouvre jamais les identifiants Docker. Sur Linux Engine, ajoutez `--add-host=host.docker.internal:host-gateway`. Si vous utilisez `DOCKER_HOST`, `DOCKER_CONTEXT` ou `DOCKER_CONFIG`, vérifiez ces réglages directement dans Docker.

## 5. Codes d’erreur VPN Windows

Saisissez un code dans le champ **Code d’erreur VPN Windows** de la carte de réparation, ou lancez cette commande hors ligne :

```sh
proxy-workbench diagnose vpn-error 809
```

Codes pris en charge :

- **628 :** Le serveur a fermé la connexion. Ouvrez **Paramètres → Réseau et Internet → VPN**. Sélectionnez la connexion, vérifiez l’adresse et le type de VPN auprès de votre fournisseur, puis réessayez.
- **691 :** La connexion a été refusée. Dans VPN, sélectionnez la connexion → **Options avancées** → **Effacer les informations de connexion**. Saisissez vos identifiants à nouveau. Si le problème persiste, vérifiez vos droits auprès de votre administrateur.
- **720 :** La négociation du protocole réseau a échoué. Appuyez sur Win+R, saisissez `ncpa.cpl` et ouvrez les propriétés du VPN → **Gestion de réseau**. Vérifiez que le protocole IPv4 ou IPv6 demandé par votre fournisseur est activé.
- **789 :** La négociation de sécurité L2TP/IPsec a échoué. Ouvrez les propriétés du VPN → **Sécurité** → **Paramètres avancés**. Vérifiez la méthode d’authentification, le certificat ou la clé partagée auprès de votre administrateur.
- **806 :** Le serveur a répondu, mais le tunnel a échoué. Pour PPTP, demandez à l’administrateur de vérifier le protocole GRE (protocole 47). Dans les paramètres VPN, choisissez un autre type si votre fournisseur le propose.
- **809 :** Le serveur VPN n’a pas répondu à temps. Ouvrez VPN → **Options avancées** → **Modifier** et vérifiez l’adresse. Pour IPsec, demandez à l’administrateur de vérifier les ports UDP 500 et 4500.
- **868 :** Le DNS n’a pas trouvé l’adresse du serveur. Ouvrez VPN → **Options avancées** → **Modifier** et vérifiez le nom. S’il est correct, cliquez sur **Examiner** dans la carte de réparation et vérifiez le DNS.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
