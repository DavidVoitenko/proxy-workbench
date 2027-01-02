# Contribuer à Proxy Workbench

[English](../../CONTRIBUTING.md) · [Русский](CONTRIBUTING.ru.md) · [Українська](CONTRIBUTING.uk.md) · [Deutsch](CONTRIBUTING.de.md) · [Español](CONTRIBUTING.es.md) · **Français** · [Italiano](CONTRIBUTING.it.md) · [Polski](CONTRIBUTING.pl.md) · [Português](CONTRIBUTING.pt.md) · [Türkçe](CONTRIBUTING.tr.md) · [日本語](CONTRIBUTING.ja.md) · [简体中文](CONTRIBUTING.zh-CN.md)

Merci de votre aide. Les signalements de bogues, les nouvelles sources publiques de proxys, les traductions, la documentation et le code sont les bienvenus.

Vous voulez seulement configurer l’application ? Le [bot Telegram](https://t.me/ProxyWorkbenchBot) vous guide pas à pas. Les nouveautés et les nouvelles versions sont sur la [chaîne Telegram](https://t.me/ProxyWorkbench).

## Comment aider rapidement

**En cinq minutes, sans écrire de code.** Ce que vous publiez sur GitHub est public et affiche votre nom GitHub. Si cela peut vous nuire, ne publiez rien.

- **[Dire si ça fonctionne sur votre réseau](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml).** Quatre choix. Les réponses forment le tableau [Où ça fonctionne](../readme/README.fr.md#where-it-works).
- **[Voter pour une idée](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop)** avec la flèche à côté, ou proposer la vôtre.
- **[Envoyer une liste](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml)** de proxys ou de serveurs gratuits qui se met à jour toute seule.
- **[Signaler une phrase qui sonne mal](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml)** dans votre langue.

**Si vous avez plus de temps**

- **Signaler un bogue :** utilisez le [formulaire](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=bug_report.yml) et indiquez votre système, la version et ce que vous vous attendiez à voir. Les informations de diagnostic dans **Fonctionnement** sont très utiles.
- **Améliorer une traduction.** Suivez le [guide de traduction d’une page](../development/translating.md). Lancez `python packaging/locale_coverage.py --summary` pour voir quels dictionnaires de l’interface, parmi les 12, ont besoin d’aide.
- **Prendre une tâche** avec le label [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) ou [`help wanted`](https://github.com/DavidVoitenko/proxy-workbench/labels/help%20wanted), ou un élément de la [feuille de route](https://github.com/DavidVoitenko/proxy-workbench/issues/17).

Chaque personne dont la modification est acceptée est citée dans les notes de la version suivante et affichée sur la page d’accueil. Si vous ne le souhaitez pas, indiquez-le dans la pull request. Merci de lire [nos règles de conduite](../../.github/CODE_OF_CONDUCT.md).

## Votre première pull request

1. Choisissez une issue avec le label [`good first issue`](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue) et laissez un commentaire pour que personne d’autre ne commence la même tâche. Chaque issue précise les fichiers concernés et la façon de vérifier le résultat.
2. Créez un fork du dépôt et suivez les instructions de [configuration pour le développement](#configuration-pour-le-développement).
3. Faites la modification et lancez les tests indiqués dans l’issue, par exemple `python -m unittest tests.project.test_feature_map`. Si possible, lancez tous les tests avec `python packaging/run_tests.py` avant d’ouvrir la pull request.
4. Ouvrez une pull request en décrivant ce que l’utilisateur voit avant et après, et mentionnez le numéro de l’issue (`Fixes #123`).

Vous pouvez poser vos questions dans l’issue ou dans les [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), en russe ou en anglais.

## Gérer le lien de sponsoring

[GitHub Sponsors](../../.github/FUNDING.yml) est la seule plateforme de financement configurée dans cette copie du dépôt. Le nom d’utilisateur correspond au propriétaire du dépôt d’origine. Avant toute publication, vérifiez que le propriétaire a un profil Sponsors public et actif et que le dépôt accepte les sponsorings. Un lien qui redirige vers un profil utilisateur ordinaire ne prouve pas que les dons sont possibles. Suivez les [instructions de GitHub pour le bouton de sponsoring](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/customizing-your-repository/displaying-a-sponsor-button-in-your-repository).
Si vous gérez un fork, vérifiez le bénéficiaire avant d’activer les sponsorings. Workbench ne traite pas les paiements, n’affiche pas d’offres d’affiliation et ne modifie pas les vérifications disponibles pour les contributeurs.

## Pour les responsables : la page sur GitHub

Les fichiers se trouvent dans `packaging/community`. La commande `python packaging/community/setup_github.py` compare les labels, les messages d’ouverture des Discussions et les premières tâches avec la page GitHub, sans rien modifier. Indiquez un élément et ajoutez `--apply` pour l’appliquer. Chaque lundi, le workflow **Where it works** compte les retours sur les réseaux et met à jour le tableau ainsi que les images du README. Un retour portant le label `invalid` n’est pas pris en compte. Le texte d’une nouvelle version cite automatiquement les personnes ayant contribué aux commits.

## Garder le guide à jour

Toute modification visible par l’utilisateur doit être accompagnée de la documentation correspondante dans la même pull request. Si l’action demandée à l’utilisateur change, mettez à jour ensemble [le manuel anglais](../program/manual.en.md) et [le manuel russe](../program/manual.ru.md). Gardez les mêmes identifiants de section dans les deux langues pour que le changement de langue conserve la position de lecture. Pour toute nouvelle fonction, ajoutez un lien vers son guide dans [l’index de la documentation](../README.md). Signalez les fonctions qui nécessitent une copie de développement du dépôt. Dans les deux fichiers README, les instructions d’installation doivent correspondre aux versions réellement publiées.

## Garder des modules bien découpés

Depuis la copie du dépôt, lancez `python -I -B -S packaging/module_sizes.py` pour afficher les dix fichiers de code écrits à la main les plus longs. Pour vérifier le respect de la limite proposée de 2 000 lignes, lancez la même commande avec `--limit 2000`. Le script compte les lignes physiques des fichiers suivis, sauf les tests, les catalogues, les données et les six [fichiers du navigateur assemblés](../../frontend/README.md). Ajoutez les nouveaux fichiers à l’index Git avant de compter. La limite facultative affiche chaque fichier qui la dépasse et renvoie le code de sortie 1 si c’est le cas. Elle ne bloque ni une version ni une fusion.

Découpez un grand module selon le rôle de chaque partie. Gardez les imports publics fonctionnels et lancez les mêmes tests de comportement avant et après le déplacement. Soumettez séparément les changements de comportement pour que les personnes qui relisent puissent comparer les deux versions.

## Placer un fichier dans le bon dossier

La page [Où se trouve quoi](../architecture.md) indique ce qui va dans chaque dossier. Si votre branche ou votre pull request est plus ancienne que cette organisation, rien n’est perdu : fusionnez `main` dans votre branche, puis lancez `python packaging/layout/move.py`. Le script déplace vos nouveaux fichiers dans les bons dossiers et corrige les imports, les chemins et les liens. Si la fusion vous pose problème, laissez la pull request telle quelle : nous la transférerons avec `packaging/layout/patch.py`.

<a id="development-setup"></a>

## Configuration pour le développement

Utilisez Python 3.11 ou une version plus récente, ainsi que Git. Le [guide de l’API](../automation/api.md) explique comment lancer des tâches, suivre leur progression, récupérer les résultats et réessayer en cas d’échec.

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

Modifiez les sources de `index.html`, `style.css`, `app.js`, `personal.js`, `providers.js` et `vpn-preview.js` dans [frontend](../../frontend/README.md). Lancez `python -I -B -S frontend/build.py --write` et incluez ensemble dans le même commit les fichiers sources modifiés et les fichiers générés. Les fichiers utilisés par les navigateurs servent aussi aux tests du navigateur, qui restent inchangés. Modifiez les autres scripts et les dix packs de langues supplémentaires directement dans `proxy_workbench/ui`.

## Vérification

Depuis la racine du dépôt, lancez les mêmes tests locaux que dans l’intégration continue. Les tests utilisent des données de test factices, des fichiers de test locaux et des bases de données temporaires.

```sh
python packaging/run_tests.py
node --check proxy_workbench/ui/app.js
```

Lors de la recherche et de l’exécution des tests, le lanceur limite les appels Python aux sockets et au DNS à l’interface locale. Toute tentative vers l’extérieur fait échouer l’exécution, même si l’application intercepte l’exception. Les processus Python enfants qui héritent de l’environnement du lanceur et chargent `sitecustomize` utilisent la même protection. Les autres exécutables, dont Node, ont besoin de leurs propres fichiers de test locaux. Pour vérifier hors ligne l’ensemble des processus, utilisez l’isolation réseau du système d’exploitation.

Les tests habituels de la passerelle utilisent une interface simulée et vérifient l’adresse de liaison demandée pendant que le service écoute sur l’interface locale. Pour tester une véritable interface LAN privée sur un réseau de confiance, lancez séparément `python -m unittest tests.support.live_lan.LiveLanRecipeTests`. Le test ouvre brièvement un service avec authentification sur l’interface choisie et indique qu’il est ignoré si aucune interface privée n’est disponible.

Pour toute modification de l’API de contrôle, mettez à jour ensemble les routes correspondantes et le [document OpenAPI intégré au paquet](../../proxy_workbench/openapi.json). Vérifiez l’API avec `python -m unittest tests.web.api.test_apiv1_service tests.proxies.checks.test_api_combined_run`. Le test de charge facultatif de l’API s’exécute sur macOS et Linux avec `python -m tests.support.soak_api --seconds 900`.

## Licence de votre contribution

Les nouvelles contributions sont soumises à la licence du dossier que vous modifiez : GPL-3.0-only dans `native/android-vpn`, MIT dans `integrations/n8n`, `integrations/home-assistant`, `examples/` et les recettes d’intégration dans `integrations/`, AGPL-3.0-only dans tous les autres dossiers.

En envoyant une contribution, vous autorisez aussi l’auteur du projet (Davyd Voitenko) à la publier sous d’autres conditions. Vous gardez vos droits d’auteur et le droit d’utiliser votre propre code où vous le souhaitez. Vous n’avez rien à signer.

- N’envoyez que ce que vous avez écrit vous-même ou que vous avez le droit de transmettre. Pour du code écrit par quelqu’un d’autre, indiquez l’auteur, l’adresse et la licence.
- Ne copiez pas de code depuis `native/android-vpn` vers d’autres dossiers : la licence GPL s’y appliquerait aussi. Le sens inverse est permis.
- Une nouvelle bibliothèque peut bloquer la compilation avec le message « no known license ». [Que faire dans ce cas](../program/licences.md#for-contributors).

## Pull requests

- Limitez chaque pull request à une seule modification et ajoutez ou mettez à jour les tests correspondants.
- Décrivez ce que l’utilisateur verra avant et après la modification.
- Ajoutez une ligne sous **Unreleased** dans [CHANGELOG.md](../../CHANGELOG.md).
- L’intégration continue doit réussir sous Linux, macOS et Windows.

## Sécurité

Signalez les failles en privé via les [avis de sécurité GitHub](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), et non dans une issue publique.

## Utilisation responsable

Les contributions doivent servir les objectifs du projet : expérimentations techniques, mesures de disponibilité et vérifications de qualité. Consultez [Privacy and responsible use](../privacy.md#before-your-first-check) (en anglais).
