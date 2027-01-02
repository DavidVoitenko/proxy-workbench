---
layout: guide
lang: fr
title: "VPN pour toute la maison : console, télé, iPhone"
description: "Connectez une PlayStation, une Xbox, une Switch, une Apple TV, un téléviseur ou un téléphone via un seul conteneur Docker Linux, en ne changeant que la passerelle et le DNS."
entrance: open
order: 34
---

# VPN pour toute la maison : console, télé, iPhone

[English](home-gateway.md)

## Est-ce fait pour moi ?

**Ce qu’il vous faut :**

- Un ordinateur Linux qui reste allumé en permanence et se connecte au routeur par **câble Ethernet** (un Raspberry Pi avec un système 64 bits, un mini-PC ou un NAS qui exécute Docker avec `macvlan`).
- Un noyau Linux **4.11 ou plus récent**, `/dev/net/tun` et `nf_tables` (nécessaire pour le mode fermé par défaut). De nombreux anciens NAS, y compris beaucoup de modèles Synology, perdent `/dev/net/tun` au redémarrage ou utilisent le noyau 4.4 et ne conviennent pas. Vérifiez d’abord sur l’ordinateur Linux :

  ```sh
  uname -r; ls /dev/net/tun /proc/sys/net/ipv4/ip_unprivileged_port_start
  ```

  La version du noyau doit être `4.11` ou supérieure et les deux chemins doivent exister.
- Le Wi-Fi sur l’ordinateur Linux ne fonctionne pas pour ce mode (`macvlan` exige une carte filaire), et Docker sur Windows et Mac ne peut pas donner au conteneur sa propre adresse sur votre réseau domestique.

**Quand une autre méthode vaut mieux :**

