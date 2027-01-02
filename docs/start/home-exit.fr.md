---
layout: guide
lang: fr
title: "Utiliser la connexion de chez soi en voyage"
description: "Connexion internet de chez soi en voyage · WireGuard · home_exit"
entrance: open
order: 34.3
---

# Utiliser la connexion de chez soi en voyage

[English](home-exit.md)

En voyage, vous préférerez peut-être que les sites voient votre connexion domestique plutôt que le Wi-Fi d’un hôtel. Le [guide de la passerelle domestique](home-gateway.fr.md) concerne les appareils situés sur votre réseau domestique. Cette page explique comment, loin de chez vous, faire passer votre ordinateur portable ou votre téléphone par votre ordinateur à la maison.

Tout est désactivé par défaut. Vous n’activez la fonction qu’après avoir consulté l’aperçu et confirmé.

## Dans la fenêtre de l’application

Aucune commande, aucun droit d’administrateur et aucun WireGuard ne sont nécessaires ici. L’application ouvre un port sur le routeur, attribue un code propre à chacun de vos appareils et indique qui est connecté.

Il vous faut un ordinateur à la maison qui reste allumé sans se mettre en veille, ainsi que le téléphone ou l’ordinateur portable que vous emportez. Commencez chez vous, avant de partir.

1. Ouvrez **Internet → Toutes les méthodes et réglages → Pour les utilisateurs avertis → Passer par chez soi en voyage**.
2. Cliquez sur **Vérifier mon réseau domestique**. L’application demande l’adresse de votre domicile au routeur et au serveur `stun.cloudflare.com`. La vérification n’ouvre rien. Si un VPN est activé pour tout l’ordinateur, coupez-le d’abord.
3. Si votre domicile est joignable de l’extérieur, donnez un nom à l’appareil et cliquez sur **Voir ce qui va changer**. L’application affiche les ports concernés. Cliquez ensuite sur **Activer**.
4. Un code QR s’affiche. Sur le téléphone, scannez-le dans Workbench VPN ou dans une autre application VPN compatible VLESS. Pour un ordinateur portable, cliquez sur **Copier l’invitation** et ajoutez-la dans Proxy Workbench comme votre propre clé.
5. Faites un essai avant de partir : coupez le Wi-Fi du téléphone et connectez-vous via l’internet mobile. La fenêtre affiche alors « Vérifié de l’extérieur ».

Cliquez sur **Ajouter un appareil** pour chaque appareil supplémentaire. Vos propres appareils n’ont aucune limite de trafic ni de durée. Un même code fonctionne au maximum depuis deux adresses à la fois.

La liste montre quels appareils sont en ligne, quand chacun s’est connecté pour la dernière fois et combien de données il a transférées. L’application n’affiche ni n’enregistre les sites que vous ouvrez. Si vous perdez un téléphone, cliquez sur **Retirer** à côté de son nom : son code cesse aussitôt de fonctionner. **Désactiver** déconnecte tout le monde et ferme le port sur le routeur. Les codes sont conservés pour la prochaine fois.

Cochez **Activer automatiquement au lancement de l’application** si vous craignez une coupure de courant. Après un redémarrage, l’application attend le réseau et le routeur puis rouvre l’accès. L’application elle-même doit démarrer avec l’ordinateur, ce qui se règle dans ses paramètres.

### Ce que voient les autres

- Les sites voient l’adresse de votre domicile. Tout ce que font vos appareils semble fait depuis chez vous.
- Vos appareils n’accèdent pas au réseau domestique, au routeur ni à cet ordinateur. Le port de messagerie 25 est fermé.
- Le trafic passe deux fois par votre fournisseur d’accès domestique : d’abord vers votre domicile, puis vers le site. Le débit montant de votre connexion domestique constitue la limite.

### Quand votre domicile n’est pas joignable

| Réponse de la vérification | Ce que cela signifie | Que faire |
| --- | --- | --- |
| Le routeur n’ouvre pas les ports tout seul | UPnP et NAT-PMP sont désactivés dans le routeur | Activez l’un des deux et vérifiez de nouveau. Ou ouvrez le port à la main comme décrit ci-dessous |
| Plusieurs foyers derrière une seule adresse (CGNAT) | Le fournisseur ne vous a pas attribué d’adresse IPv4 dédiée | Demandez à votre fournisseur une adresse IPv4 publique dédiée |
| Double NAT | Votre routeur se trouve derrière un autre routeur ou le modem du fournisseur | Passez l’appareil extérieur en mode pont ou ouvrez le port sur les deux |
| Uniquement les réseaux avec IPv6 | Votre domicile n’est pas joignable en IPv4, mais il l’est en IPv6 | Activez-le. Les réseaux sans IPv6, comme de nombreux hôtels, ne pourront pas se connecter |

Pour ouvrir un port à la main, cherchez « Redirection de port » (ou « Port forwarding ») dans les réglages de votre routeur. Saisissez le numéro de port et l’adresse de l’ordinateur indiqués par l’application, en TCP et UDP. Le numéro est identique à l’extérieur et à l’intérieur. Cochez ensuite « J’ai ouvert moi-même le port sur le routeur » dans la fenêtre. Sur la même page du routeur, comparez l’adresse internet (WAN) avec celle affichée dans la fenêtre. Si elles diffèrent, votre domicile est derrière l’adresse de votre fournisseur et ouvrir un port ne suffira pas.

