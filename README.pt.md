# Proxy Workbench

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · **Português** · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) <!-- 简体中文: README.zh-CN.md -->

[Baixar](#baixar-a-versão-333) · [Guia de uso](docs/manual.en.md) · [Mapa de recursos · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [VPN](docs/vpn-personal.md) · [Roadmap](docs/next.md#en)

*O link para o manual abre a versão em inglês.*

**Encontre proxies gratuitos que funcionem com os serviços de que você precisa.**

Você não precisa de uma lista: o Proxy Workbench reúne endereços de fontes públicas, envia requisições reais aos serviços que você escolher e mantém os proxies que retornam a resposta esperada. Você vê os tempos de resposta e o motivo de cada falha. Exporte os endereços aprovados ou use-os por meio de um único gateway local. Também é possível importar seus próprios proxies.

**[Experimentar a demo](https://davidvoitenko.github.io/proxy-workbench/demo.html)　·　[Baixar a versão 3.3.3](#baixar-a-versão-333)　·　[Configurar a VPN no Android](docs/personal-vpn-android.md)**

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tabela de resultados do Proxy Workbench com o tempo de resposta e o resultado da verificação de cada proxy" width="900"></a>

*Clique na captura de tela para explorar a interface com dados de exemplo.*

## Baixar a versão 3.3.3

Os downloads para Windows e Mac já incluem o Python. Faça um backup do seu espaço de trabalho antes de atualizar.

> **As versões 3.3.3 para Mac e Windows não têm assinatura do editor.** Antes de abrir um arquivo baixado, compare o SHA-256 dele com o valor de uma fonte confiável para a mesma versão e o mesmo nome de arquivo, todos os 64 caracteres. **Não abra o arquivo** se a soma de verificação estiver ausente ou for diferente, ou se algum aviso persistir. Uma soma de verificação igual não confirma a identidade do editor. [O que fazer se o sistema exibir um aviso](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Como conferir o SHA-256</summary>

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`

</details>

| Sistema | Baixar |
| --- | --- |
| Windows x64 | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-windows-x64-portable.zip) |
| Mac · Apple Silicon | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-arm64.zip) |
| Mac · Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-3.3.3-macos-x86_64.zip) |
| Android 10+ · ARM64 · Workbench VPN | [APK](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/workbench-vpn-3.3.3-android-arm64.apk.sha256) |
| Linux · Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy_workbench-3.3.3-py3-none-any.whl) · [Instalação](docs/manual.en.md#install) |

[Todos os arquivos](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v3.3.3) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/SHA256SUMS) · [Código-fonte](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v3.3.3/proxy-workbench-v3.3.3.tar.gz)

## Início rápido

1. Comece com as fontes públicas já selecionadas em **Fontes** ou adicione seus próprios endereços HTTP, HTTPS, SOCKS4 ou SOCKS5. Guarde as entradas com senha em **Meus proxies**.
2. Defina o site e a resposta esperada e inicie uma verificação. Abra uma linha em **Resultados → Atual** para ver cada tentativa.
3. Exporte os endereços aprovados ou inicie o [gateway local](docs/manual.en.md#gateway) e informe o endereço dele no seu aplicativo.

## O que você pode fazer

- **Descobrir e comparar fontes.** Novas instalações vêm com 106 fontes públicas compatíveis ativadas. Adicione suas próprias listas, veja quais fontes trazem endereços únicos que funcionam e confira por quanto tempo os resultados continuam úteis.
- **Testar para o seu caso real.** Verifique um ou mais serviços que você tem permissão para testar. Defina o sucesso pelo status ou pelo conteúdo esperado, compare os tempos de resposta e os detalhes das falhas e repita a verificação para manter os resultados atualizados. Um resultado positivo vale só para aquele serviço e aquela verificação.
- **Usar os endereços verificados.** Filtre e exporte os resultados, use um gateway HTTP/SOCKS5 local ou execute as verificações em um NAS com Docker. A API local, o MCP e o n8n servem para integrações. O Workbench VPN para Android é um aplicativo separado para os seus próprios servidores; ele não fornece servidores VPN.

## Agentes de IA, n8n e scripts

- **Servidor MCP para agentes de IA.** 18 ferramentas: estado do pool e do gateway, andamento das tarefas e, com a sua permissão explícita, uma verificação privada ou uma execução aprovada. Somente leitura por padrão, com um limite de requisições por agente. Ele só se comunica com um Proxy Workbench em execução em `127.0.0.1`.
  Configuração do cliente, ferramentas e limites: [guia do MCP](docs/mcp-status.md)
- **Nós da comunidade para n8n.** Instale o `n8n-nodes-proxy-workbench` no seu n8n auto-hospedado (Settings → Community nodes): monitor do gateway, gatilho, verificações e estado das execuções. [Guia do n8n](docs/n8n.md)
- **Qualquer aplicativo ou script.** Aponte-o para o gateway rotativo `127.0.0.1:8899` (HTTP e SOCKS5 em uma só porta) ou use a [API local](docs/api.md) e a [imagem Docker](docs/docker.md).

## Novidades da versão 3.3.3

- **VPN para Android.** Selecione seus próprios servidores Trojan/TLS no aplicativo para computador e transfira-os para o celular em um único arquivo. A lista é criptografada por padrão. [Configurar o Workbench VPN](docs/personal-vpn-android.md)
- **A porta do gateway não muda.** Troque de rede no Windows sem alterar as configurações de proxy de cada aplicativo.
- **Controles do Windows via Alt+Tab.** Se o ícone da bandeja não aparecer no Windows 11 ARM64, alterne para a janela do Proxy Workbench. Nela você pode abrir a interface, iniciar ou pausar o gateway, ou sair.

## Mapa de recursos

De 196 pedidos, **129 foram verificados** e **24 estão implementados e aguardam verificação**. Clique em um número para ver os recursos específicos, os ambientes testados e o que falta fazer. O mapa interativo está em russo.

| Área | [Verificado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified) | [A verificar](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) | [Iniciado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) | [Não iniciado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open) | [Adiado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred) | [Fora do escopo](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited) |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| [Recursos principais](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core) | [54](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=verified) | [7](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=review) | [2](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=partial) | 0 | 0 | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=core&state=limited) |
| [Extensões](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra) | [22](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=verified) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=review) | [4](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=partial) | [1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=open) | 0 | [3](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=extra&state=limited) |
| [VPN e ferramentas relacionadas](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn) | [53](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=verified) | [13](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=review) | [8](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=partial) | 0 | [5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=deferred) | [19](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=vpn&state=limited) |
| **[Todos os 196 pedidos](https://davidvoitenko.github.io/proxy-workbench/roadmap.html)** | **[129](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=verified)** | **[24](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review)** | **[14](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial)** | **[1](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=open)** | **[5](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=deferred)** | **[23](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=limited)** |

**VPN e dispositivos.** O Workbench VPN para Android 10+ ARM64 exige seus próprios servidores. Nenhum servidor está incluído. No computador, um túnel para todo o sistema requer serviços separados. [Conexões pessoais](docs/vpn-personal.md) · [Perfis de dispositivos](docs/vpn-devices.md) · [31 pedidos sobre VPN · RU](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Como contribuir

É sua primeira vez aqui? Escolha uma [tarefa para começar](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Cada uma indica os arquivos envolvidos e como conferir o resultado. Perguntas e ideias são bem-vindas em [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), em inglês ou russo. As etapas estão em [CONTRIBUTING.md](CONTRIBUTING.md).

Obrigado a todas as pessoas que ajudaram:

[![Colaboradores](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

[Todos os guias](docs/README.md) · [API](docs/api.md) · [Docker](docs/docker.md) · [Privacidade](docs/privacy.md) · [Histórico de mudanças](CHANGELOG.md) · [Como contribuir](CONTRIBUTING.md) · [MIT](LICENSE)
