---
layout: guide
lang: fr
title: "Votre propre VPN sécurisé : quoi acheter et où"
description: "Quel serveur choisir, combien il coûte, comment le payer et quoi faire ensuite. Prix et liens des hébergeurs, avec date de vérification."
entrance: expert
order: 29
---

# Votre propre VPN sécurisé : quoi acheter et où

[English](buy-own-vpn.md)

<!-- {% comment %} Le site affiche ici sa propre note sur la version. -->
> **Il vous faut une version plus récente que la 3.3.3.** Le numéro se trouve en bas de la page de l’application. Si la [liste des versions](https://github.com/DavidVoitenko/proxy-workbench/releases) n’en indique aucune de plus récente, ces boutons ne sont pas encore dans l’application.
<!-- {% endcomment %} -->

Vous louez un petit serveur et Proxy Workbench le transforme en VPN réservé à votre usage. La location coûte environ 2 à 7 dollars ou euros par mois ; l’application est gratuite. Vous n’avez pas besoin de terminal sur votre ordinateur. Il faudra peut-être coller une ou deux commandes prêtes à l’emploi dans la console du serveur, sur le site de l’hébergeur.

**Le bouton qu’il vous faut : Un VPN personnel et sûr**. Il se trouve sur la page **Outils** et sous **Internet → Toutes les méthodes et réglages**.

## Est-ce nécessaire ?

| | Serveurs gratuits | Votre propre serveur | VPN payant prêt à l’emploi |
| --- | --- | --- | --- |
| Prix | 0 | environ 2 à 7 $ ou € par mois | voir chez le vendeur |
| Installation | un bouton | une commande chez un hébergeur et trois étapes dans l’application | généralement leur application et un compte |
| Qui voit les sites que vous ouvrez | le propriétaire du serveur, un inconnu | l’hébergeur peut voir les adresses auxquelles le serveur se connecte | l’entreprise ; ses propres déclarations indiquent ce qu’elle enregistre |
| Qui d’autre utilise l’adresse | tout le monde | vous seul et les personnes auxquelles vous avez donné une clé | d’autres clients |
| Nombre de pays | beaucoup, mais pas toujours | un par serveur | généralement beaucoup |
| Ce qui peut arriver | le serveur peut disparaître du jour au lendemain | l’adresse peut être bloquée ; il faut alors en prendre une autre | les sites reconnaissent l’adresse partagée et la refusent |

Vous hésitez ? Commencez par le bouton gratuit **Se connecter**. Les serveurs gratuits ne conviennent pas aux mots de passe, à la banque ni au travail : pour cela, il faut votre propre serveur ou une entreprise de confiance.

Votre propre serveur ne vous rend pas invisible. L’hébergeur sait qui paie. Un site sur lequel vous vous connectez sait qui vous êtes. L’adresse est toujours la même et vous appartient seul ; les sites peuvent donc vous reconnaître grâce à elle.

## Quoi acheter

On appelle cela un VPS ou « serveur virtuel ». Dans la commande, choisissez :

- **Mémoire :** 1 Go suffit, 512 Mo conviennent. Inutile de payer plus.
- **Système :** Ubuntu ou Debian sans rien d’autre. Ne choisissez pas une image avec des programmes préinstallés (WordPress, LEMP, Plesk) : son serveur web occupe le port nécessaire au VPN. Sur Amazon Lightsail, choisissez l’onglet **OS Only**.
- **Adresse :** une adresse IPv4 dédiée. Les offres les moins chères n’ont parfois qu’une IPv6 : elles ne conviennent pas.
- **Trafic :** 500 Go par mois suffisent généralement à une personne. La vidéo haute définition consomme quelques gigaoctets par heure. Certains hébergeurs additionnent le trafic reçu et envoyé : il ne reste alors que la moitié d’1 To pour vous. Vérifiez ce qui se passe une fois la limite dépassée : certains ralentissent le serveur, d’autres facturent un supplément. Chez Amazon Lightsail, chaque gigaoctet en trop coûte au moins 0,09 $ ; 100 Go coûtent plus que le serveur lui-même.
- **Durée :** à l’heure ou au mois. Ne payez pas une année d’avance.
- **Clé SSH :** collez la ligne fournie par l’application. Le bouton **Créer une clé pour le serveur** la génère.

Pas besoin de panneau de contrôle, de sauvegardes, de licences ni d’une deuxième adresse.

## Dans quel pays ?

- **Plus c’est proche, plus c’est rapide.** Un pays voisin vaut généralement mieux qu’un autre continent.
- **Les sites dont vous avez besoin doivent s’y ouvrir.** Les services d’IA et de vidéo ne fonctionnent pas dans tous les pays.
- **Vous voulez cacher votre pays ?** Choisissez un serveur dans un autre pays.
- **Les lois varient.** Vérifiez ce qui est autorisé là où vous vivez et là où se trouve le serveur. Vous êtes responsable de ce qui passe par votre serveur.

Certains sites, parfois même une banque, reconnaissent les adresses des centres de données et les refusent, même si le serveur n’appartient qu’à vous. Louez donc d’abord un serveur à l’heure ou au mois et vérifiez les sites dont vous avez besoin.

## Paiement et renseignements demandés

- La plupart des hébergeurs acceptent les cartes et PayPal. Tous n’acceptent pas les cryptomonnaies.
- Votre carte bancaire peut être refusée à l’étranger. Vérifiez les moyens de paiement sur le site de l’hébergeur avant de saisir vos coordonnées.
- Les cartes virtuelles et prépayées sont parfois refusées.
- Un nouveau client devra peut-être confirmer son numéro de téléphone ou présenter un document. Indiquez vos vrais renseignements : une commande avec des informations inventées ou celles d’une autre personne peut être annulée.
- Désactivez le VPN et le proxy pendant la commande. Certains hébergeurs le demandent.

## Faire un essai à petit prix

1. Choisissez un paiement à l’heure. Un serveur loué pour une soirée coûte quelques centimes.
2. Configurez-le et ouvrez les sites dont vous avez besoin.
3. Il ne vous convient pas ? **Supprimez** le serveur sur le site de l’hébergeur. Un serveur simplement éteint reste payant.

Pas de paiement à l’heure ? Vérifiez si l’hébergeur rembourse et prenez un mois.

## Hébergeurs de serveurs

**Nous ne touchons aucune commission et ne recommandons aucun hébergeur en particulier.** Ce sont des liens ordinaires, qui ne nous rapportent rien. Les hébergeurs sont classés par ordre alphabétique.

Le tableau présente des hébergeurs connus qui, au jour de notre vérification, remplissaient toutes ces conditions :

- le prix figure sur leur propre site et est visible sans compte ;
- ils proposent une offre à 7 $ ou 7 € par mois au plus, hors taxes, avec au moins 512 Mo de mémoire, Ubuntu ou Debian et une adresse IPv4 dédiée ;
- le prix indiqué correspond à un mois, sans engagement d’un an ;
- leur site indique les moyens de paiement.

L’absence du tableau ne signifie pas qu’un hébergeur est mauvais. Nous avons consulté les sites, sans rien acheter.

<!-- sellers: day -->

Nous avons consulté les prix et les règles sur les sites des hébergeurs le 23 décembre 2026. Ils ont peut-être changé depuis : vérifiez la page de l’hébergeur avant de payer.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Hébergeur | Plus petite offre adaptée | Pays | Moyens de paiement | Renseignements demandés | Essai |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), États-Unis [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 Go : 1 Go de mémoire, 1 To de trafic. **5 $** par mois, 0,0075 $ par heure | États-Unis, Canada, 7 pays d’Europe, Inde, Indonésie, Japon, Singapour, Australie, Brésil | Cartes, PayPal, Google Pay | Numéro de téléphone : code envoyé par SMS | À l’heure. Le solde restant est remboursé sur demande : en totalité si vous fermez le compte dans les 7 premiers jours, au-delà moins 5 $ |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), États-Unis [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 Mo : 512 Mo de mémoire, 1 To de trafic entrant et sortant combiné. **5 $** par mois, 0,0067 $ par heure. L’offre à 3,50 $ n’a pas d’IPv4 et ne convient pas | États-Unis, Canada, 6 pays d’Europe, 8 endroits en Asie et en Australie, Brésil | La plupart des cartes bancaires | Numéro de téléphone avec code, adresse, moyen de paiement | À l’heure. AWS promet jusqu’à 200 $ de crédit aux nouveaux clients |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Allemagne [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4 : 8 Go de mémoire, trafic sans limite fixe, selon un « usage raisonnable ». **6,40 €** par mois. Supplément unique de 2 € pour un mois ; la taxe dépend de votre pays | Europe, Amérique, Asie, Australie | Cartes, PayPal. En euros aussi, virement bancaire et Skrill. Pas de cryptomonnaie | Rien trouvé dans les pages consultées | Un particulier peut se rétracter dans les 14 jours |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), États-Unis [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB : 512 Mo de mémoire, 500 Go de trafic. **4 $** par mois, 0,00595 $ par heure | États-Unis, Canada, Pays-Bas, Allemagne, Royaume-Uni, Inde, Singapour, Australie | Cartes, PayPal, Google Pay, Apple Pay, Alipay ; stablecoins non disponibles pour tous. Pas de carte virtuelle ni prépayée | Un moyen de paiement. PayPal : paiement de vérification de 5 $ | À la seconde. Aucun remboursement |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Allemagne [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02 : 1 Go de mémoire, 20 To de trafic, 500 Go à Singapour. **5,49 €** par mois, 0,0088 € par heure. Avec IPv4, hors TVA, en Finlande. En Allemagne : 6,49 €, à Singapour : 7,99 €. Les offres de la gamme Cost-Optimized étaient indiquées « indisponibles » ce jour-là | Allemagne, Finlande, Singapour ; plus cher aux États-Unis | Cartes, PayPal, prélèvement SEPA, virement. Pas d’Apple Pay ni de cryptomonnaie | Peut demander un passeport ou une carte d’identité, ou un paiement anticipé par votre carte. Demande une inscription sans VPN | À l’heure |
| [IONOS](https://www.ionos.com/servers/vps-usa), Allemagne [2](https://www.ionos.com/servers/vps) | VPS S+ : 2 Go de mémoire, trafic illimité. **6 $** par mois. Prix du site américain, taxe éventuelle en supplément | États-Unis, Royaume-Uni, Allemagne, Espagne | Visa, Mastercard, American Express, Discover, PayPal (site américain) | Rien trouvé dans les pages consultées | Remboursement sous 30 jours. Résiliation possible à tout moment |
| [Kamatera](https://www.kamatera.com/pricing/), États-Unis et Israël [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 Go : 1 Go de mémoire, 5 To de trafic. **4 $** par mois | États-Unis, Canada, 7 pays d’Europe, Israël, Hong Kong, Japon, Singapour, Australie | Cartes au nom du titulaire. PayPal après le premier paiement par carte | Carte vérifiée par la banque (3-D Secure). Sans cela, dépôt de 10 $ | 30 jours gratuits pour un serveur, jusqu’à 1 To de trafic ; carte nécessaire. Supprimez le serveur avant la fin, sinon le paiement démarre automatiquement. Le mois en cours n’est pas remboursé |
| [LunaNode](https://www.lunanode.com/pricing), Canada [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s : 1 Go de mémoire, 1 To de trafic. **3,50 $** par mois, 0,00486 $ par heure | Canada (Toronto) | Cartes, PayPal, Bitcoin | Demande une inscription sans VPN ni proxy. Un VPN personnel est autorisé, un VPN public ne l’est pas | À l’heure, payé d’avance. Le solde restant est remboursé sur demande |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), France [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1 : 4 Go de mémoire, trafic illimité, 500 Go en Asie. **4,49 €** par mois, hors TVA, paiement mensuel en Irlande. Les 3,81 € affichés correspondent à un engagement de 12 mois (lien 6 : liste publique des prix). Cette offre était épuisée ce jour-là | Europe, États-Unis, Inde, Singapour, Australie | Cartes, PayPal | Peut vérifier la commande manuellement et demander des documents | Un particulier peut se rétracter sous 14 jours ; les jours utilisés restent à sa charge |
| [Vultr](https://www.vultr.com/pricing/), États-Unis [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 Go : 1 Go de mémoire, 1 To de trafic. **5 $** par mois, 0,007 $ par heure. 512 Mo avec IPv4 coûte 3,50 $, uniquement près de New York. L’offre à 2,50 $ n’a pas d’IPv4. Chiffres de la liste publique des offres (lien 2) : la page des prix ne s’ouvrait pas | 31 villes sur six continents | Cartes, PayPal, Alipay, UnionPay, cryptomonnaie via BitPay | Adresse e-mail et moyen de paiement | À l’heure. Aucun remboursement |
| [Webdock](https://webdock.io/en/pricing), Danemark [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential : 2 Go de mémoire, 1 To de trafic sortant. **2,15 €** par mois | Danemark | Cartes, PayPal | Rien trouvé dans les pages consultées | Durée minimale : un mois. Aucun remboursement |

<!-- /sellers: servers -->

Les numéros à côté d’un nom renvoient aux autres pages consultées.

**Nom d’utilisateur.** L’application vous le demande. Les sites des hébergeurs indiquent :

<!-- sellers: logins -->

- Amazon Lightsail : `ubuntu` ou `admin` (Debian)
- Contabo : `root`
- DigitalOcean : `root`
- Hetzner : `root`. La console du site demande un mot de passe : **Rescue → Reset Root Password** en génère un
- LunaNode : `ubuntu` ou `debian`
- OVHcloud : `ubuntu` ou `debian`
- Vultr : `root`
- Webdock : sur un serveur vide, créez vous-même l’utilisateur dans le panneau (**Shell Users**), fournissez-lui la clé et activez **Passwordless Sudo**. `admin` n’existe que sur les images avec serveur web, qui ne conviennent pas

<!-- /sellers: logins -->

Pour les autres, consultez le message concernant le serveur. Le nom est généralement `root`.

## Reconnaître un mauvais hébergeur

- Le prix est bien inférieur à tous ceux du tableau ou l’offre est « à vie pour un paiement unique ».
- Le site n’indique ni nom d’entreprise, ni adresse, ni règles de remboursement.
- Il n’accepte que les cryptomonnaies ou un virement à un particulier.
- Il promet « l’anonymat total », « tout est permis » ou « aucun blocage ».
- Il vend une clé prête à l’emploi ou un « serveur VPN configuré » au lieu d’un serveur vide : le vendeur en garde l’accès.
- Il demande le mot de passe de votre messagerie ou le fichier de clé. Un hébergeur sérieux a seulement besoin de la ligne qui commence par `ssh-ed25519`.

## Après l’achat : trois étapes

1. **Acheter.** Dans l’application, ouvrez **Toutes les méthodes et réglages → Un VPN personnel et sûr** et appuyez sur **Créer une clé pour le serveur**. Copiez la ligne dans le champ « SSH key » de la commande. Le serveur est déjà créé ou ce champ n’existe pas ? Copiez la commande et collez-la dans la console du serveur sur le site de l’hébergeur.
2. **Saisir l’adresse.** Elle ressemble à `203.0.113.5` et figure dans le panneau d’hébergement ou dans le message reçu. Vérifiez le nom d’utilisateur.
3. **Configurer.** L’application indique les changements prévus sur le serveur et son empreinte. Comparez cette empreinte à celle affichée par l’hébergeur. Elle n’y figure pas ? Une commande, à côté, permet de l’afficher dans la console du serveur. Elles correspondent ? Appuyez sur **Configurer le serveur**, puis sur **Se connecter**.

Sur téléphone : après la configuration, appuyez sur **Afficher le code sur un téléphone** et pointez l’appareil photo dessus. Plus d’informations : [Android](phone-android.fr.md), [iPhone](phone-iphone.fr.md).

## Si ça n’a pas marché

- **« Le serveur n’a pas laissé l’application se connecter. »** Vérifiez le nom d’utilisateur et la clé. Appuyez de nouveau sur **Créer une clé pour le serveur** : c’est la même clé. Collez la commande dans la console du serveur. Dans l’application, le nom doit être celui utilisé pour ouvrir la console.
- **La console demande un mot de passe.** Il se trouve dans le panneau d’hébergement ou dans le message reçu ; vous pouvez souvent le réinitialiser sur le site. La console ne permet pas de coller du texte ? Saisissez la commande.
- **« Le serveur est configuré, mais ne répond pas depuis chez vous. »** L’hébergeur a son propre pare-feu. Ouvrez les ports indiqués par l’application sur son site. Au départ, Amazon Lightsail n’ouvre que les ports 22 et 80 pour Ubuntu et Debian.
- **« Ce serveur ne convient pas »** ou **« Un autre programme occupe déjà un port sur le serveur ».** Réinstallez Ubuntu ou Debian sans autre programme depuis le panneau d’hébergement. Tout ce qui se trouvait sur le serveur sera effacé.
- **Un site dont vous avez besoin refuse la connexion.** Essayez un autre pays ou un autre hébergeur. Les services d’IA ont leur [propre vérification](ai-services.fr.md).
- **Vous n’en avez plus besoin.** Supprimez le serveur sur le site de l’hébergeur, sinon vous continuerez à payer.

Autres questions : [Configurer votre propre serveur](own-server.fr.md).

## Pour qu’il reste sûr

- **Mettez le système à jour une fois par mois.** L’application ne le fait pas. Dans la console du serveur, saisissez `sudo -i`, puis `apt update && apt upgrade`, et redémarrez le serveur depuis le panneau d’hébergement.
- **Protégez votre compte chez l’hébergeur.** La personne qui y accède possède le serveur. Choisissez un mot de passe inutilisé ailleurs et activez la validation en deux étapes.
- **Ne donnez à personne le fichier de clé ni le mot de passe du serveur.** Pour un proche, un code ou un lien de l’application suffit. Vous êtes responsable de ce qu’il fait via votre serveur.

## Si vous avez besoin d’un proxy, pas d’un VPN

Un proxy change l’adresse d’un programme ou d’un profil de navigateur. Il ne chiffre pas tout ce que fait l’ordinateur. Le vendeur voit les sites que vous ouvrez par son intermédiaire. Achetez des proxys avec identifiant et mot de passe : sans eux, toute personne qui connaît l’adresse peut s’en servir.

| Type | Description | Utilisation | Prix raisonnable |
| --- | --- | --- | --- |
| Centre de données | l’adresse d’un serveur | rapide et bon marché : vérifier des prix, utiliser des scripts et ouvrir des sites sans protection stricte | environ 0,50 à 2,50 $ par mois pour une adresse personnelle ; une centaine d’adresses partagées, environ 3 $ |
| Domicile (résidentiel) | l’adresse d’une connexion domestique | sites qui refusent les centres de données | environ 1 à 8 $ par gigaoctet |
| Mobile | l’adresse d’un réseau mobile | sites les plus stricts ; généralement inutile pour les autres | à partir de 2 $ par gigaoctet ou environ 10 $ par jour pour une adresse |

Les proxys partagés coûtent moins cher, mais un site peut les avoir bloqués à cause d’autres utilisateurs. Les adresses domestiques sont facturées au gigaoctet : les vidéos y coûtent cher. Demandez au vendeur d’où viennent ces adresses et si leurs propriétaires ont donné leur accord.

### Vendeurs de proxys

Les critères sont les mêmes : prix affiché sur le site sans compte, petite première commande sans appel ni contrat et moyens de paiement indiqués sur le site. Les vendeurs qui disent vendre uniquement aux entreprises ne figurent pas ici. **Nous ne touchons aucune commission et ne recommandons aucun vendeur en particulier.**

<!-- sellers: proxies -->

| Vendeur | Centre de données | Domicile | Mobile | Moyens de paiement | Renseignements demandés | Essai |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | 0,50 $/Go | 1 $/Go | 2 $/Go | Cartes, Google Pay, Apple Pay, Alipay ; cryptomonnaie après vérification d’identité | Un document pour payer en cryptomonnaie | Première commande de 5 $, suivantes à partir de 50 $. Le vendeur promet un remboursement sous 7 jours pour la première ; les paiements en cryptomonnaie ne sont pas remboursés |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 adresses partagées pour 3,50 $ par mois | 4 $/Go | 8 $/Go ; 4 $ avec la remise du jour | Cartes, PayPal, Google Pay, Apple Pay, Alipay, cryptomonnaie (pas pour tous les types) | Rien trouvé dans les pages consultées | 3 jours et 100 Mo gratuits, puis l’offre démarre automatiquement. Remboursement sous 14 jours si vous en utilisez au plus 20 % |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 adresses personnelles pour 9 $ pendant 30 jours | 7,35 $/Go | 10,11 $ par jour ou 130 $ pour 30 jours, une adresse | Cartes, PayPal, Google Pay, Apple Pay, Alipay, cryptomonnaie | Avec PayPal : justificatif d’identité | Pour le résidentiel : remboursement sous 24 h si le proxy ne fonctionne pas et si vous avez utilisé au plus 100 Mo. Cryptomonnaies non remboursées |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | 1 $ par adresse et par mois | 5 $/Go | 7,50 $/Go | Cartes, PayPal, Google Pay, Apple Pay. Pas de cryptomonnaie | Formulaire obligatoire : nom de l’entreprise, coordonnées, usage prévu. Le vendeur dit refuser au moins un quart des demandes | Offre minimale à 15 $ par mois, sans remboursement. Essai gratuit sur demande seulement |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | À partir de 0,49 $ l’adresse ; durée précisée dans la commande | 3,50 $/Go | À partir de 10 $ l’adresse ; durée précisée dans la commande | Cartes, PayPal, cryptomonnaie | Rien trouvé dans les pages consultées | Remboursement ou remplacement du proxy sous 24 h s’il ne fonctionne pas |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | 2,50 $ par mois et par adresse aux États-Unis, à partir de 5 adresses | 3,50 $/Go | À partir de 250 $ par mois | Cartes, PayPal. Pas de cryptomonnaie | Rien trouvé dans les pages consultées | Essai gratuit sans carte. Centre de données : remboursement sous 2 jours |
| [Webshare](https://www.webshare.io/pricing) | 100 adresses partagées pour 2,99 $ par mois | 3,50 $/Go | Non indiqué | Cartes ; Google Pay et Apple Pay sur téléphone | Rien trouvé dans les pages consultées | 10 adresses partagées et 1 Go par mois gratuits, sans carte. Remboursement sous 2 jours avec peu de trafic |

<!-- /sellers: proxies -->

Nous n’avons rien deviné : « non indiqué » signifie que les pages consultées ne donnent pas ce prix. Une taxe peut s’ajouter.

### Vérifier avant une grosse commande

1. Achetez la plus petite quantité : une adresse, un gigaoctet ou une journée.
2. Sur ordinateur, appuyez sur **J’ai déjà un proxy** ; sur Android, ouvrez **Plus → Mon serveur ou proxy**. Collez la ligne du vendeur et appuyez sur **Vérifier et se connecter**.
3. Sur la page [Vitesse et réputation](../vpn/speed-and-cleanliness.md), vérifiez le pays, la vitesse et les listes qui mentionnent l’adresse.
4. Ouvrez le site souhaité. Il fonctionne pendant un jour ou deux ? Vous pouvez alors en acheter davantage.

Ça ne fonctionne pas ? Écrivez aussitôt au vendeur : le délai de remboursement n’est souvent que d’un ou deux jours.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
