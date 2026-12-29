# Contribuer à Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · **Français** · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Merci de contribuer. Les signalements de bogues, les nouvelles sources publiques de proxys, les traductions, la documentation et le code sont les bienvenus.

Vous voulez seulement configurer l’application ? Le [bot Telegram](https://t.me/ProxyWorkbenchBot) vous guide pas à pas. Les nouveautés et les nouvelles versions sont sur la [chaîne Telegram](https://t.me/ProxyWorkbench).

## Quelques façons de contribuer

- **Signaler un bogue :** ouvrez une [issue](https://github.com/DavidVoitenko/proxy-workbench/issues) en indiquant votre système, la version de l’application et ce que vous pensiez voir. Les informations de diagnostic dans **Fonctionnement** sont très utiles.
- **Proposer une source :** ajoutez-la à [l’issue nº 6](https://github.com/DavidVoitenko/proxy-workbench/issues/6), avec son URL et le format fourni.
- **Améliorer une traduction.** Suivez le [guide de traduction d’une page](../development/translating.md). Lancez `python packaging/locale_coverage.py --summary` pour voir quels dictionnaires de l’interface, parmi les 12, ont besoin d’aide.
- **Prendre une tâche :** cherchez les issues avec le label [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) ou [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), ou choisissez un élément de la [feuille de route](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

## Votre première pull request

1. Choisissez une issue avec le label [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) et laissez un commentaire pour éviter que quelqu’un d’autre commence la même tâche. Chaque issue précise les fichiers concernés et la façon de vérifier le résultat.
2. Créez un fork du dépôt et suivez les instructions de [configuration pour le développement](#configuration-pour-le-développement).
3. Faites la modification et lancez les tests indiqués dans l’issue, par exemple `python -m unittest tests.project.test_feature_map`. Si possible, lancez toute la suite avec `python packaging/run_tests.py` avant d’ouvrir la pull request.
4. Ouvrez une pull request en décrivant ce que l’utilisateur voit avant et après, et mentionnez le numéro de l’issue (`Fixes #123`).

Vous pouvez poser vos questions dans l’issue ou dans les [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), en russe ou en anglais.

## Gérer le lien de sponsoring

[GitHub Sponsors](../../.github/FUNDING.yml) est la seule plateforme de financement configurée dans cette copie du dépôt. Le nom d’utilisateur correspond au propriétaire du dépôt d’origine. Avant toute publication, vérifiez que le propriétaire a un profil Sponsors public et actif et que le dépôt accepte les sponsorings. Un lien qui mène à un profil utilisateur ordinaire ne prouve pas que les dons sont possibles. Suivez les [instructions de GitHub pour le bouton de sponsoring](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Si vous gérez un fork, vérifiez le bénéficiaire avant d’activer les sponsorings. Workbench ne traite pas les paiements, n’affiche pas d’offres d’affiliation et ne modifie pas les vérifications disponibles aux contributeurs.

## Garder le guide à jour

Toute modification visible par l’utilisateur doit être accompagnée de la documentation correspondante dans la même pull request. Si l’action demandée à l’utilisateur change, mettez à jour ensemble [le manuel anglais](../program/manual.en.md) et [le manuel russe](../program/manual.ru.md). Gardez les mêmes identifiants de section dans les deux langues pour que le changement de langue conserve la position de lecture. Pour toute nouvelle fonction, ajoutez un lien vers son guide dans [l’index de la documentation](../README.md). Indiquez les fonctions qui nécessitent une copie du dépôt pour le développement. Dans les deux fichiers README, les instructions d’installation doivent correspondre aux versions réellement publiées.

## Garder les modules ciblés

Depuis la copie du dépôt, lancez `python -I -B -S packaging/module_sizes.py` pour afficher les dix sources écrites à la main les plus longues. Pour vérifier le respect de la limite proposée de 2 000 lignes, lancez la même commande avec `--limit 2000`. Le script compte les lignes physiques des fichiers suivis, sauf les tests, les catalogues, les données et les six [fichiers du navigateur assemblés](../../frontend/README.md). Ajoutez les nouveaux fichiers à l’index avant de compter. La limite facultative affiche chaque fichier qui la dépasse et renvoie le code de sortie 1 si c’est le cas. Elle ne bloque ni une version ni une fusion.

Séparez un grand module selon les responsabilités. Gardez les imports publics fonctionnels et lancez les mêmes tests de comportement avant et après le déplacement. Soumettez séparément les changements de comportement pour que les personnes qui relisent puissent comparer les deux versions.

<a id="development-setup"></a>

## Configuration pour le développement

Utilisez Python 3.11 ou une version plus récente, ainsi que Git. Le [guide de l’API](../automation/api.md) explique comment soumettre des tâches, suivre leur progression, récupérer les résultats et relancer les essais.

```sh
git clone https://github.com/DavidVoitenko/proxy-workbench.git
cd proxy-workbench
python -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
python -m proxy_workbench --version
```

Sous Windows, activez l’environnement dans PowerShell avec `.venv\Scripts\Activate.ps1`. Lancez `python -m proxy_workbench` pour ouvrir l’interface de bureau.

## Code du navigateur

Modifiez les sources de `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` et `vpn-preview.js` dans [frontend](../../frontend/README.md). Lancez `python -I -B -S frontend/build.py --write` et soumettez ensemble les sources modifiées et les fichiers générés. Les fichiers utilisés par les navigateurs servent aussi aux tests du navigateur, qui restent inchangés. Modifiez les autres scripts et les dix packs de langues supplémentaires directement dans `proxy_workbench/ui`.

## Vérification

Depuis la racine du dépôt, lancez les mêmes tests locaux que dans l’intégration continue. Les tests utilisent des données d’entrée synthétiques, des fichiers de test locaux et des bases de données temporaires.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Lors de la découverte des tests et de leur exécution, le lanceur limite les appels Python aux sockets et au DNS à l’interface locale. Toute tentative vers l’extérieur fait échouer l’exécution, même si l’application intercepte l’exception. Les processus Python enfants qui héritent de l’environnement du lanceur et chargent `sitecustomize` utilisent la même protection. Les autres exécutables, dont Node, ont besoin de leurs propres fichiers de test locaux. Pour vérifier hors ligne tout l’arbre des processus, utilisez l’isolation réseau du système d’exploitation.

Les tests habituels de la passerelle utilisent une interface simulée et vérifient l’adresse de liaison demandée pendant que le service écoute sur l’interface locale. Pour tester une véritable interface LAN privée sur un réseau de confiance, lancez séparément `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. Le test ouvre brièvement un service avec authentification sur l’interface choisie et indique qu’il est ignoré si aucune interface privée n’est disponible.

Pour toute modification de l’API de contrôle, mettez à jour ensemble les routes correspondantes et le [document OpenAPI intégré au paquet](../../proxy_workbench/openapi.json). Vérifiez l’API avec `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. Le test de charge facultatif de l’API s’exécute sur macOS et Linux avec `python -m tests.support.soak_api --seconds 900`.

## Licence de votre contribution

Les nouvelles contributions sont soumises à la licence du dossier que vous modifiez : GPL-3.0-only dans `native/android-vpn`, MIT dans `integrations/n8n`, `integrations/home-assistant`, `examples/` et les recettes d’intégration dans `integrations/`, AGPL-3.0-only dans tous les autres dossiers.

En envoyant une contribution, vous autorisez aussi l’auteur du projet (Davyd Voitenko) à la publier également sous d’autres conditions. Vous gardez vos droits d’auteur et le droit d’utiliser votre propre code où vous le souhaitez. Vous n’avez rien à signer. [Toute la section en anglais](../../CONTRIBUTING.md#license-of-your-contribution)

## Pull requests

- Limitez chaque pull request à une seule modification et ajoutez ou mettez à jour les tests correspondants.
- Décrivez ce que l’utilisateur verra avant et après la modification.
- Ajoutez une ligne sous **Unreleased** dans [CHANGELOG.md](../../CHANGELOG.md).
- L’intégration continue doit réussir sous Linux, macOS et Windows.

## Sécurité

Signalez les failles en privé via les [avis de sécurité GitHub](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), et non dans une issue publique.

## Utilisation responsable

Les contributions doivent servir les objectifs du projet : expérimentations techniques, mesures de disponibilité et vérifications de qualité. Consultez [Privacy and responsible use](../privacy.md#before-your-first-check) (en anglais).
