---
layout: guide
lang: fr
title: "De quelles autorisations Workbench VPN a-t-il besoin sur Android ?"
description: "Vérifiez pourquoi Android demande l’accès VPN, l’appareil photo, les notifications et les mises à jour."
entrance: open
order: 2.1
---

# De quelles autorisations Workbench VPN a-t-il besoin sur Android ?

[English](android-permissions.md)

Votre téléphone indique que l’application peut surveiller le trafic, et vous devez décider si vous l’autorisez.

1. Vérifiez que la demande est apparue juste après avoir touché **Se connecter** dans [Workbench VPN](phone-android.fr.md). Annulez si vous n’avez pas lancé de connexion.
2. Décidez à qui vous faites confiance pour la connexion. L’accès VPN permet à l’application d’acheminer le trafic. La personne qui gère un serveur peut voir les sites que vous visitez. [Qui voit quoi](is-it-safe.fr.md)
3. Comparez les autres demandes à la liste ci-dessous. Vérifiez les autorisations dans les réglages du téléphone à l’aide des [instructions d’Android](https://support.google.com/android/answer/9431959).

## À quoi servent les autorisations

| Autorisation | Utilité |
| --- | --- |
| Internet et état du réseau | Se connecter aux serveurs et détecter les changements de réseau. |
| Service de premier plan et son type dédié aux VPN | Maintenir la connexion active lorsque vous quittez l’application. |
| Notifications | Afficher l’état de la connexion et les commandes VPN. |
| Lancement après un redémarrage | Vérifier l’état précédent du VPN et se reconnecter ou vous prévenir qu’il est coupé. |
| Appareil photo | Scanner un code QR quand vous le demandez. Vous pouvez coller un lien à la place. |
| Biométrie | Demander au système de vérifier votre identité si vous avez activé le verrouillage de l’application. |
| Installer des paquets et mettre à jour sans redemander | Transmettre à Android une mise à jour vérifiée de Workbench VPN lui-même. Android peut l’installer automatiquement quand c’est autorisé. |

Pour vous laisser choisir des applications, le VPN demande à Android quelles applications sont installées. Leurs noms restent sur votre téléphone. La liste d’autorisations d’[AndroidManifest.xml](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/AndroidManifest.xml) ne comprend ni le micro, ni les contacts, ni les messages, ni la localisation, ni l’accès à tous les fichiers. Ouvrir un fichier que vous choisissez donne accès à ce fichier. Consultez la page [Confidentialité](../privacy.md) pour savoir quelles données l’application conserve et quels services elle contacte.

## Si une demande vous semble inhabituelle

Annulez et [vérifiez d’où vient l’application](phone-android.fr.md). N’accordez pas d’autorisations supplémentaires à la demande de quelqu’un dans une messagerie. Pour obtenir de l’aide, partagez uniquement le texte de la demande sans codes ni données personnelles.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
