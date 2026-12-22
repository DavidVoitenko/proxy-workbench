---
layout: manual
lang: pt
title: "Comece a usar o Proxy Workbench"
description: "Instale o aplicativo, verifique a primeira lista, conecte o gateway local e exporte os proxies que funcionam. Guia rápido em português."
back_to_top: "Voltar ao topo"
all_guides: "Todos os guias"
---

# Comece a usar o Proxy Workbench

*Português (Brasil) · [Manual completo em inglês](manual.en.md). Esta é uma versão resumida. Em caso de divergência, prevalece a versão em inglês.*

[Instalar](#install) · [Primeira verificação](#check) · [Gateway](#gateway) · [Exportar](#export) · [Solução de problemas](#help)

<a id="install"></a>

## Instalar o Proxy Workbench

> **Estes instaladores não são assinados.** Compare o SHA-256 com um valor confiável para o mesmo arquivo. Se for diferente ou não estiver disponível, não abra o arquivo. [Alertas de download](download-warnings.pt.md). Uma soma de verificação não comprova quem é o editor.

- **Mac com chip da série M (Apple Silicon)** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip)
- **Mac · Intel** · [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip)
- **Windows x64** · [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip)
- [Wheel do Python](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Código-fonte completo](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS)

Faça backup do seu espaço de trabalho antes de instalar. No Windows 11 ARM64, o ícone da bandeja pode não aparecer ao entrar no sistema. Pressione **Alt+Tab** para selecionar a janela do Proxy Workbench ou abra o aplicativo novamente.

**Instale o wheel.** Depois de verificar o SHA-256, ative um ambiente virtual com Python 3.11+. Execute estes comandos na pasta de downloads.

```sh
python -m pip install ./proxy_workbench-3.3.3-py3-none-any.whl
proxy-workbench
```

No Linux, ou em outro computador com Python 3.11+, Git e pipx, instale o código-fonte da versão marcada por tag e inicie o aplicativo desktop.

```sh
pipx install git+https://github.com/DavidVoitenko/proxy-workbench.git@v3.3.3
proxy-workbench
```

Se o executável não for encontrado após a instalação, execute `pipx ensurepath` e abra um novo terminal. Em uma cópia existente do código-fonte, use `Start.bat`, `Start.command` ou `./run.sh`.

<a id="check"></a>

## Primeira verificação

1. Use uma lista que você controla. Em **Fontes**, adicione um endereço sem senha. Para contas com credenciais, use **Meus proxies** em uma [cópia do código-fonte](personal.md).
2. Em **Varredura**, escolha uma página HTTPS que você tenha permissão para verificar. Defina o status esperado. Se a página puder retornar um erro com HTTP 200, exija também um trecho curto de texto que apareça somente em uma resposta bem-sucedida.
3. Inicie a verificação. Abra **Resultados → Atual** e expanda uma resposta. Confirme que o serviço respondeu como esperado. Uma conexão bem-sucedida, por si só, não é suficiente.
4. Copie um proxy aprovado ou exporte-o. Se a lista for curta, revise as falhas e o filtro de país antes de verificar mais endereços.

![Tabela de resultados com status e latência](assets/screenshots/results-dark.png)

Para uma lista local sem credenciais na CLI, substitua o nome do arquivo e a URL pelos seus. O comando cria uma pasta de dados separada.

```sh
proxy-workbench run --no-sources --input ./my-proxies.txt --url https://example.org/health --data ./my-run
```

<a id="gateway"></a>

## Conectar um aplicativo

Abra **Gateway**, inicie o serviço de escuta local e copie o endereço exibido. Informe-o nas configurações de proxy do seu aplicativo. Os valores típicos são `http://127.0.0.1:8899` e `socks5h://127.0.0.1:8899`. Use a porta real mostrada no aplicativo. Mantenha o acesso pela LAN desativado, a menos que você queira mesmo compartilhar o acesso.

Teste sua própria página a partir desse aplicativo. Se um navegador não conseguir se conectar, confira se o gateway tem pelo menos um proxy aprovado atual e continua em execução. Restaure a configuração de proxy anterior do navegador quando parar o serviço de escuta. Encaminhe tráfego sensível somente por endpoints confiáveis.

<a id="export"></a>

## Exportar resultados

Em **Resultados**, aplique primeiro os filtros e confira a contagem. Escolha TXT para um endereço por linha, CSV para uma tabela ou JSON para outro programa. Os arquivos exportados são retratos do momento. Confira novamente se os dados estão atualizados antes de usar um arquivo antigo. Não inclua credenciais, listas privadas nem relatórios de diagnóstico em issues públicas.

Para exportar novamente medições existentes sem uma nova verificação, use o mesmo diretório de antes.

```sh
proxy-workbench export --data ./my-run --top 20 --sort quality
```

<a id="help"></a>

## Solução de problemas

### O progresso trava quando meço a velocidade

Deixe a URL de velocidade em branco na primeira passagem. Meça apenas uma seleção pequena usando um arquivo que seja seu. Em uma cópia do código-fonte, limite tanto os bytes quanto o tempo total de download, por exemplo `--speedtest-bytes 5000000 --speedtest-timeout 12`. O temporizador cobre o download inteiro, inclusive transferências lentas e contínuas. [Limites de velocidade](speed-test.md) · [Issue 33](https://github.com/DavidVoitenko/proxy-workbench/issues/33)

### Nenhum resultado atual aparece

Revise o alvo original, a resposta esperada, o horário da última verificação e o perfil selecionado. Se o alvo retornar 429 ou 503, respeite o tempo de espera sugerido. Se apenas um login falhar, confira a conta e a data de expiração no armazenamento privado correspondente. [Mensagens de erro](error-messages.md) · [Guia detalhado](guide.md)

Somente em inglês: [API local](manual.en.md#api) · [perguntas frequentes](manual.en.md#faq) · [opções avançadas em cada seção](manual.en.md)
