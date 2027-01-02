---
layout: guide
lang: fr
title: "Puis-je utiliser Proxy Workbench au travail ?"
description: "L’usage commercial et interne est autorisé sous AGPL-3.0 et GPL-3.0. Ce que la licence signifie simplement et ce qu’il faut demander à votre administrateur informatique."
entrance: open
order: 4.8
---

# Puis-je utiliser Proxy Workbench au travail ?

[English](use-at-work.md)

Oui. Les licences open source de Proxy Workbench autorisent un usage gratuit en entreprise, y compris pour un travail commercial ou interne. Avant de l’installer sur un ordinateur professionnel ou de le lancer sur le réseau de l’entreprise, demandez l’autorisation à votre administrateur informatique. Cette page n’est pas un conseil juridique.

## AGPL-3.0 et GPL-3.0 en termes simples

- **Programme sur ordinateur, paquet Python et conteneur :** [AGPL-3.0-only](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE).
- **Application Android :** [GPL-3.0](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE) (le moteur Mihomo y est intégré).
- **Usage interne et commercial :** autorisé gratuitement. Utiliser des copies au sein d’une même organisation n’est pas considéré comme une distribution ([FAQ GNU GPL](https://www.gnu.org/licenses/gpl-faq.html#InternalDistribution)).
- **Modifications gardées dans l’entreprise :** vous n’avez pas à les publier si personne en dehors de votre organisation ne reçoit la copie modifiée ni n’y accède par le réseau.
- **Modifications partagées à l’extérieur ou via le réseau :** si vous transmettez une copie modifiée à des tiers, ou si, sous AGPL-3.0, vous laissez des utilisateurs externes accéder à une version modifiée via le réseau, vous devez leur fournir le code source modifié sous la même licence ([AGPL-3.0](https://www.gnu.org/licenses/agpl-3.0.html)).
- **Aucune garantie.** Plus d’infos : [Licences](../program/licences.md).

## Ordinateur professionnel et données d’entreprise

1. **Demandez d’abord à votre administrateur informatique.** Les règles de l’entreprise limitent souvent l’installation d’applications, le changement de proxy ou de DNS, ou le contournement du pare-feu interne.
2. **N’envoyez jamais de données professionnelles via des serveurs d’inconnus.** Les serveurs et proxys publics gratuits appartiennent à des inconnus qui voient les noms de sites et le trafic non chiffré ([Est-ce sûr ?](is-it-safe.fr.md)). Pour le travail, utilisez uniquement des proxys approuvés par l’entreprise ou [votre propre serveur](own-server.fr.md).
3. **Pour une vérification de sécurité.** Chaque hôte distant et fichier local est décrit dans la [référence technique de confidentialité](../privacy-technical.md). La vérification automatique des mises à jour peut être désactivée avec `PROXY_WORKBENCH_UPDATES=off`.
4. **Consultez les licences dans l’application.** Sur ordinateur, ouvrez **Fonctionnement → Licences**. Sur Android, ouvrez **Plus → Aide → Licences**.

Vérifiez aussi les règles locales : [Un VPN est-il légal là où vous vivez ?](is-vpn-legal.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
