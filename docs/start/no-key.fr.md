---
layout: guide
lang: fr
title: "Je n’ai ni clé ni serveur"
description: "Ouvrez un site bloqué gratuitement, sans clé, sans serveur et sans compte."
entrance: open
order: 3
---

# Je n’ai ni clé ni serveur

[English](no-key.md)

<!-- {% comment %} The site shows its own note about the version here. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro est écrit en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) ne propose rien de plus récent, ces boutons n’existent pas encore dans l’application.
<!-- {% endcomment %} -->

L’application essaie d’ouvrir le site toute seule, sans clé et sans passer par le serveur de quelqu’un d’autre. C’est gratuit. Cela marche contre certains blocages et pas contre d’autres : il faut donc essayer.

**Le bouton qu’il vous faut : Trouver une solution**

## Que faire

1. Ouvrez Proxy Workbench et choisissez **Internet ouvert** à gauche. La première fois, cliquez sur **Ouvrir des sites bloqués**. Vous n’avez pas encore l’application ? [Téléchargez-la](https://davidvoitenko.github.io/proxy-workbench/download.fr.html) et [ouvrez-la en toute sécurité](../download-warnings.md#if-your-system-warns-about-a-download) (en anglais).
2. Cliquez sur **Je n’ai pas de clé**. Une liste de solutions s’ouvre.
3. Cliquez sur **Ouvrir un site sans serveur** et tapez l’adresse du site.
4. Cliquez sur **Trouver une solution**. L’application en essaie plusieurs, l’une après l’autre. Si l’une fonctionne, vous voyez un message qui commence par **Activé.** Il contient des chiffres : vous n’en avez pas besoin.
5. Sous le message, cliquez sur **Utiliser pour le navigateur et la plupart des programmes**. La première fois, l’application télécharge un composant qui lui manque encore, environ 20 Mo.
6. Attendez le message **Connecté. Vous pouvez ouvrir des sites**, puis ouvrez le site.

<!-- screenshot: ../assets/screenshots/open/no-key-found.fr.png | alt: Une solution pour le site est trouvée, avec le bouton Utiliser pour le navigateur et la plupart des programmes -->

Il vous faut un autre site ? Refaites les étapes 3 à 5 pour celui-là. Tous les autres sites s’ouvrent directement, comme avant. Quand vous avez fini, cliquez sur **Se déconnecter**.

**Ce que cela ne cache pas.** Les sites voient toujours votre adresse IP, et votre fournisseur d’accès voit où vous allez. Une adresse IP est le numéro de votre connexion. Elle indique votre fournisseur d’accès et à peu près votre ville, pas votre rue.

*Pour les curieux :* beaucoup de blocages reconnaissent un site à son nom. L’application envoie ce nom en morceaux, et certains filtres ne le remarquent pas.

## Si ça n’a pas marché

**« Aucune solution n’a fonctionné pour ce site »** veut dire qu’il faut passer par le serveur de quelqu’un. Essayez ces possibilités une par une.

- **Tor.** Gratuit, privé et lent. Il vous faut Tor Browser, à télécharger sur [torproject.org](https://www.torproject.org/). Ce site est bloqué ? Envoyez le mot `windows` ou `osx` à gettor@torproject.org : le robot de Tor vous répond avec des liens. Revenez ensuite, ouvrez **Tor** dans la même liste et cliquez sur **Activer**. Quand l’application indique que Tor est actif, cliquez sur le gros bouton **Se connecter** en haut. Votre fournisseur d’accès peut remarquer que vous utilisez Tor, mais pas quels sites vous ouvrez.
- **Clé gratuite Cloudflare WARP.** Elle se trouve sous **Plus**, en bas de la page. Lisez les conditions, cochez la case, cliquez sur **Obtenir une clé**, puis sur **Se connecter**. Les réseaux qui bloquent les VPN bloquent souvent cette clé aussi.
- **Un ami ou un proche à l’étranger.** Il peut [partager son internet avec vous](help-relatives.fr.md).
- **[Votre propre serveur](own-server.fr.md).** Il coûte de l’argent, mais personne d’autre ne l’utilise.
- **Serveurs publics.** À garder en dernier recours, car ils sont gérés par des inconnus. Le propriétaire voit quels sites vous ouvrez. Quand vous passez par eux, ne tapez jamais de mot de passe et n’allez jamais sur le site de votre banque.

Si seuls les sites des banques et des services publics s’ouvrent, lisez [Seuls quelques sites autorisés s’ouvrent](allowed-sites-only.fr.md).

Cela n’a pas marché ? Demandez à une IA ou écrivez à l’[aide du projet](https://github.com/DavidVoitenko/proxy-workbench/discussions).
