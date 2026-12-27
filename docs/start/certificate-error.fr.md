---
layout: guide
lang: fr
title: "Erreur de certificat : interception ou réseau normal ?"
description: "Ce qu’il faut vérifier quand le navigateur alerte sur un certificat, pour distinguer une usurpation d’un problème d’horloge, de Wi-Fi ou de réseau professionnel."
entrance: both
order: 2.5
---

# Erreur de certificat : interception ou réseau normal ?

[English](certificate-error.md)

Votre navigateur alerte à propos du certificat d’un site ou indique que la connexion n’est pas privée, et vous voulez savoir s’il est sûr de continuer.

1. Arrêtez-vous et ne forcez pas le passage. Ne saisissez jamais de mots de passe, de données de carte ou de codes sur une page affichant une alerte de certificat.
2. Vérifiez la date et l’heure de votre appareil. Une horloge ou un fuseau horaire incorrect fait paraître des certificats valides comme expirés ou pas encore valides ([aide Chrome](https://support.google.com/chrome/answer/6098869), [aide Firefox](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Activez l’heure automatique et rechargez la page.
3. Vérifiez le Wi-Fi public et les serveurs d’inconnus. À l’hôtel ou dans un café, terminez d’abord la page de connexion du réseau. Si un serveur gratuit ou un proxy est actif, déconnectez-vous ou changez de serveur. Lisez comment se font les [vérifications de certificats](../vpn/certificate-errors.md) et comment l’application gère les serveurs publics ([Protection contre les serveurs d’inconnus](../vpn/strangers-servers.md)).
4. Vérifiez s’il s’agit d’un réseau professionnel ou d’un antivirus qui analyse le HTTPS. Ouvrez les détails de l’alerte pour voir l’émetteur du certificat et demandez à votre administrateur informatique. Pour tester votre propre service HTTPS interne dans Proxy Workbench, approuvez uniquement la racine vérifiée par SHA-256 fournie par l’administrateur pour ce seul site ([CA d’entreprise pour un seul service](../gateway/personal-ca.md), [CA d’entreprise](../gateway/corporate-ca.md)).
5. Attendez-vous à une alerte locale lors du transfert Wi-Fi hors ligne. Quand vous recevez l’application avec [Transmettre l’application sans internet](without-internet.fr.md), le navigateur alerte car la page est servie depuis l’appareil de l’autre personne. Utilisez uniquement un code QR montré par une personne de confiance. Vérifiez l’adresse sur son écran avant d’entrer le nombre.
6. Vérifiez si un seul site échoue sur différents réseaux. Si les autres sites HTTPS s’ouvrent normalement, le propriétaire du site a peut-être un certificat expiré ou mal configuré.

## Si ça n’a pas marché ou si vous avez déjà continué

Déconnectez-vous des serveurs d’inconnus et revenez à votre connexion normale ou à [votre propre serveur](own-server.fr.md). Si vous avez saisi un mot de passe ou un numéro de carte après une alerte, suivez les étapes de récupération dans [Est-ce sûr ?](is-it-safe.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
