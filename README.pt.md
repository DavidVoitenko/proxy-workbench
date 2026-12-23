<!-- Generated. Edit packaging/readme/pt.yml and run python packaging/readme/build.py -->

<img src="docs/assets/icon.png" alt="" width="96" height="96">

# Proxy Workbench

**Um só aplicativo, grátis, para duas tarefas: abrir sites bloqueados onde você mora e encontrar proxies que funcionam de verdade.** Ele funciona no seu computador, encontra um servidor ou proxy que responde e faz o navegador e os outros programas passarem por ele. Código aberto, sem conta.

[English](README.md) · [Русский](README.ru.md) · [Українська](README.uk.md) · [Polski](README.pl.md) · [Deutsch](README.de.md) · [Français](README.fr.md) · [Español](README.es.md) · **Português** · [Italiano](README.it.md) · [Türkçe](README.tr.md) · [日本語](README.ja.md) · [简体中文](README.zh-CN.md)

<table>
<tr>

<td width="50%" valign="top">

### Abrir sites bloqueados

Notícias, aplicativos de mensagens ou outros serviços não abrem na sua rede.

**1.** Em **Internet aberta**, cole uma chave e clique em **Adicionar uma chave**. A chave é uma linha como `vless://…`, que vem de um serviço de VPN, de um amigo ou do seu próprio servidor.

**2.** Clique em **Conectar** (na primeira vez, **Baixar e conectar**) e espere aparecer **Conectado**.

**3.** Não tem chave? Clique em **Não tenho chave** e escolha outra opção.

