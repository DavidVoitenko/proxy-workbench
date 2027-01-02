---
layout: guide
lang: fr
title: "Quel VPN gratuit choisir : comparaison honnête"
description: "Comparez les listes de serveurs ouverts, les offres gratuites de VPN connus, Tor, Psiphon et votre propre serveur avec les liens officiels et les compromis."
entrance: open
order: 69
---

# Quel VPN gratuit choisir : comparaison honnête

[English](which-free-vpn.md)

Aucun VPN gratuit ne convient à tous les usages, car les serveurs coûtent de l’argent et chaque formule gratuite fait des compromis sur la confidentialité, les limites ou la stabilité pour rester gratuite. Choisissez ci-dessous le type qui correspond à votre besoin réel.

<p class="actions"><a class="button" href="https://proxyworkbench.com/download.fr.html">Télécharger Proxy Workbench</a></p>

| Type | Points forts | Limites et risques | Idéal pour |
| --- | --- | --- | --- |
| **Serveurs publics ouverts** (Proxy Workbench, [VPN Gate](https://www.vpngate.net/)) | Gratuit, sans compte, clients open source ([Connexion](connect.fr.md), [note VPN Gate](vpn-gate.fr.md)) | Gérés par des inconnus qui voient votre IP et le nom des sites ; les serveurs apparaissent et disparaissent | Lecture et vidéo publiques sans connexion à un compte |
| **Offres gratuites de services connus** ([Proton VPN Free](https://protonvpn.com/free-vpn), [Windscribe Free](https://windscribe.com/features/use-for-free), [Cloudflare WARP](https://www.cloudflare.com/application/terms/)) | Règles publiées et serveurs gérés ; Proton Free offre des données illimitées sur 1 appareil sans pub avec des applications open source ; Windscribe Free offre 10 Go/mois avec e-mail (2 Go sans) dans 10 pays | Compte requis pour les offres VPN, limites d’appareils, de données et de pays ; Cloudflare WARP ne change pas de pays et voit votre vraie IP lorsqu’il est utilisé seul | Usage quotidien dans ces limites si vous faites confiance à l’entreprise |
| **[Tor](https://www.torproject.org/)** ([manuel](https://tb-manual.torproject.org/)) | Gratuit, open source, réseau de bénévoles à plusieurs relais pour qu’aucun serveur ne voie à la fois votre IP et le site ; les [ponts](https://tb-manual.torproject.org/bridges/) aident sur les réseaux stricts | Délai plus élevé par conception, inadapté aux jeux et aux appels, vérifications fréquentes sur les sites (CAPTCHA) | Navigation web où la vie privée compte |
| **[Psiphon](https://psiphon.ca/)** | Gratuit, open source, sans compte ; bascule automatiquement entre VPN, SSH et proxy HTTP | La version gratuite affiche des publicités et vise l’accès plutôt que l’anonymat | Accès rapide quand les protocoles VPN classiques sont bloqués |
| **Votre propre serveur (VPS)** ([guide](buy-own-vpn.fr.md), [configuration](own-server.fr.md)) | IP dédiée, connexion plus stable, adaptée aux comptes et e-mails ; aucun inconnu ne voit votre trafic (l’hébergeur voit la facturation et le trafic) | Coûte environ 2 à 7 $ ou 2 à 7 € par mois, demande une courte configuration, un pays par serveur | Travail quotidien, comptes privés et opérations bancaires avec prudence |

Proxy Workbench peut utiliser les serveurs publics ouverts, Tor, Cloudflare WARP, votre propre copie de Psiphon et votre propre serveur dans une seule application open source ([Tor et WARP](../vpn/tor-and-warp.md)).

## Comment choisir en toute sécurité

1. Décidez si vous avez seulement besoin de sites publics et de vidéo, ou de comptes, d’e-mails et de travail.
2. Faites correspondre ce besoin à une ligne ci-dessus : n’utilisez pas les serveurs ouverts d’inconnus pour vos mots de passe ou votre banque ([Est-ce sûr ?](is-it-safe.fr.md)).
3. Téléchargez uniquement depuis le site officiel et vérifiez les sommes de contrôle SHA-256 quand elles sont fournies ([avertissements de téléchargement](../program/download-warnings.md#if-your-system-warns-about-a-download)).
4. Une fois connecté, vérifiez ce que les sites voient réellement sur [vpn-check](https://proxyworkbench.com/vpn-check.fr.html) et lisez [proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.fr.md).

## Pourquoi certains VPN gratuits sont-ils risqués ?

Faire tourner des serveurs coûte de l’argent. Si un service n’explique pas comment il est financé (abonnements payants, subventions, publicités ou relais bénévoles), méfiez-vous de sa politique de confidentialité, de ses autorisations et de son suivi.

## Tor est-il identique à un VPN ?

Non. Tor fait passer le trafic du navigateur par plusieurs relais bénévoles afin qu’aucun relais ne voie à la fois qui vous êtes et quel site vous ouvrez, tandis qu’un VPN classique envoie le trafic par un seul serveur auquel vous faites confiance.

## Quand vaut-il mieux louer son propre serveur plutôt qu’un VPN gratuit ?

Quand vous avez besoin du même pays chaque jour, de vidéo ou d’appels stables, ou d’un accès à vos comptes et e-mails sans partager d’adresse IP avec des inconnus.

## Si ça n’a pas marché

- **Rien ne se connecte sur un réseau strict.** Essayez les ponts Tor ([détails](../vpn/tor-and-warp.md)) ou lisez [Seuls les sites autorisés s’ouvrent](allowed-sites-only.fr.md).
- **Les sites affichent sans cesse des CAPTCHA.** Les adresses de sortie partagées déclenchent des contrôles supplémentaires ; changez de serveur ou utilisez [votre propre serveur](own-server.fr.md).
- **Vous ne savez pas qui voit votre trafic.** Comparez toutes les méthodes dans [proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
