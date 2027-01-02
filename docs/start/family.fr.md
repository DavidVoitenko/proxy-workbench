---
layout: guide
lang: fr
title: "Famille et amis"
description: "Un seul lien de serveur pour vos proches, une nouvelle adresse en un message, les limites des invités sur téléphone et le partage des serveurs trouvés entre un téléphone et un ordinateur via le Wi-Fi domestique."
entrance: open
order: 15.5
---

# Famille et amis

[English](family.md)

Le panneau **Famille et amis** réunit les outils pour aider vos proches. Sur ordinateur, ouvrez **Internet**, choisissez **Toutes les méthodes et réglages**, puis cliquez sur **Famille et amis**. Sur Android, ouvrez **Plus** → **Aide** → **Famille et amis**.

Rien ne passe par un serveur du projet. Les liens contiennent eux-mêmes les données du serveur, et vous voyez toujours ce qui va changer avant d’ajouter quoi que ce soit.

## Ajouter le lien d’un proche

1. Collez le lien dans le champ prévu ou cliquez sur **Ouvrir un fichier contenant le lien** pour choisir un fichier `.txt`.
2. Cliquez sur **Voir ce qui va changer**. L’application vérifie le lien, ignore les serveurs déjà enregistrés et ne touche pas à vos réglages de protection.
3. Vérifiez l’adresse, puis cliquez sur **Ajouter à ma liste**. Le VPN ne se connecte pas et ne s’active pas tout seul.
4. Vous avez changé d’avis ? Déconnectez d’abord le VPN s’il est actif, puis cliquez sur **Annuler l’ajout** dans les 10 minutes. Le serveur ajouté est retiré de **Mes serveurs**.

Sur un téléphone ou une tablette Android, l’ordre est le même. Scannez le code ou collez le lien, vérifiez ce qui a été trouvé et touchez **Ajouter et se connecter**. Pour annuler, déconnectez le VPN, ouvrez **Famille et amis** et touchez **Annuler l’ajout**. C’est possible pendant 10 minutes tant que le système laisse l’application ouverte. Les serveurs ajoutés par la suite restent enregistrés.

Sur un téléphone Android, suivez [le guide Android](phone-android.fr.md). Sur un iPhone, suivez [le guide iPhone](phone-iphone.fr.md). S’il n’y a pas d’accès internet pour télécharger l’application, voyez [comment transmettre l’application sans internet](without-internet.fr.md).

## Partager un serveur ou inviter tous vos proches

Ouvrez **Partager un serveur ou en proposer un autre** dans **Famille et amis** :