**[Baixar →](#download)**

</td>

<td width="50%" valign="top">

### Encontrar proxies que funcionam

Um proxy leva os seus pedidos a um site a partir de outro endereço. Para testes, scripts e servidores domésticos.

**1.** Abra **Varredura → Início rápido** e escolha um objetivo, ou digite um site que você tem permissão para testar.

**2.** Clique em **Encontrar e verificar**. O aplicativo testa endereços de listas públicas por até três minutos.

**3.** Clique em **Copiar** ou coloque no seu programa um único endereço, o do **Gateway Rotativo**.

**[Experimentar a demo →](https://davidvoitenko.github.io/proxy-workbench/demo.html)**

</td>

</tr>
</table>

**[Baixar a versão 4.0.0](#download)** · [Guia do usuário](docs/manual.en.md) · [Todos os guias](docs/README.md) · [Site](https://davidvoitenko.github.io/proxy-workbench/)

## O que o aplicativo faz

### Abrir sites bloqueados

- **[Chaves e assinaturas](docs/start/i-have-a-key.md).** VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, WireGuard. O aplicativo usa a mais rápida e troca de chave quando ela para de funcionar.
- **Você escolhe os sites.** Você decide o que passa pela chave: tudo, só os sites da sua lista ou tudo, menos os sites da lista, como o do seu banco.
- **[Sem chave](docs/start/no-key.md).** Abra alguns sites diretamente, volte a trocar mensagens no [Telegram](docs/start/telegram.md) ou use Cloudflare WARP, servidores públicos ou Tor (com o Tor Browser instalado).
- **[Por que um site não abre](docs/start/site-does-not-open.md).** O motivo provável e o que pode ajudar, inclusive onde [só abrem sites permitidos](docs/start/allowed-sites-only.md).
- **[Seu próprio servidor](docs/start/own-server.md).** Alugue um com Debian ou Ubuntu. O aplicativo mostra cada mudança e depois faz a configuração.
- **Celular e família.** [Android](docs/start/phone-android.md), [iPhone](docs/start/phone-iphone.md), [o aplicativo em um pendrive](docs/start/without-internet.md) e [a sua internet para um parente](docs/start/help-relatives.md), se o seu provedor deixar outras pessoas se conectarem a você.
- **[Não funciona?](docs/start/it-does-not-work.md)** Encontre a sua mensagem e veja onde clicar.

### Encontrar proxies que funcionam

- **[Reunir](docs/start/find-free-proxies.md).** 112 listas públicas já vêm ativadas. Adicione [a sua própria lista](docs/start/check-my-list.md) e proxies pagos.
- **Verificar.** Tempo de resposta, país e motivo de cada falha, com pedidos reais a sites que você tem permissão para testar. Também em horários programados, em um computador ou NAS.
- **[Usar](docs/start/one-address.md).** Um único endereço, `127.0.0.1:8899`, aceita HTTP e SOCKS5 e troca os proxies por você. Exporte para TXT, CSV ou JSON.
- **[Automatizar](docs/start/api-mcp-n8n.md).** Scripts, agentes de IA e n8n.

<a href="https://davidvoitenko.github.io/proxy-workbench/demo.html"><img src="docs/assets/screenshots/results-dark.png" alt="Tabela de resultados do Proxy Workbench com o tempo de resposta e o resultado da verificação de cada proxy" width="900"></a>

*Resultados de uma verificação de proxies. Clique na imagem para explorar a interface com dados de exemplo.*

<a id="download"></a>

## Baixar a versão 4.0.0

No Windows e no Mac, não é preciso instalar mais nada. Na primeira conexão a sites bloqueados, o aplicativo baixa do GitHub um componente de cerca de 20 MB. Vai atualizar? Antes, [salve uma cópia dos seus dados](docs/storage.md#copy-a-workspace-in-desktop).

> **As versões 4.0.0 para Mac e Windows não têm assinatura do editor.** O Windows e o macOS vão avisar você sobre isso. Primeiro confira se ninguém trocou o arquivo: o SHA-256 dele, uma impressão digital de 64 caracteres, precisa ser igual ao que está na linha desse arquivo em [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Não abra o arquivo** se a soma de verificação não estiver lá ou for diferente. Uma soma de verificação igual não confirma a identidade do editor. [O que fazer se o sistema mostrar um aviso](docs/download-warnings.md#if-your-system-warns-about-a-download)

<details>
<summary>Como conferir o SHA-256</summary>

Coloque o nome do arquivo no lugar de `FILE`.

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

</details>

Baixe o primeiro arquivo da sua linha. **Sobre Este Mac**, no menu Apple, mostra o chip ou o processador.

| Sistema | Baixar |
| --- | --- |
| Windows (x64, quase todos os PCs) | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| Mac, chip Apple (M1 ou mais recente) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| Mac, processador Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| Android 10+ (ARM64, a maioria dos celulares) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) · [ARMv7](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-armv7.apk) · [x86-64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-x86_64.apk) |
| Linux | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Linux, Python 3.11+ | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalação](docs/manual.en.md#install) |

[Todos os arquivos](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Código-fonte](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

## O que o aplicativo não promete

- Nenhum método abre todas as redes. Onde só abrem sites permitidos, o resultado depende do endereço do servidor, da região e da operadora.
- O projeto não mantém servidores nem vende chaves. Servidores públicos e proxies gratuitos são de desconhecidos: nunca digite senhas nem acesse o seu banco por eles.
- Isto não é anonimato. O dono do servidor vê quais sites você visita, e a empresa de hospedagem geralmente sabe quem aluga o servidor.
- Um resultado positivo vale para aquele site, naquele momento.
- As leis sobre VPNs e sites bloqueados variam de país para país e mudam. Antes de tudo, descubra quais valem para você.
- Nem tudo foi testado em redes reais, e o aplicativo para Android nunca foi testado em celulares de verdade. Resultados até agora, em russo: [proxies](https://davidvoitenko.github.io/proxy-workbench/roadmap.html), [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel).

## Privacidade

Sem conta, sem estatísticas de uso e sem relatórios automáticos de falhas. As chaves e os resultados ficam no seu computador.<br>
Os sites, servidores e proxies aos quais você se conecta veem os seus pedidos. [Detalhes](docs/privacy.md)

## Para desenvolvedores

- **[API](docs/api.md).** Inicie verificações e leia os resultados por HTTP local.
- **[MCP](docs/mcp-status.md).** Um servidor local para agentes de IA, somente leitura por padrão.
- **[n8n](docs/n8n.md).** Nodes da comunidade `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Verificador, API e gateway para um servidor ou NAS.
- **[Linha de comando](docs/guide.md).** `proxy-workbench --help` do pacote Python, `proxy-workbench-cli --help` no Windows, se você o adicionar ao PATH durante a instalação.

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Como contribuir

É a sua primeira vez aqui? Escolha uma [tarefa boa para começar](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue). Cada uma indica os arquivos envolvidos e como conferir o resultado. Perguntas e ideias são bem-vindas em [Discussions](https://github.com/DavidVoitenko/proxy-workbench/discussions), em inglês ou russo. Os passos estão em [CONTRIBUTING.md](CONTRIBUTING.pt.md).

Obrigado a todos que ajudaram:

[![Colaboradores](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licença

[MIT](LICENSE). O aplicativo para Android tem licença própria, [GPL-3.0](native/android-vpn/LICENSE).

[Histórico de mudanças](CHANGELOG.md) · [Planos](docs/next.pt.md)
