---
layout: guide
lang: fr
title: "Démarrage automatique du VPN sur iPhone : Wi-Fi inconnu et applications choisies"
description: "Créez un bouton VPN dans Raccourcis et connectez-vous automatiquement à l’ouverture d’une application ou sur un Wi-Fi inconnu."
entrance: open
order: 14.1
---

# Démarrage automatique du VPN sur iPhone : Wi-Fi inconnu et applications choisies

[English](iphone-auto-vpn.md)

Sur iPhone ou iPad, configurez [sing-box](iphone-auto-switch.fr.md) ou [votre propre profil IKEv2](iphone-built-in-vpn.fr.md). Connectez-vous une première fois, autorisez la configuration VPN et vérifiez qu’elle apparaît dans **Réglages → VPN**. Le profil de proxy Wi-Fi ne crée pas de connexion VPN.

## Un bouton pour se connecter ou basculer

1. Ouvrez **Raccourcis**, touchez **+**, recherchez VPN et choisissez **Définir le VPN** (disponible à partir d’iOS 16.4). Choisissez **Se connecter** et le VPN enregistré. Utilisez **Se connecter** pour les démarrages automatiques afin qu’un second déclenchement laisse le VPN activé.
2. Nommez le raccourci « Activer le VPN ». Touchez son bouton de lecture et vérifiez l’état du VPN dans **Réglages**. Si l’application n’apparaît pas dans la liste, ouvrez-la et lancez la connexion une première fois. Avec [Karing](https://apps.apple.com/app/id6472431552), vous pouvez aussi utiliser sa propre action réglée sur **ON**.
3. Pour vous connecter en un geste, ouvrez le menu du raccourci et choisissez **Sur l’écran d’accueil**. Pour un interrupteur manuel, dupliquez le raccourci et choisissez **Basculer** au lieu de **Se connecter**. Un second appui peut vous déconnecter et exposer votre adresse : gardez ce bouton séparé des automatisations.
4. Pour passer à un autre VPN enregistré, dupliquez « Activer le VPN » et choisissez l’autre configuration. Pour changer de serveur dans sing-box, choisissez un profil dans l’application. Le profil automatique peut changer de serveur tout seul.

## À l’ouverture d’une application

1. Dans **Raccourcis → Automatisation**, touchez **+**, choisissez **App** et sélectionnez une ou plusieurs applications.
2. Choisissez **Est ouverte**, puis **Exécuter immédiatement** si l’option est proposée. Touchez **Suivant** et choisissez « Activer le VPN ». Si une automatisation vide s’ouvre, ajoutez **Exécuter le raccourci** et sélectionnez « Activer le VPN ».
3. Enregistrez, ouvrez une application choisie et vérifiez dans **Réglages → VPN**. Le VPN s’active pour tout l’appareil. La connexion peut prendre un instant : connectez-vous avant d’ouvrir l’application si même la toute première requête doit passer par le VPN.

## Lors de la connexion à un Wi-Fi inconnu

1. Dans **Raccourcis → Automatisation**, touchez **+**, choisissez **Wi-Fi**, puis la connexion à un réseau et **N’importe quel réseau**. Choisissez **Exécuter immédiatement** si l’option est proposée.
2. Ouvrez **Nouvelle automatisation vide** et ajoutez **Obtenir les détails du réseau**. Choisissez **Wi-Fi** et **Nom du réseau**. Autorisez l’accès si le téléphone le demande afin que le raccourci puisse lire le nom.
3. Ajoutez **Si**. Si **Nom du réseau** correspond exactement au nom de votre Wi-Fi domestique, ajoutez **Arrêter ce raccourci**. Sous **Sinon**, ajoutez **Exécuter le raccourci** → « Activer le VPN ». Enregistrez. À la maison, cela ne touche pas à une connexion déjà active. Si vous voulez aussi le VPN à la maison, lancez « Activer le VPN » à chaque connexion Wi-Fi sans condition.
4. Testez sur un autre réseau de confiance. Un nom de réseau peut être imité. Si l’option **N’importe quel réseau** n’existe pas, sélectionnez des réseaux précis ou lancez le VPN quand vous quittez votre réseau domestique. Sur d’anciennes versions d’iOS, vous devrez peut-être confirmer chaque exécution.

[Guide Apple sur les déclencheurs d’automatisation](https://support.apple.com/guide/shortcuts/apdfbdbd7123/ios) · [Connexion à la demande](https://support.apple.com/guide/platform-support/sup7e57396ba/web)

## Désactiver l’automatisation

Ouvrez **Raccourcis → Automatisation**, sélectionnez la règle et désactivez-la, ou faites glisser vers la gauche pour la supprimer. Cela ne coupe pas un VPN déjà actif. Déconnectez-vous dans l’application ou dans **Réglages → VPN** quand vous voulez retrouver un accès Internet normal. Si le VPN se reconnecte tout seul, vérifiez **Connexion à la demande** dans les réglages VPN ou [supprimez la configuration](turn-off-vpn.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
