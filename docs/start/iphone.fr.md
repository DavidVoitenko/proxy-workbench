---
layout: guide
lang: fr
title: "Votre iPhone : la solution adaptée"
description: "Répondez à trois courtes questions au maximum pour obtenir une méthode claire et toutes les étapes pour ouvrir les sites bloqués sur iPhone ou iPad."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Votre iPhone : la solution adaptée

[English](iphone.md)

Nous n’avons pas d’app à nous sur l’App Store. Ajoutez notre profil à l’app gratuite sing-box ou utilisez le VPN intégré. Nous ne sommes pas responsables des serveurs gérés par des tiers.

[sing-box · Profil avec options](iphone-auto-switch.fr.md) · [Sans application ni App Store](iphone-built-in-vpn.fr.md) · [Ajouter Proxy Workbench à l’écran d’accueil](iphone-home-screen.fr.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>À propos des serveurs gratuits :</strong> des inconnus les gèrent et voient quels sites vous ouvrez. N’ouvrez pas votre banque et ne saisissez pas de mots de passe via des serveurs gratuits.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Question {done} sur {total}" data-done-label="Votre solution est prête" data-next-tpl="Essayer {way}" data-announce-tpl="Méthode recommandée : {way}" data-reset-announce="Réponses effacées. Recommencez à la première question." markdown="1">
<section class="iphone-picker plate" aria-label="Choisir une méthode pour votre iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Question 1 sur 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Recommencer</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Avez-vous un ordinateur près de vous ?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Oui</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Non</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Avez-vous votre propre clé ou serveur ?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Oui</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Non</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Je ne sais pas ce que c’est</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Que voulez-vous ouvrir ?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Des sites dans le navigateur</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Toutes les applications</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Touchez une réponse ci-dessus pour voir l’étape suivante.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify avec notre liste" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Le meilleur choix pour vous</span></p>

## Hiddify avec notre liste en un geste

Cela fonctionne pour toutes les applications de votre iPhone ou iPad, sans ordinateur. Vous installez une application gratuite depuis l’App Store et vous ajoutez notre liste ouverte de serveurs (vérifiée toutes les 3 heures).

1. Installez **Hiddify Proxy & VPN** depuis l’[App Store](https://apps.apple.com/app/id6596777532), développeur Holistic Resilience. Elle est gratuite et demande iOS ou iPadOS 15.5 ou plus récent.
2. Ouvrez Hiddify. Au premier lancement, choisissez le pays où vous vous trouvez sous **Region**, ou **Other** s’il n’y figure pas, puis touchez **Start**.
3. Sur l’iPhone, touchez le bouton en un geste ci-dessous pour ajouter toute notre liste de serveurs (ou ouvrez la [page des serveurs](https://proxyworkbench.com/servers.fr.html) et touchez **Hiddify** sur la ligne de n’importe quel pays sauf le vôtre). Autorisez Hiddify à s’ouvrir.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Ajouter notre liste à Hiddify</a></p>

4. Hiddify demande **Add profile?** Touchez **OK** et attendez que la liste soit ajoutée.
5. Touchez le grand bouton rond **Tap to connect**. Hiddify choisit tout seul le serveur le plus rapide.
6. L’iPhone demande une autorisation de configuration VPN : touchez **Autoriser**, puis saisissez le code de votre iPhone. Vous ne le faites qu’une seule fois.
7. Attendez **Connected** et ouvrez le site ou l’application voulus.

Si un site ne s’ouvre toujours pas, Hiddify a peut-être choisi un serveur dans votre propre pays : touchez la carte du serveur sous le grand bouton et choisissez un autre pays.

Si le lien en un geste ne fait rien, ouvrez la [page des serveurs](https://proxyworkbench.com/servers.fr.html), touchez **Copier le lien** (ou maintenez le doigt sur le lien **miroir** à côté pour le copier), puis dans Hiddify touchez **+** en haut à droite et **Clipboard**. Pour obtenir une liste à jour plus tard, touchez le bouton à deux flèches sur la carte du profil. Hiddify est conçu par des tiers : ce projet ne le contrôle pas.

<div class="caution" role="note"><p>Des inconnus gèrent ces serveurs gratuits et voient quels sites vous ouvrez. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via eux.</p></div>

Plus de détails : [Un VPN gratuit sur iPhone sans ordinateur](iphone-without-computer.fr.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ça ne marche pas ?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Essayer la méthode suivante</button>
    <button type="button" class="station iphone-prev" hidden>Méthode précédente</button>
    <a class="iphone-alt-link" href="it-does-not-work.fr.html" hidden>Ouvrir le guide d’aide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Le meilleur choix pour vous</span></p>

## Karing (la seconde application si Hiddify ne fonctionne pas)

Utilisez **Karing** si Hiddify est absent de votre App Store, refuse de se connecter ou si vous voulez l’automatisation Raccourcis iPhone ci-dessous. Karing est gratuit (développeur Supernova Nebula LLC, iOS ou iPadOS 15.0 ou plus récent).

1. Installez [Karing](https://apps.apple.com/app/id6472431552) depuis l’App Store.
2. Ouvrez la [page des serveurs](https://proxyworkbench.com/servers.fr.html) sur l’iPhone et touchez **Copier le lien** sur la ligne du pays voulu (évitez le vôtre). Si GitHub ne s’ouvre pas, maintenez le doigt sur le lien **miroir** à côté et copiez-le à la place.
3. Ouvrez Karing et touchez **Accept & Continue**. Choisissez votre langue et touchez **Next** en haut à droite. Sous **Country Or Region**, choisissez votre pays actuel. Touchez **Next**, puis **Done** sur le dernier écran sans rien modifier d’autre. Le menu d’ajout d’une liste s’ouvre tout seul.
4. Touchez **Import From Clipboard** et autorisez le collage si l’iPhone le demande.
5. Sur l’écran **Add Profile Link**, l’adresse est déjà remplie. Si **Remark** est vide, saisissez un nom quelconque. Touchez la coche en haut à droite, attendez **Added successfully** et touchez **Ok**.
6. Touchez la flèche en haut à gauche pour revenir à l’écran principal, puis le bouton rond avec le bouclier rouge en bas. Quand l’iPhone demande une configuration VPN, touchez **Autoriser** et entrez votre code.
7. Quand le bouclier devient vert, ouvrez le site ou l’application voulus.

Pour couper le VPN, touchez le même bouclier. Karing met à jour la liste tout seul toutes les 12 heures. Pour actualiser manuellement, ouvrez **My Profiles** et touchez le nuage avec une flèche. Vérifiez le nom du développeur dans l’App Store (Supernova Nebula LLC) pour ne pas installer une copie payante.

<div class="caution" role="note"><p>Des inconnus gèrent ces serveurs gratuits et voient quels sites vous ouvrez. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via eux.</p></div>

Plus de détails : [Un VPN gratuit sur iPhone sans ordinateur](iphone-without-computer.fr.md#si-hiddify-nest-pas-dans-votre-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ça ne marche pas ?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Essayer la méthode suivante</button>
    <button type="button" class="station iphone-prev" hidden>Méthode précédente</button>
    <a class="iphone-alt-link" href="it-does-not-work.fr.html" hidden>Ouvrir le guide d’aide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="votre propre clé" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Le meilleur choix pour vous</span></p>

## Votre propre clé ou serveur

Si vous avez déjà un lien serveur (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) ou un abonnement `https://`, ajoutez-le directement sur l’iPhone. Cela fonctionne sans ordinateur et continue de fonctionner hors de chez vous.

1. Copiez toute la ligne, du premier au dernier caractère.
2. Installez **Hiddify Proxy & VPN** depuis l’[App Store](https://apps.apple.com/app/id6596777532) (développeur Holistic Resilience). Si elle n’est pas dans votre App Store, installez [Karing](https://apps.apple.com/app/id6472431552) (développeur Supernova Nebula LLC).
3. Dans Hiddify, touchez **+** en haut à droite et **Clipboard** (autorisez le collage si demandé). Dans Karing, ouvrez **My Profiles** (ou le menu d’ajout), touchez **Import From Clipboard**, saisissez un nom dans **Remark** si le champ est vide et touchez la coche en haut à droite.
4. Touchez le grand bouton de connexion (dans Karing, le bouclier rond). Quand l’iPhone demande une configuration VPN, touchez **Autoriser** et entrez votre code.
5. Ouvrez le site ou l’application voulus.

**Vous avez un proxy payant avec identifiant et mot de passe, ou vous voulez que l’ordinateur prépare le code QR ?** Ouvrez Proxy Workbench sur l’ordinateur, choisissez **Internet**, cliquez sur **J’ai déjà un proxy**, collez la ligne et cliquez sur **Vérifier et se connecter**. Ensuite cliquez sur **Toutes les méthodes et réglages**, **Connecter un téléphone, une télé, une console ou un routeur**, **iPhone et Apple TV** et **Avec mon serveur**. Scannez le code avec l’appareil photo de l’iPhone et suivez la page.

Gardez votre lien privé : quiconque le possède peut utiliser votre serveur. L’hébergeur ou le vendeur du proxy voit où va le trafic. Guides : [Connecter votre propre serveur](i-have-a-key.fr.md) · [Se connecter via mon propre proxy](own-proxy.fr.md) · [Configurer votre propre serveur](own-server.fr.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ça ne marche pas ?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Essayer la méthode suivante</button>
    <button type="button" class="station iphone-prev" hidden>Méthode précédente</button>
    <a class="iphone-alt-link" href="it-does-not-work.fr.html" hidden>Ouvrir le guide d’aide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="l’ordinateur sur le même Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Le meilleur choix pour vous</span></p>

## Via l’ordinateur sur le même Wi-Fi (un code QR)

Vous n’avez besoin d’aucune application sur l’iPhone. Votre ordinateur reste allumé et partage sa connexion VPN avec Safari et la plupart des applications sur votre Wi-Fi domestique. Vous n’avez pas encore Proxy Workbench ? [Téléchargez-le pour votre ordinateur](https://proxyworkbench.com/download.fr.html).

1. Sur l’ordinateur, ouvrez Proxy Workbench, choisissez **Internet**, cliquez sur **Se connecter** et attendez **Vous êtes connecté**.
2. Cliquez sur **Toutes les méthodes et réglages**, puis sur **Connecter un téléphone, une télé, une console ou un routeur**, **iPhone et Apple TV** et **Sans application, par ce Wi-Fi**. Un code QR s’affiche.
3. Pointez l’appareil photo de l’iPhone vers le code et ouvrez la page. Sur cette page, touchez **Copier l’adresse**.
4. Sur l’iPhone, ouvrez **Réglages → Wi-Fi** et touchez le « i » à côté de votre réseau.
5. Tout en bas, ouvrez **Configurer le proxy**, choisissez **Automatique**, collez l’adresse dans **URL** et touchez **Enregistrer**.
6. Revenez sur la page du téléphone et touchez **Vérifier**.

**Bon à savoir :** les appels, les jeux, la messagerie électronique et certaines applications de messagerie contournent l’ordinateur (Telegram a son propre bouton sur la même page). Jusqu’à 8 appareils peuvent se connecter en même temps. Si l’ordinateur s’éteint ou perd sa connexion pendant environ une minute et demie, l’iPhone repasse discrètement en Internet direct. **Quand vous avez fini, remettez Configurer le proxy sur Désactivé** pour que les sites ne restent pas bloqués quand l’ordinateur est éteint.

<div class="caution" role="note"><p>Si l’ordinateur utilise des serveurs gratuits, des inconnus les gèrent et voient quels sites vous ouvrez. Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via eux.</p></div>

Plus de détails : [Connecter un iPhone : trois méthodes](phone-iphone.fr.md#2-sans-application-sur-ce-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ça ne marche pas ?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Essayer la méthode suivante</button>
    <button type="button" class="station iphone-prev" hidden>Méthode précédente</button>
    <a class="iphone-alt-link" href="it-does-not-work.fr.html" hidden>Ouvrir le guide d’aide</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="la passerelle domestique" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Le meilleur choix pour vous</span></p>

## La passerelle domestique (toutes les applications, aucune app sur l’iPhone)

Cette méthode concerne un ordinateur Linux qui reste allumé à la maison et relié au routeur par câble Ethernet (un NAS, un Raspberry Pi ou un mini-PC avec Docker ; voir les [prérequis](home-gateway.fr.md#est-ce-fait-pour-moi-)). Le Wi-Fi sur l’ordinateur Linux ne fonctionne pas, et Docker sur Windows et Mac ne peut pas donner au conteneur sa propre adresse sur votre réseau domestique. Rien n’est installé sur l’iPhone, et tout le trafic IPv4 des applications passe par la passerelle sur le Wi-Fi domestique (désactivez l’IPv6 dans le routeur pour que le trafic ne passe pas à côté).

1. Téléchargez [compose.gateway.yml](../../compose.gateway.yml) dans un dossier sur votre machine Linux.
2. Créez un fichier `.env` à côté avec les valeurs de `ip route` (valeurs entre apostrophes simples) :

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Vous avez votre propre clé ou abonnement ? Mettez-la dans `PW_VPN_KEY='...'` et retirez `PW_VPN_STRANGERS`.
3. Démarrez le conteneur : `docker compose -f compose.gateway.yml up -d`.
4. Attendez que `docker compose -f compose.gateway.yml ps` affiche `healthy`.
5. Affichez les valeurs exactes pour votre iPhone :

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Si votre routeur distribue de l’IPv6, désactivez d’abord l’IPv6 dans les réglages du routeur, sinon une partie du trafic contourne le VPN.

6. Sur l’iPhone, ouvrez **Réglages → Wi-Fi** et touchez le « i » à côté de votre réseau domestique. Ouvrez **Configurer l’IP**, choisissez **Manuelle**, saisissez **Adresse IP**, **Masque de sous-réseau** et **Routeur** issus du résultat ci-dessus, puis touchez **Enregistrer**. Ensuite ouvrez **Configurer le DNS**, choisissez **Manuelle**, supprimez les anciennes entrées DNS, ajoutez l’adresse **DNS** indiquée et touchez **Enregistrer**.

Quand vous quittez la maison ou voulez retrouver un Internet normal, remettez **Configurer l’IP** et **Configurer le DNS** sur **Automatique**. Si aucun serveur VPN ne répond, le trafic IPv4 s’arrête au lieu de sortir en direct (avec l’IPv6 désactivé dans le routeur, rien ne sort en direct).

<div class="caution" role="note"><p>Avec <code>PW_VPN_STRANGERS='yes'</code>, des inconnus gèrent les serveurs et voient quels sites vous ouvrez (les banques, les services de paiement, les comptes vendeur et les services publics de notre liste passent en direct, sauf si le masquage d’adresse est activé). Ne saisissez pas de mots de passe et n’ouvrez pas votre banque via des serveurs gratuits.</p></div>

Plus de détails : [VPN pour toute la maison : console, télé, iPhone](home-gateway.fr.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Ça ne marche pas ?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Essayer la méthode suivante</button>
    <button type="button" class="station iphone-prev" hidden>Méthode précédente</button>
    <a class="iphone-alt-link" href="it-does-not-work.fr.html" hidden>Ouvrir le guide d’aide</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## S’activer automatiquement

Vous pouvez laisser votre iPhone démarrer le VPN à l’ouverture d’une application choisie grâce à l’application **Raccourcis** d’Apple et à **Karing**. Connectez-vous d’abord une fois manuellement dans Karing pour qu’iOS enregistre la configuration VPN.

1. Ouvrez l’application **Raccourcis** sur votre iPhone et allez dans l’onglet **Automatisation** en bas.
2. Touchez **+** pour créer une nouvelle automatisation, puis choisissez **App**.
3. Sélectionnez l’application voulue, laissez **Est ouverte** coché, choisissez **Exécuter immédiatement** et touchez **Suivant**.
4. Touchez **Nouvelle automatisation vide**, recherchez **Karing**, ajoutez son action de bascule VPN et réglez **ON** sur activé.
5. Touchez **OK**. Désormais, ouvrir cette application demande à Karing de se connecter. Pour couper le VPN quand vous quittez l’application, créez une seconde automatisation avec **Est fermée** et le même interrupteur désactivé.

**Rester connecté en permanence (Connexion à la demande) :** Karing prend aussi en charge **Connexion à la demande** d’iOS. Ouvrez **Réglages → VPN**, touchez le « i » à côté de **Karing** et activez **Connexion à la demande** (ou **Always keep connected** dans Karing).

**À propos de Hiddify :** Hiddify ne fournit pas d’action Raccourcis iOS pour démarrer le VPN à l’ouverture d’une application, car son tunnel iOS démarre depuis l’application (ses réglages proposent seulement **Always-on VPN** pour se reconnecter après une coupure). Si vous voulez que le VPN démarre à l’ouverture d’une application précise, utilisez **Karing**. Notez que sur certaines versions d’iOS, la bascule Raccourcis de Karing peut ne pas mettre à jour l’état : dans ce cas, activez le bouclier dans Karing.

</section>

Autres guides iPhone : [les cinq applications gratuites](iphone-apps.fr.md) · [ancien iPhone (iOS 12–14)](iphone-old.fr.md) · [démarrage auto en Wi-Fi ou par app](iphone-auto-vpn.fr.md) · [contourner le VPN pour une app](iphone-exclude-app.fr.md) · [panne après une mise à jour iOS](iphone-after-update.fr.md) · [DNS chiffré et proxy Wi-Fi](iphone-dns-proxy.fr.md).

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