Si vous ne pouvez pas modifier le réseau, deux autres solutions existent. [Tailscale](#méthode-2--nœud-de-sortie-tailscale) traverse ces réseaux tout seul. [Votre propre serveur](buy-own-vpn.fr.md) ne dépend pas de votre connexion domestique, mais les sites voient l’adresse du serveur et non celle de votre domicile.

### Quand l’adresse de votre domicile change

Votre fournisseur peut attribuer une autre adresse à votre domicile. Les anciens codes cessent alors de fonctionner, et l’appareil dans la liste en demande un nouveau. Comme c’est difficile à faire en déplacement, configurez à l’avance un nom qui suit l’adresse (DDNS) : beaucoup de routeurs le proposent. Saisissez ce nom dans **Nom de votre domicile sur internet (DDNS), si vous en avez un** avant d’activer la sortie.

## Méthode 1 : commandes pour WireGuard

Vous pouvez prêter la connexion de votre ordinateur personnel à vos propres appareils en voyage grâce à deux méthodes intégrées :

L’appareil en déplacement envoie son trafic IPv4 par votre ordinateur à la maison. Configurez d’abord le transfert des paquets, le NAT et le DNS chez vous. L’IPv6 peut continuer à sortir directement. Coupez le tunnel pour retrouver votre réseau habituel.

`0.0.0.0/0` · DNS `10.66.0.1`

## 1. WireGuard · UDP 51820

Laissez l’ordinateur à la maison allumé sans mise en veille. Remplacez HOST par une adresse WireGuard joignable. Derrière un CGNAT, vous aurez peut-être besoin d’un relais existant (`--relay HOST:PORT` au lieu de `--endpoint`). L’aperçu vérifie vos paramètres sans ouvrir de port ni tester l’accessibilité. Sans adresse, la valeur par défaut reste locale à cet ordinateur.

```sh
proxy-workbench peers presets
proxy-workbench peers preview --preset home_exit --endpoint HOST:51820
```

## 2. CODE → WireGuard

Sur le même ordinateur à la maison et avec le même dossier de données, remplacez CODE par la confirmation affichée par l’aperçu dans les deux minutes. Exécutez les deux commandes dans l’ordre. Collez le ticket à usage unique lorsque la deuxième commande attend une saisie. Il expire au bout de 15 minutes par défaut.

```sh
proxy-workbench peers invite --confirm CODE
proxy-workbench peers claim --ticket-stdin
```

Envoyez en privé uniquement le profil client généré vers l’autre appareil et importez-le dans WireGuard. Gardez le profil hôte de la commande suivante sur l’ordinateur à la maison. Appliquez-le sur cet ordinateur et limitez l’accès avec votre pare-feu avant de vous connecter. Les commandes préparent les fichiers ; WireGuard, le routage et les restrictions de ports doivent être configurés séparément. Cette connexion directe passe hors du VPN actuel : laissez-la désactivée si cela entre en conflit avec votre protection.

```sh
proxy-workbench peers wg-host
```

## 3. PEER_ID

Coupez le tunnel, relevez l’identifiant et remplacez PEER_ID. Après révocation ou expiration, appliquez le profil hôte mis à jour ou retirez l’appareil dans WireGuard. Une copie déjà importée reste active tant qu’elle n’est pas mise à jour.

```sh
proxy-workbench peers status --json
proxy-workbench peers revoke --peer PEER_ID
proxy-workbench peers wg-host
```

## Méthode 2 : nœud de sortie Tailscale

Si vous utilisez déjà Tailscale sur vos propres appareils, il gère lui-même la traversée du NAT sans modifier le routeur :

1. Installez Tailscale sur votre ordinateur à la maison et connectez-vous à votre compte personnel.
2. Dans les réglages Tailscale de cet ordinateur, activez **Advertise exit node** (sous Linux : `tailscale set --advertise-exit-node`).
3. Approuvez l’ordinateur à la maison comme nœud de sortie dans la console d’administration Tailscale. Gardez-le personnel et sans balise (untagged) si vous voulez que Workbench sous Linux le gère.
4. Sur votre appareil en déplacement :
   - **Linux avec Proxy Workbench :** suivez [Utiliser un nœud de sortie Tailscale personnel](../gateway/tailnet-exit.md) ou exécutez `proxy-workbench tailnet-exit list`, puis `preview`, puis `apply --confirm`. Vous pouvez aussi ouvrir **Passerelle → Sortie domestique via Tailscale** dans l’application de bureau.
   - **Windows, macOS, Android, iPhone :** ouvrez l’application Tailscale, choisissez **Exit Node** et sélectionnez votre ordinateur à la maison.
5. Lorsque vous avez terminé, désactivez le nœud de sortie dans Tailscale (ou exécutez `proxy-workbench tailnet-exit clear --node <NODE_ID> --confirm` sous Linux).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
