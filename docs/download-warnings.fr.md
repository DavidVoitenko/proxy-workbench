# Si votre système affiche un avertissement au sujet d’un téléchargement

*Français · [Original en anglais](download-warnings.md#if-your-system-warns-about-a-download). En cas de divergence, la version anglaise fait foi.*

**Arrêtez-vous et n’ouvrez pas le fichier.** Laissez les protections de sécurité activées. Si le système a mis le fichier en quarantaine ou l’a supprimé, ne revenez pas sur cette décision. Notez le nom de l’alerte, le nom du fichier, la version et le lien de la release. Un avertissement ne prouve pas à lui seul qu’il s’agit d’un faux positif.

Les programmes d’installation des versions 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 et 3.1.0 ne portent aucune signature d’éditeur. Pour la version 3.2.0, utilisez la [liste séparée couvrant les 12 fichiers](checksums-v3.2.0.txt), `SHA256SUMS` compris. La [commande de vérification](signing.md#release-320) fonctionne hors ligne. Pour une vérification manuelle, procurez-vous le SHA-256 auprès d’une source fiable, pour la même version et la même architecture. Pour les releases qui comportent des sommes de contrôle, cherchez le nom exact du fichier Windows suivi de `.sha256`, ou le nom exact de l’image disque dans `SHA256SUMS-macos-arm64` ou `SHA256SUMS-macos-x86_64`. Si aucune entrée ne correspond, n’ouvrez pas le fichier.

Dans le dossier de téléchargement, remplacez `FILE` par le nom exact du fichier et exécutez la commande correspondant à votre système. Comparez les 64 caractères, sans tenir compte de la casse.

- Windows PowerShell · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- Terminal macOS · `shasum -a 256 'FILE'`

Vérifiez la [page des releases du projet](https://github.com/DavidVoitenko/proxy-workbench/releases), la version, la plateforme et l’architecture. Pour les fichiers signés, vérifiez l’éditeur dans les détails de la signature numérique. Si la release fournit une attestation de build, [vérifiez l’origine du build](signing.md#verify-the-build-origin) par rapport au dépôt et au commit attendus.

Si l’empreinte diffère, si l’origine est incertaine ou si l’avertissement persiste, interrompez l’installation. Transmettez le texte de l’avertissement et les informations de la release à votre équipe de sécurité. Ne divulguez ni le fichier, ni vos données personnelles, ni vos clés.

## Vérifier une release via GitHub

Les releases 3.1.0 et 3.2.0 ne disposent pas d’un jeu complet d’attestations. Pour les releases dotées d’attestations et d’un fichier `SHA256SUMS` commun, téléchargez ce fichier en même temps que l’artefact. Utilisez une installation de Proxy Workbench dont la fiabilité est établie séparément et qui dispose de `verify-release`, ainsi que GitHub CLI (`gh`) authentifié. Remplacez `vVERSION` par le tag exact et `FILE` par le chemin de votre téléchargement. Pour une vérification complète, utilisez un répertoire dédié `DIR` contenant toutes les pièces jointes, y compris les manifestes et les listes de sommes de contrôle. Excluez les deux liens « Source code » générés automatiquement par GitHub.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

La commande utilise `gh` pour rechercher les métadonnées du tag et des artefacts, ainsi que les attestations d’après l’empreinte. Le contenu des fichiers reste sur votre machine. Ajoutez `--commit` suivi des 40 caractères d’un commit examiné de manière indépendante pour l’imposer. Un résultat positif confirme que les octets vérifiés proviennent du workflow de release du projet. [Vérifiez séparément la signature de l’éditeur](signing.md). Arrêtez-vous au moindre échec, y compris s’il peut s’agir d’un fichier remis en ligne manuellement. La release 3.1.0 ne dispose d’aucune preuve de ce type.

## Vérification SHA-256 hors ligne

Pour la version 3.1.0, utilisez la [liste complète](checksums-v3.1.0.txt) et suivez les [instructions pour un fichier unique ou un dossier complet](signing.md#release-310). Cette liste a été établie après la release. Elle ne constitue ni une signature d’éditeur ni une attestation de build.

Pour une comparaison automatisée, utilisez une copie du dépôt du projet dont la fiabilité est établie séparément et Python 3.11 ou une version ultérieure. Exécutez les commandes depuis la racine du projet et remplacez les noms de fichiers d’exemple contenant `VERSION` par les noms réels.

Pour un seul téléchargement, placez le fichier `.sha256` correspondant à côté de lui. Vous pouvez aussi indiquer en deuxième argument le fichier `SHA256SUMS` commun ou la liste de sommes de contrôle de l’architecture macOS correspondante.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

L’outil lit des fichiers locaux sans exécuter le téléchargement ni envoyer de données. Il exige une seule correspondance exacte du nom de fichier, casse comprise. Le code de sortie 0 signifie que la somme de contrôle correspond, 1 indique une différence ou une vérification incomplète, et 2 une syntaxe de commande invalide.

**Un SHA-256 qui correspond ne prouve ni l’innocuité du fichier ni l’identité de son auteur.** Un attaquant qui aurait remplacé à la fois le fichier et la somme de contrôle pourrait obtenir une correspondance. Le résultat ne vaut jamais autorisation d’exécuter le fichier.

Sections disponibles uniquement en anglais : [format JSON et format des sommes de contrôle](download-warnings.md#json-and-checksum-format) · [signalements à examiner avant une release, pour les mainteneurs](download-warnings.md#review-existing-reports-before-a-release)