- Pour un serveur personnel que vous avez le droit de partager, choisissez-le dans la liste et cliquez sur **Créer un lien et un code QR**. Vous pouvez ensuite cliquer sur **Copier le lien** ou **Enregistrer le fichier**. Seuls les serveurs chiffrés utilisant un protocole pris en charge et une adresse publique sont acceptés.
- Pour un même serveur domestique partagé avec des clés et des limites individuelles, cliquez d’abord sur **Partager ma connexion** (voir [comment partager votre connexion](help-relatives.fr.md)). Revenez ensuite dans **Famille et amis**, choisissez un invité dans la liste et consultez ou modifiez ses limites avec **Modifier les limites de cet invité**. Quand l’adresse de votre domicile change, envoyez à tout le monde [un seul message avec la nouvelle adresse](#prévenir-tout-le-monde-de-la-nouvelle-adresse-en-un-seul-message). Aucune nouvelle invitation n’est nécessaire.
- Vous vous êtes trompé dans les limites ? **Rétablir les limites précédentes** fonctionne pendant 10 minutes et remet la période précédente. La consommation de l’invité reste comptée.

Le lien, le code QR et le fichier contiennent la clé. Transmettez-les uniquement en privé.

## Prévenir tout le monde de la nouvelle adresse en un seul message

L’adresse ou le port de votre domicile peut changer : les anciennes invitations cessent alors de fonctionner. Inutile d’en renvoyer de nouvelles à chacun.

1. Le propriétaire ouvre **Partager un serveur ou en proposer un autre** et clique sur **Créer un message avec la nouvelle adresse**. Le partage doit être actif à ce moment-là.
2. L’application indique combien d’invités peuvent utiliser ce message et combien ont besoin d’une nouvelle invitation. Vous pouvez envoyer le texte, le code QR ou le fichier dans une discussion commune.
3. Chaque invité colle le message entier dans **Famille et amis** et clique sur **Voir ce qui va changer**. Sur Android, il peut le coller ou le scanner. L’application affiche la nouvelle adresse.
4. Après avoir cliqué sur **Changer l’adresse**, le serveur garde sa place dans la liste, son nom, son accès et ses limites. Si le VPN est actif, il bascule vers la nouvelle adresse. **Rétablir l’ancienne adresse** fonctionne pendant 10 minutes.

Le message est signé avec la clé du serveur : personne ne peut y glisser une autre adresse. Il ne contient aucune clé. Seuls les invités qui ont encore accès peuvent lire l’adresse. Quelqu’un que vous avez retiré ne peut pas ouvrir un nouveau message. Un ancien message ne rétablit pas une ancienne adresse.

Une nouvelle invitation reste nécessaire si vous avez changé le site de couverture ou créé de nouvelles clés. Envoyez un nouveau lien aux invités qui utilisent d’autres applications, par exemple sur iPhone : seuls Proxy Workbench et notre application Android comprennent ce message. Si votre domicile a un nom permanent à la place d’une adresse, rien n’a besoin de changer.

## Voir les invités sur un téléphone ou une tablette

1. Sur l’ordinateur, ouvrez **Partager un serveur ou en proposer un autre** et cliquez sur **Afficher les invités sur un téléphone ou une tablette**.
2. Connectez le téléphone ou la tablette au même Wi-Fi domestique et scannez le code avec l’appareil photo. N’importe quel appareil avec un navigateur convient, y compris un iPhone ou un iPad. Le navigateur signale le certificat de cet ordinateur : c’est normal.
3. La page affiche le nom, la consommation du jour, la période et les limites de chaque invité. Vous pouvez modifier les limites et rétablir les précédentes.

La page s’ouvre pour un seul appareil et pendant 15 minutes. Elle ne contient ni clé, ni lien, ni site visité. Pour la fermer plus tôt, touchez **Terminer** sur le téléphone ou cliquez sur **Désactiver** sur l’ordinateur.

## Demander de l’aide

1. Cliquez sur **Demander de l’aide**. L’application prépare un court rapport d’état qui contient uniquement des nombres et une catégorie prédéfinie. Il n’inclut aucune adresse de serveur, aucun nom et aucune clé.
2. Relisez le texte et envoyez-le vous-même avec **Copier le rapport** ou **Enregistrer le fichier**.
3. Quand la personne qui vous aide vous renvoie un nouveau lien ou un fichier `.txt`, collez-le ou ouvrez-le dans ce même panneau, vérifiez les changements et confirmez chaque étape.

## Partager les serveurs trouvés via le Wi-Fi domestique

Deux de vos appareils sur le même Wi-Fi domestique peuvent se transmettre les serveurs publics qui ont fonctionné aujourd’hui. Cela fonctionne entre deux ordinateurs, un ordinateur et un téléphone Android, ou deux téléphones. Ouvrez **Famille et amis** et allez à **Partager les serveurs trouvés via le Wi-Fi domestique**.

1. Les deux appareils doivent autoriser les serveurs publics. Aucun serveur privé n’est jamais transmis. Le transfert passe directement par le Wi-Fi, hors VPN, et reste indisponible lorsque les réglages de protection stricts sont activés.
2. Sur l’appareil qui dispose de serveurs publics fonctionnels, cliquez ou touchez **Partager une fois**. L’accès reste ouvert pendant 5 minutes pour un maximum de 8 serveurs publics ayant réussi le test au cours des dernières 24 heures.
3. Transmettez le code à l’autre appareil. Un téléphone le scanne avec l’appareil photo. Pour un ordinateur, envoyez-vous le code depuis le téléphone dans n’importe quelle messagerie, puis collez-le. Choisissez ensuite **Recevoir une fois et afficher la liste**. Chaque code ne sert qu’une fois et le transfert est chiffré.
4. Vérifiez la liste affichée, puis cliquez ou touchez **Ajouter à ma liste** si vous voulez garder les serveurs. Pour arrêter plus tôt, cliquez sur **Désactiver** sur l’ordinateur ou touchez **Arrêter le partage** sur le téléphone Android.

Découvrez ce que les différents propriétaires de serveurs peuvent voir dans [Est-ce sûr ?](is-it-safe.fr.md).

## Si ça n’a pas marché

- **Le lien a été refusé.** Seul un lien complet et chiffré de 2048 caractères maximum avec une adresse publique est accepté. Les listes, les proxys non chiffrés et les adresses locales sont refusés.
- **Le partage via le Wi-Fi domestique est indisponible.** Vérifiez que les deux appareils sont sur le même Wi-Fi domestique, qu’ils autorisent les serveurs publics et qu’ils n’utilisent pas de mode de protection strict.
- **Le code d’association ne fonctionne plus.** Un code expire après 5 minutes ou une seule utilisation. Fermez le partage ou cliquez sur **Désactiver**, puis recommencez avec **Partager une fois**.
- **Le message avec la nouvelle adresse ne fonctionne pas.** Collez le message entier. Si votre accès a pris fin ou si le propriétaire a changé les clés, demandez une nouvelle invitation.
- **Impossible d’annuler un ajout.** Arrêtez d’abord le VPN. L’annulation n’est plus proposée non plus si le serveur a ensuite été désactivé, remplacé ou sélectionné.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
