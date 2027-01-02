---
layout: guide
lang: fr
title: "Que choisir : proxy, VPN, Tor ou DNS"
description: "Ce qu’est un VPN, ce que voit votre fournisseur, et ce que chaque solution cache au fournisseur, au site et au propriétaire du serveur."
entrance: open
order: 4.5
---

# Que choisir : proxy, VPN, Tor ou DNS

[English](vpn-proxy-tor-dns.md)

## Qu’est-ce qu’un VPN et que voit le fournisseur

Un VPN est un chemin chiffré entre votre appareil et un autre ordinateur, le serveur. Les sites sont ouverts depuis ce serveur. Votre fournisseur d’accès voit que vous vous connectez au serveur, quand et quel volume de données circule, mais pas quels sites vous ouvrez. C’est le propriétaire du serveur qui le voit. Un VPN ne vous rend donc pas invisible : il déplace votre confiance du fournisseur vers le propriétaire du serveur.

<!-- who-sees -->

## Ce qui est caché à qui

| Méthode | Au fournisseur : les sites que vous ouvrez | Au site : votre adresse | Au propriétaire du serveur |
| --- | --- | --- | --- |
| Proxy | En général non cachés | Cachée, dans le programme qui l’utilise | Voit votre adresse et les sites |
| VPN | Cachés | Cachée | Voit votre adresse et les sites |
| Tor | Cachés | Cachée | Aucun propriétaire unique ne voit les deux |
| DNS chiffré | Seulement les recherches d’adresse : le fournisseur peut souvent deviner le site | Non cachée | Le service DNS voit votre adresse et les noms demandés |

**Proxy.** C’est un intermédiaire pour un seul programme, par exemple un navigateur. La plupart des proxys gratuits n’utilisent pas de chiffrement, donc votre fournisseur voit aussi les sites.

**VPN.** Il fait passer le navigateur, ou tout l’ordinateur, par un serveur. Les appels dans le navigateur et certains programmes peuvent passer hors du VPN tant que [tout l’ordinateur](whole-computer.fr.md) n’est pas couvert.

**Tor.** Il fait passer la connexion par plusieurs serveurs appartenant à différentes personnes. C’est lent. Votre fournisseur peut voir que vous utilisez Tor, et beaucoup de sites se méfient de ses adresses. Le dernier serveur voit le site, mais pas votre adresse. [Tor dans l’application](../vpn/tor-and-warp.md).

**DNS chiffré.** Il cache uniquement la question « quelle est l’adresse de ce site » et empêche qu’elle soit falsifiée. Il aide contre les blocages simples, mais ce n’est pas un VPN.

Avec toutes ces méthodes, le site vous reconnaît dès que vous vous connectez à un compte. Avec `https://`, le propriétaire d’un serveur voit le nom du site, pas ce que vous lisez ni ce que vous tapez. Les serveurs gratuits appartiennent à des inconnus : pas de banque ni de mots de passe via ces serveurs. Plus d’infos : [Est-ce sûr ?](is-it-safe.fr.md)

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
