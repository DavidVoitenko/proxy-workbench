---
layout: guide
lang: fr
title: "VPN sans inscription, sans pub ni pièce d’identité"
description: "Proxy Workbench ne demande aucun compte, n’affiche aucune pub et ne réclame ni passeport, ni e-mail, ni téléphone. Connectez-vous et sachez quoi vérifier."
entrance: open
order: 4.2
---

# VPN sans inscription, sans pub ni pièce d’identité

[English](no-account-no-ads.md)

Proxy Workbench et **Workbench VPN** ne demandent aucune inscription, n’affichent aucune publicité et ne réclament ni document, ni e-mail, ni numéro de téléphone, ni carte bancaire, ni vérification d’âge. Téléchargez l’application, ouvrez-la et cliquez sur **Se connecter**.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

## Comment se connecter sans inscription

1. Téléchargez Proxy Workbench pour votre ordinateur ou **Workbench VPN** pour Android depuis la [page de téléchargement](https://proxyworkbench.com/download.fr.html). Sur Windows et Mac, vérifiez d’abord la somme de contrôle SHA-256 ([avertissements de téléchargement](../program/download-warnings.md#if-your-system-warns-about-a-download)).
2. Ouvrez directement l’application : il n’y a ni écran d’inscription, ni formulaire d’e-mail, ni étape de paiement.
3. Cliquez sur **Se connecter**. Lisez le premier message sur les serveurs gratuits, puis touchez **Compris, se connecter** (ou **Seulement sans serveurs d’inconnus** pour les éviter).
4. Attendez **Vous êtes connecté** (ou **Connecté** sur Android). Quand vous avez fini, cliquez sur **Se déconnecter**.

Pour iPhone ou iPad, voir [Un VPN gratuit sur iPhone sans ordinateur](iphone-without-computer.fr.md). Pour utiliser uniquement le navigateur sans installer de logiciel de bureau, voir [Extension de navigateur](extension.fr.md).

## Comment cela fonctionne ici

- **Aucun compte.** Il n’y a ni profil utilisateur, ni identifiant, ni serveur à nous.
- **Sans pub ni suivi.** Il n’y a ni bannière, ni régie publicitaire, ni statistique d’usage, ni rapport de plantage automatique. Chaque adresse contactée par l’application est listée dans [Confidentialité](../privacy.md).
- **Aucun document.** Aucun passeport, carte d’identité, numéro de téléphone, e-mail ni moyen de paiement n’est jamais demandé.
- **Code ouvert et fichiers vérifiés.** Le code source est ouvert ([AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) sur ordinateur, [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) sur Android) avec des sommes de contrôle SHA-256 pour chaque version.

## Que vérifier dans tout VPN gratuit

- **Pourquoi est-il gratuit ?** Un serveur coûte de l’argent. Vérifiez si l’application se finance par la publicité, la vente de vos données de navigation ou des offres payantes. Proxy Workbench lit des listes ouvertes de serveurs tiers au lieu de gérer son propre parc payant.
- **Autorisations de l’application.** Sur Android, **Workbench VPN** demande uniquement l’autorisation VPN, l’appareil photo seulement pour les codes QR, et ses propres mises à jour ([guide des autorisations](android-permissions.fr.md)).
- **Sortie propre et maîtrise.** Préférez des outils open source qui permettent de [désactiver ou supprimer le VPN](turn-off-vpn.fr.md) proprement et de passer à [votre propre serveur](own-server.fr.md) dès que vous avez besoin de confiance.

## Pourquoi est-il gratuit sans pub ni compte ?

Proxy Workbench est un programme open source qui vous connecte via des listes publiques de serveurs et proxys tiers, ou via votre propre clé. Il n’a ni abonnement, ni régie publicitaire, ni compte utilisateur à gérer.

## Absence d’inscription veut-elle dire que je suis invisible ?

Non. Celui qui gère un serveur gratuit voit tout de même votre adresse IP et le nom des sites que vous ouvrez. Ne saisissez jamais de mots de passe, n’ouvrez pas votre banque en ligne et n’envoyez pas de documents via les serveurs d’inconnus ([Est-ce sûr ?](is-it-safe.fr.md)).

## Puis-je aussi l’utiliser sur un téléphone sans compte ?

Oui. Sur Android 10 ou plus récent, installez **Workbench VPN** depuis la page de téléchargement et connectez-vous d’un simple appui sans créer de profil ([guide Android](phone-android.fr.md)).

## Si ça n’a pas marché

- **Votre système avertit au sujet d’un téléchargement non signé.** Comparez le SHA-256 sur la page de téléchargement avant de l’ouvrir ([détails](../program/download-warnings.md#if-your-system-warns-about-a-download)).
- **Aucun serveur gratuit n’a répondu.** Cliquez sur **Réessayer**, essayez un autre pays ou lisez [Ça ne fonctionne pas](it-does-not-work.fr.md).
- **Vous avez besoin de votre banque ou de vos comptes.** Les serveurs gratuits appartiennent à des inconnus ; utilisez plutôt [votre propre serveur](own-server.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
