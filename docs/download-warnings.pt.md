# Se o sistema exibir um alerta sobre um download

*Português (Brasil) · [Original em inglês](download-warnings.md#if-your-system-warns-about-a-download). Em caso de divergência, prevalece a versão em inglês.*

**Pare e não abra o arquivo.** Mantenha as proteções de segurança ativadas. Se o sistema colocou o arquivo em quarentena ou o removeu, não reverta essa decisão. Anote o nome do alerta, o nome do arquivo, a versão e o link da release. Um alerta, por si só, não comprova um falso positivo.

Os instaladores 3.3.3, 3.3.2, 3.3.1, 3.3.0, 3.2.0 e 3.1.0 não têm assinatura do editor. Para a 3.2.0, use a [lista separada que cobre todos os 12 arquivos](checksums-v3.2.0.txt), incluindo `SHA256SUMS`. O [comando de verificação](signing.md#release-320) funciona offline. Para uma verificação manual, obtenha o SHA-256 de uma fonte confiável para a mesma versão e arquitetura. Nas releases que incluem somas de verificação, procure o nome do arquivo do Windows correspondente com `.sha256` no final ou o nome exato da imagem de disco em `SHA256SUMS-macos-arm64` ou `SHA256SUMS-macos-x86_64`. Se não houver uma entrada correspondente, não abra o arquivo.

Na pasta de downloads, substitua `FILE` pelo nome exato do arquivo e execute o comando do seu sistema. Compare todos os 64 caracteres, sem diferenciar maiúsculas de minúsculas.

- PowerShell do Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`
- Terminal do macOS · `shasum -a 256 'FILE'`

Confira a [página de releases do projeto](https://github.com/DavidVoitenko/proxy-workbench/releases), a versão, a plataforma e a arquitetura. Em arquivos assinados, confira o editor nos detalhes da assinatura digital. Se a release oferecer um atestado de build, [verifique a origem do build](signing.md#verify-the-build-origin) em relação ao repositório e ao commit esperados.

Se o hash for diferente, a origem for incerta ou o alerta persistir, interrompa a instalação. Envie o texto do alerta e os detalhes da release à sua equipe de segurança. Não divulgue o arquivo, dados pessoais nem chaves.

## Verificar uma release pelo GitHub

As releases 3.1.0 e 3.2.0 não têm um conjunto completo de atestados. Nas releases com atestados e um `SHA256SUMS` comum, baixe esse arquivo junto com o artefato. Use uma instalação do Proxy Workbench com `verify-release` cuja confiança tenha sido estabelecida separadamente e um GitHub CLI (`gh`) autenticado. Substitua `vVERSION` pela tag exata e `FILE` pelo caminho do seu download. Para uma verificação completa, use um diretório dedicado `DIR` com todos os anexos, incluindo manifestos e listas de somas de verificação. Não inclua os dois links automáticos “Source code” do GitHub.

```sh
proxy-workbench verify-release vVERSION FILE
proxy-workbench verify-release vVERSION --all DIR
```

O comando usa o `gh` para consultar os metadados da tag e dos artefatos, além dos atestados pelo hash. O conteúdo dos arquivos permanece no seu computador. Para fixar um commit, adicione `--commit` seguido de todos os 40 caracteres de um commit revisado de forma independente. O sucesso confirma que os bytes verificados vieram do workflow de release do projeto. [Verifique a assinatura do editor separadamente](signing.md). Pare diante de qualquer falha, inclusive um possível reenvio manual. A release 3.1.0 não tem essa comprovação.

## Verificação offline do SHA-256

Para a 3.1.0, use a [lista completa](checksums-v3.1.0.txt) e siga as [instruções para um único arquivo ou para a pasta completa](signing.md#release-310). A lista foi compilada depois da release. Ela não fornece assinatura do editor nem atestado de build.

Para uma comparação automatizada, use uma cópia do repositório do projeto cuja confiança tenha sido estabelecida separadamente e Python 3.11 ou mais recente. Execute os comandos na raiz do projeto e substitua os nomes de exemplo que contêm `VERSION` pelos nomes reais.

Para um único download, coloque o arquivo `.sha256` correspondente ao lado dele. Como alternativa, passe como segundo argumento o `SHA256SUMS` comum ou a lista de somas de verificação da arquitetura do macOS correspondente.

```sh
python packaging/check_download.py proxy-workbench-VERSION-windows-x64-setup.exe
python packaging/check_download.py proxy-workbench-VERSION-macos-arm64.dmg SHA256SUMS-macos-arm64 --json
```

O verificador lê arquivos locais sem executar o download nem enviar dados. Ele exige uma única correspondência exata do nome do arquivo, diferenciando maiúsculas de minúsculas. O código de saída 0 significa que a soma de verificação coincidiu, 1 significa divergência ou verificação incompleta e 2 significa sintaxe de comando inválida.

**Um SHA-256 correspondente não comprova segurança nem autoria.** Um invasor que tenha substituído tanto o arquivo quanto a soma de verificação poderia produzir uma correspondência. O resultado nunca é uma liberação para executar o arquivo.

Somente em inglês: [formato do JSON e das somas de verificação](download-warnings.md#json-and-checksum-format) · [relatórios antes de uma release, para mantenedores](download-warnings.md#review-existing-reports-before-a-release)
