---
layout: guide
lang: fr
title: "Windows 7 : partager un VPN depuis un ordinateur plus récent"
description: "Faites passer le navigateur d’un PC Windows 7 par Proxy Workbench lancé sur un ordinateur plus récent chez vous."
entrance: open
order: 40
---

# Windows 7 : partager un VPN depuis un ordinateur plus récent

[English](windows-7.md)

Proxy Workbench ne fonctionne pas sur Windows 7, mais un ancien ordinateur Windows 7 peut emprunter le VPN d’un ordinateur plus récent sur le même réseau domestique.

1. Sur un ordinateur plus récent sous Windows, macOS ou Linux sur le même réseau domestique, ouvrez Proxy Workbench, allez dans **Internet** et cliquez sur **Se connecter**.
2. Ouvrez **Toutes les méthodes et réglages → Connecter un téléphone, une télé, une console ou un routeur → Télé et console → Console ou télé avec réglage de proxy**, puis cliquez sur **Afficher l’adresse et le port**. Notez l’**Adresse** et le **Port** (en général `8888`, `8080` ou `3128`).
3. Connectez le PC Windows 7 au même routeur domestique (en Wi-Fi ou par câble, pas au réseau invité).
4. Sur Windows 7, ouvrez **Panneau de configuration → Réseau et Internet → Options Internet → Connexions → Paramètres réseau**.
5. Cochez **Utiliser un serveur proxy pour votre réseau local**, saisissez l’**Adresse** et le **Port** de l’ordinateur plus récent, cochez **Ne pas utiliser de serveur proxy pour les adresses locales**, puis cliquez deux fois sur **OK**.
6. Ouvrez une page web sur Windows 7 (elle peut échouer la première fois), cliquez sur **Oui, autoriser** sur l’ordinateur plus récent et rechargez la page.

[Microsoft a mis fin aux mises à jour de sécurité pour Windows 7](https://learn.microsoft.com/en-us/lifecycle/products/windows-7) en janvier 2020. N’utilisez pas Windows 7 pour la banque en ligne, les mots de passe de messagerie ou les comptes sensibles, et n’envoyez pas d’identifiants via les serveurs gratuits d’inconnus ([Est-ce sûr ?](is-it-safe.fr.md)).

Certains programmes ignorent les réglages proxy de Windows. Dans Firefox, choisissez **Utiliser les paramètres proxy du système** ou saisissez la même adresse et le même port. Quand l’ordinateur plus récent est éteint ou que le partage s’arrête, décochez **Utiliser un serveur proxy pour votre réseau local** sur Windows 7 pour retrouver Internet.

## Si ça n’a pas marché

- **L’ordinateur plus récent ne demande pas d’autorisation.** Vérifiez que les deux PC sont sur le même réseau non invité. Si le pare-feu du PC plus récent vous interroge sur les connexions entrantes, autorisez-les.
- **Cela fonctionnait, puis s’est arrêté après un redémarrage.** Votre routeur a peut-être attribué une nouvelle adresse à l’ordinateur plus récent. Vérifiez la page et mettez à jour l’adresse sur Windows 7.
- **Plus d’Internet après l’arrêt.** Décochez **Utiliser un serveur proxy pour votre réseau local** dans les **Paramètres réseau** de Windows 7.

Quelque chose ne fonctionne pas ? Demandez à une IA ou écrivez au projet sur [Telegram](https://t.me/david1799) ou [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