Si vous n’avez pas d’ordinateur Linux filaire allumé en permanence, la passerelle Docker ne vous conviendra pas. Vous pouvez quand même lancer la [passerelle web sur Mac ou Windows](#sans-linux--sur-mac-ou-windows) pour des appareils choisis (HTTP et HTTPS avec nom de site visible), ou utiliser le [mode DNS seul pour un téléviseur](#si-vous-ne-pouvez-changer-que-le-dns) si le téléviseur ne permet de modifier que le DNS. D’autres solutions existent également :

- [Xbox](xbox.fr.md) : un point d’accès mobile Windows, un câble Ethernet depuis un ordinateur Windows ou un routeur.
- [PlayStation](playstation.fr.md) et [Nintendo Switch](nintendo-switch.fr.md) : un proxy depuis un téléphone Android ou un ordinateur.
- [Android TV et Google TV](android-tv.fr.md) : installez Workbench VPN directement sur le téléviseur.
- Samsung, LG et Apple TV : un câble HDMI, la recopie de tout l’écran ou un routeur ([Télé, console ou routeur](tv-console-router.fr.md)).

Vous lancez un seul conteneur sur cet ordinateur Linux et vous ne modifiez que l’**IP**, la **Passerelle** et le **DNS** sur l’appareil. Rien n’est installé sur la console ni sur le téléviseur, et le routeur reste tel quel.

> **Limites honnêtes :** les serveurs gratuits appartiennent à des inconnus, et leurs propriétaires voient quels sites votre maison ouvre (les banques, les services de paiement, les comptes vendeur et les services publics [de notre liste](../vpn/finance-domain-sources.md) passent en direct, sauf si vous activez le masquage d’adresse). Les serveurs gratuits conviennent pour la boutique, la vidéo et les téléchargements, **pas** pour les jeux en ligne avec des amis : ils sont lents pour jouer et ne transmettent souvent pas l’UDP. Pour jouer en ligne ou pour un usage quotidien à la maison, [votre propre serveur](i-have-a-key.fr.md) est préférable.

### Si vous ne pouvez changer que le DNS

Sur un ordinateur Mac ou Windows, vous pouvez lancer un petit mode DNS seul pour un téléviseur qui ne permet de modifier que le DNS :

```sh
python -m proxy_workbench.vpn.home.desktop tv --host 192.168.1.10 --device 192.168.1.60 --port 19101 --site example.com --router-dns 192.168.1.1 --allow-direct
```

Comment ça fonctionne :

- Seuls les appareils indiqués avec `--device` reçoivent des réponses. Ce n’est pas un résolveur ouvert, et chaque requête respecte des limites strictes de taille et de fréquence.
- Pour chaque site listé avec `--site` (et ses sous-domaines), le DNS répond avec l’adresse de cet ordinateur et refuse l’IPv6 ainsi que les raccourcis HTTPS/SVCB.
- Les connexions HTTPS avec un nom de site visible (SNI) sont envoyées telles quelles via le port fixe de votre serveur personnel (`--port`). Ce port doit pointer vers votre propre serveur TLS, Reality ou WireGuard, avec le masquage d’adresse désactivé et la protection simple activée.
- Les autres sites et leur DNS passent directement par `--router-dns`. Vous devez ajouter `--allow-direct` pour confirmer ce choix explicitement.

Limites honnêtes :

- Seul HTTPS avec un nom de site visible est pris en charge. Encrypted ClientHello (ECH) et les applications qui utilisent leur propre DNS ne sont pas interceptés.
- Si une protection plus forte est activée (coupe-circuit, masquage d’adresse, double protection ou Tor), le programme refuse de démarrer.
- Pour revenir en arrière, arrêtez la commande avec `Ctrl+C` et remettez le DNS du téléviseur sur **Automatique**.

Dans le conteneur Docker Linux, il n’existe toujours pas de mode DNS seul. Vous pouvez aussi [utiliser un routeur avec votre propre serveur](home-router.fr.md). Pour les applications disposant de champs proxy, utilisateur et mot de passe, voyez [Home Assistant](home-assistant-vpn.fr.md).

### Si vous utilisez Starlink

Vous avez besoin d’un port Ethernet sur le routeur ou d’un adaptateur compatible. Reliez l’ordinateur par câble. Le téléviseur doit pouvoir le joindre sur le même réseau domestique. Un réseau invité isolé peut empêcher le téléviseur d’ouvrir la page de vérification. Utilisez les adresses de votre propre réseau comme ci-dessous. Laissez le routeur en mode normal : inutile d’activer le mode Bypass ou d’ouvrir des ports vers Internet.

## Installation

1. Téléchargez [compose.gateway.yml](../../compose.gateway.yml) dans un dossier sur votre ordinateur Linux filaire (Raspberry Pi, mini-PC ou NAS compatible).
2. Créez un fichier `.env` à côté avec votre carte réseau filaire, votre sous-réseau domestique, l’adresse du routeur et une adresse libre pour le conteneur (valeurs entre apostrophes simples) :

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   La commande `ip route` sur cet ordinateur affiche ces valeurs. Dans la ligne `default via 192.168.1.1 dev eth0`, le routeur se trouve après `via` et la carte après `dev`. `PW_NET_CARD` doit être l’interface Ethernet filaire branchée au routeur par câble, et non le Wi-Fi. Pour le conteneur, choisissez une adresse inutilisée, idéalement vers la fin du sous-réseau.

   Vous avez une clé ou un abonnement ? Mettez-la dans `PW_VPN_KEY='...'` et supprimez `PW_VPN_STRANGERS`.
3. Démarrez le conteneur : `docker compose -f compose.gateway.yml up -d`.
4. Attendez que `docker compose -f compose.gateway.yml ps` affiche `healthy`.
5. Affichez les chiffres exacts et les étapes pour chaque appareil, ainsi que le pays et la latence du serveur utilisé :

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

6. Sur votre PlayStation, Xbox, Switch, Apple TV, téléviseur (Android TV, Google TV, Samsung ou LG), iPhone, Android ou appareil Windows, ouvrez les réglages réseau, choisissez IP et DNS en mode **Manuel** (ou **Statique**), puis saisissez les quatre valeurs affichées par la commande ci-dessus : adresse IP de l’appareil, masque de sous-réseau (ou longueur de préfixe), passerelle (routeur) et DNS. Sur iPhone, touchez d’abord **Enregistrer** dans **Configurer l’IP**, puis ouvrez **Configurer le DNS**, supprimez les anciennes entrées, ajoutez l’adresse DNS et touchez **Enregistrer**.

## Étapes pour un téléviseur

Les libellés des menus varient légèrement selon le modèle et l’année. Saisissez les quatre valeurs affichées par la commande `steps` (adresse IP de l’appareil, masque de sous-réseau ou longueur de préfixe, passerelle et DNS). La **Passerelle** et le **DNS** prennent tous deux l’adresse du conteneur.

- **Android TV / Google TV :** si le téléviseur autorise l’installation de fichiers APK, installer [Workbench VPN directement sur le téléviseur](android-tv.fr.md) est plus simple et ne demande aucun ordinateur Linux. Pour utiliser la passerelle domestique à la place, ouvrez **Paramètres → Réseau et Internet → votre réseau Wi-Fi ou Ethernet → Paramètres IP → Statique**. Saisissez l’adresse IP de l’appareil, la passerelle, la longueur du préfixe (par exemple `24`) et DNS 1.
- **Samsung (Tizen) :** ouvrez **Paramètres → Général (ou Connexion) → Réseau → État du réseau → Paramètres IP**. Réglez **Paramètre IP** sur **Saisir manuellement** (et **Paramètre DNS** sur **Saisir manuellement** s’il apparaît séparément), puis remplissez Adresse IP, Masque de sous-réseau, Passerelle et Serveur DNS.
- **LG (webOS) :** ouvrez **Paramètres (icône engrenage) → Tous les paramètres → Général → Réseau** (sur d’anciens webOS : **Tous les paramètres → Réseau**). Choisissez **Connexion filaire (Ethernet)** ou **Connexion Wi-Fi → Autres réglages Wi-Fi → Paramètres Wi-Fi avancés → Modifier**. Désactivez **Définir automatiquement**, remplissez Adresse IP, Masque de sous-réseau, Passerelle et Serveur DNS, puis choisissez **Se connecter**.
- **Roku :** la passerelle ne peut pas servir ici. La [configuration réseau de Roku](https://support.roku.com/en-us/article/connect-to-wifi) ne demande que le filaire ou le Wi-Fi, le nom du réseau et le mot de passe, sans champ pour la passerelle ni le DNS. Utilisez un routeur avec votre propre serveur ou un [point d’accès Windows](tv-samsung-lg.fr.md#through-a-windows-computer).

## Ma console passe-t-elle vraiment par le VPN ?

**Sur un appareil doté d’un navigateur** (téléviseur, téléphone, ordinateur), ouvrez `http://` suivi de l’adresse du conteneur, par exemple `http://192.168.1.250`. Au bout de quelques secondes, la page affiche l’un de ces messages :

- *Cet appareil passe par le VPN*, avec le pays et la latence.
- *Cet appareil ne passe pas par le VPN*, et ce qu’il faut saisir.
- *Aucun serveur ne fonctionne actuellement*, et si l’appareil est bloqué ou passe en direct.

La page ne fait qu’afficher l’état. Il n’y a rien à cliquer, et elle ne s’ouvre que pour les appareils autorisés à utiliser le conteneur.

La coche verte « VPN is working » apparaît quand le navigateur a joint la page interne de la passerelle à la fois par son adresse et par son nom, et que la passerelle est connectée au VPN. Cela vérifie la configuration du navigateur, mais ne peut pas tester toutes les applications ni l’IPv6. Pour partager le résultat, recadrez la capture sur le cadre contenant la coche et les trois étapes : l’adresse de l’appareil reste en dehors.

**Pour une console sans navigateur**, demandez au conteneur par où chaque appareil est passé durant les dix dernières minutes :

```sh
docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container devices
```

```text
Now: the VPN works, delay 48 ms.

Devices of the last 10 minutes:

  Device         Through the VPN   Directly    Refused
  192.168.1.50   5 s ago           -           -
  192.168.1.70   -                 1 min ago   -   (always directly)
  192.168.1.99   -                 -           2 min ago
```

L’adresse de la console figure dans ses réglages réseau. Ouvrez la boutique dessus et regardez de nouveau : l’heure dans la colonne **Through the VPN** doit être récente. **Refused** peut aussi signifier une connexion sans chiffrement : avec des serveurs gratuits, le conteneur la bloque, car le propriétaire du serveur pourrait la lire. La liste reste dix minutes en mémoire dans le conteneur et ne conserve aucun site.

## Des règles différentes selon les appareils

Tous les réglages se placent dans le fichier `.env`. Un appareil est désigné par son adresse, et plusieurs adresses sont séparées par des virgules. Attribuez donc à cet appareil une **adresse fixe** : saisissez-la manuellement sur l’appareil ou réservez-la dans le routeur. Après une modification, lancez `docker compose -f compose.gateway.yml up -d`.

### La télévision continue quand le VPN coupe

```sh
PW_VPN_DIRECT_WHEN_DOWN='192.168.1.70'
```

Tant qu’un serveur fonctionne, le téléviseur passe par le VPN comme tout le monde. Quand aucun serveur ne répond, il passe en direct et tous les autres appareils restent coupés. La bascule peut prendre jusqu’à environ une minute, et dès qu’un serveur revient, le téléviseur repasse par lui. Lorsqu’il passe en direct, les sites voient votre vraie adresse et ce qui est bloqué chez vous ne s’ouvre pas.

Un appareil qui figure aussi dans `PW_VPN_DEVICES` reste coupé : cette liste signifie « uniquement via le VPN ». Quand le conteneur lui-même est arrêté, aucun appareil qui l’utilise n’a Internet.

### Mode enfants

```sh
PW_VPN_KIDS='192.168.1.60, 192.168.1.61'
```

Pour ces appareils, le conteneur bloque les sites pour adultes : environ 48 000 noms issus de la [liste publique de Steven Black](https://github.com/StevenBlack/hosts), avec tous leurs sous-domaines. Il télécharge la liste via le VPN et la renouvelle une fois par semaine. Si la mise à jour échoue, l’ancienne liste reste active. S’il n’y a aucune liste, comme au premier démarrage, ces appareils restent **sans Internet** jusqu’à son arrivée.

**C’est une aide, pas une garantie.** Le conteneur ne connaît que les noms de la liste : un nouveau site passe donc au travers, tout comme les images dans un moteur de recherche, les messageries et les réseaux sociaux. Un enfant peut le contourner avec les données mobiles, un autre VPN ou proxy sur l’appareil, une autre adresse ou passerelle dans les réglages réseau, l’IPv6 resté actif sur le routeur ou un navigateur qui masque les noms de sites. Le conteneur ne peut pas non plus activer le filtre familial d’un service DNS pour un seul appareil, car il partage un seul DNS pour tous. Activez aussi le contrôle parental du téléphone, de la console ou du téléviseur.

### Moins de publicités

```sh
PW_VPN_BLOCK_ADS='yes'
```

Pour tous les appareils, le conteneur bloque les noms de publicités et de traqueurs, avec la même liste que le réglage **Bloquer les publicités et les traqueurs** de l’application de bureau. Cela aide sur les téléviseurs, où aucun bloqueur de publicité ne peut s’installer. Les publicités servies depuis la même adresse que la vidéo, comme sur YouTube, restent présentes. Si une application cesse de fonctionner, retirez cette ligne.

### Jeux

```sh
PW_VPN_UDP='yes'
```

Les jeux et la voix ont besoin de l’UDP, et de nombreux serveurs gratuits ne le transmettent pas. Avec ce réglage, le conteneur teste jusqu’à huit serveurs actifs après connexion et garde celui qui fait passer l’UDP avec la plus faible latence. Cela prend environ trente secondes et les téléchargements peuvent se couper pendant ce temps. Il ne change pas de serveur pendant que quelqu’un joue. `devices` et `steps` affichent la latence.

## Vérifier l’IPv6

Le conteneur ne gère que l’IPv4. Si votre routeur distribue de l’IPv6, les appareils gardent l’adresse IPv6 et le DNS IPv6 du routeur : une partie de leur trafic passe donc directement par le routeur en dehors du VPN, même lorsqu’aucun serveur VPN ne fonctionne.

- **Comment le repérer :** les détails réseau de l’appareil affichent une adresse IPv6 ou un DNS IPv6 (longues adresses avec deux-points `:`), un site de vérification d’IP montre votre adresse ou pays habituel au lieu du pays du VPN, ou des sites s’ouvrent encore alors qu’aucun serveur VPN ne répond.
- **Comment corriger :** désactivez d’abord l’IPv6 dans les réglages du routeur (la plupart des téléviseurs, consoles et téléphones n’ont pas d’interrupteur IPv6 dédié). Sur Windows, vous pouvez aussi décocher **Protocole Internet version 6 (TCP/IPv6)** dans les propriétés de la carte réseau.

## Sans Linux : sur Mac ou Windows

Si vous n’avez pas d’ordinateur Linux allumé en permanence, vous pouvez lancer une passerelle web IPv4 au premier plan sur un ordinateur Mac ou Windows ordinaire pour des appareils choisis :

```sh
python -m proxy_workbench.vpn.home.desktop gateway --host 192.168.1.10 --device 192.168.1.60 --port 19101 --ipv4-only
```

- `--host` est l’adresse de cet ordinateur sur un réseau domestique privé (pas un Wi-Fi public ni une carte virtuelle).
- `--device` est l’adresse de chaque appareil autorisé à utiliser la passerelle (répétez `--device` pour en ajouter, jusqu’à 16).
- `--port` est un port de serveur personnel fixe ouvert dans Proxy Workbench (votre propre serveur TLS, Reality ou WireGuard, jamais un serveur d’inconnu).
- `--ipv4-only` confirme que l’IPv6 est désactivé sur l’appareil.

Ce qui reste sans risque :

- Le programme ne modifie ni les routes, ni les règles de pare-feu, ni le proxy système, ni l’ARP sur cet ordinateur, et n’active pas le transfert des paquets. Le partage de connexion Internet doit être désactivé.
- Quand vous l’arrêtez avec `Ctrl+C`, ou si le programme plante, le réseau de cet ordinateur reste exactement tel qu’il était avant.
- Si le port du serveur VPN s’arrête, change ou devient indisponible, la passerelle s’arrête et n’envoie pas le trafic web de l’appareil en direct.

Ce qu’il vous faut et limites honnêtes :

- Les ports 53, 80 et 443 doivent être libres sur `--host` (sur macOS, utiliser des ports inférieurs à 1024 demande des droits d’administrateur, par exemple `sudo`).
- Ce mode ne gère que HTTP et HTTPS en IPv4 avec un nom de site visible (SNI). L’UDP, les jeux en ligne et le SNI masqué (ECH) ne sont pas pris en charge.
- Sur chaque appareil, choisissez IPv4 en mode **Manuel** (ou **Statique**). Gardez sa propre adresse IP et son masque de sous-réseau. Réglez uniquement **Passerelle** et **DNS** sur l’adresse de l’ordinateur (`--host`). Pour rendre Internet normal à un appareil, remettez son IP et son DNS sur **Automatique**.

## Trafic nocturne des appareils de la maison

Vous pouvez voir quel appareil de la maison télécharge quel volume entre minuit et 06:00 et vers où, comptabilisé uniquement en mémoire sur cet ordinateur. Cette fonction est désactivée par défaut, conservée au maximum 24 heures (ou jusqu’au jour calendaire suivant), limitée à 512 lignes, jamais enregistrée dans un fichier ni envoyée à l’extérieur. Elle fonctionne uniquement en mode passerelle pour toute la maison, pas en mode DNS seul pour téléviseur.

- Sur Mac ou Windows, ajoutez `--night` à la commande `gateway` ci-dessus. Les totaux s’affichent lorsque vous appuyez sur `Ctrl+C`.
- Sur la passerelle Docker Linux, lancez la commande du conteneur avec `python -m proxy_workbench.vpn.home.night --gateway` et consultez les totaux actuels avec `python -m proxy_workbench.vpn.home.night show`.

## Quand un serveur s’arrête et comment revenir en arrière

Le conteneur doit rester actif pendant toute la durée où les appareils l’utilisent. En mode fermé par défaut, le blocage est actif dès le premier instant après le démarrage du conteneur (à l’exception d’une seconde ou deux lors du lancement) : lorsqu’aucun serveur VPN ne répond, le trafic **IPv4** de ces appareils est coupé au lieu de sortir en direct. Si l’IPv6 est désactivé sur le routeur ou l’appareil, rien ne sort en direct.

Pour rendre Internet normal à un appareil, remettez ses réglages IP et DNS sur **Automatique** (sur LG : réactivez **Définir automatiquement**).

Seul le téléviseur doit continuer, ou tout le monde ? Voyez [la télévision continue quand le VPN coupe](#la-télévision-continue-quand-le-vpn-coupe). `PW_VPN_WHEN_DOWN='direct'` laisse tous les appareils passer en direct.

Tous les réglages et le fonctionnement interne : [déploiement Docker](../automation/docker.md#home-gateway).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
