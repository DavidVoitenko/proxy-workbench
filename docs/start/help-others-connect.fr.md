---
layout: guide
lang: fr
title: "Aider les autres à accéder à Internet"
description: "Lancez un relais Snowflake pour Tor depuis Proxy Workbench avec des limites quotidiennes et des horaires."
entrance: expert
order: 33.5
---

# Aider les autres à accéder à Internet

[English](help-others-connect.md)

Votre connexion Internet est libre et vous voulez aider des personnes dans des réseaux restreints à accéder à Tor sans que les sites voient votre adresse IP.

1. Installez `snowflake-proxy` du Tor Project. Suivez le [guide d’installation autonome de Snowflake](https://community.torproject.org/relay/setup/snowflake/). Si vous préférez ne pas installer de programme séparé, vous pouvez utiliser l’extension de navigateur de [Snowflake](https://snowflake.torproject.org/). Les étapes suivantes concernent le programme autonome.
2. Ouvrez la page d’aide dans Proxy Workbench. Allez dans **Internet → Toutes les méthodes et réglages → Avec d’autres personnes → Aider des inconnus**.
3. Sélectionnez le fichier du programme. Si Proxy Workbench n’a pas trouvé `snowflake-proxy` automatiquement, cliquez sur **Choisir…** et sélectionnez le fichier. Si vous ne l’avez pas encore, cette section affiche **Ouvrir le site Snowflake**.
4. Choisissez vos limites. Saisissez **Personnes à la fois** (de 1 à 100), une limite facultative **Trafic par jour, Mo**, et des horaires locaux facultatifs (**À partir de quelle heure** et **Jusqu’à quelle heure**). Laissez les cases liées à la batterie et aux connexions facturées au volume décochées pour que le partage se mette en pause automatiquement.
5. Lisez les avertissements et activez. Cliquez sur **Voir ce qui va changer**, lisez les avertissements (les personnes que vous aidez et le Tor Project voient votre adresse IP ; les sites voient un serveur de sortie Tor ; votre débit montant peut ralentir), cochez **J’ai lu ceci et je veux aider** et cliquez sur **Commencer à aider**.
6. Arrêtez ou modifiez les limites à tout moment. Cliquez sur **Arrêter d’aider** pour mettre en pause et modifier les réglages. Pour aider directement un proche ou transmettre l’application hors ligne, consultez [Partager votre internet avec un proche](help-relatives.fr.md) et [Transmettre l’application sans internet](without-internet.fr.md).

## Si ça n’a pas marché

Vérifiez que vous avez bien choisi le véritable exécutable `snowflake-proxy`. Remplissez les deux champs d’heure ou laissez-les tous deux vides pour aider 24 h/24. Un NAT strict ou un pare-feu peut bloquer les relais ; vous trouverez d’autres options dans [Donner accès à d’autres personnes](../vpn/access-for-others.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
