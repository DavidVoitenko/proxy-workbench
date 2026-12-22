<!-- Generated. Edit packaging/readme/pt.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Um portão aberto com um caminho iluminado até um globo brilhante, um notebook e um celular com um grande botão redondo de ligar" width="100%"></picture>

# Proxy Workbench

**VPN grátis e proxies grátis em um só aplicativo. Um botão, sem cadastro.**

Clique em **Conectar**: o aplicativo procura uma forma que funcione, conecta sozinho e abre os sites bloqueados no navegador.

Windows · macOS · Linux · Android · iPhone com um aplicativo da App Store

<sub><a href="README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <b>Português</b> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

</div>

<a id="download"></a>

## Baixar 4.0.0

Baixe o primeiro arquivo da sua linha. No Windows e no Mac, não precisa instalar mais nada. Na primeira conexão, o aplicativo baixa sozinho mais um componente do GitHub, com cerca de 20 MB.

<details>
<summary>O Windows ou o macOS avisou sobre o arquivo? Veja como conferir e abrir</summary>

As versões 4.0.0 para Mac e Windows não têm assinatura do editor, então o sistema mostra um aviso. Primeiro, confira se ninguém trocou o arquivo: o SHA-256, uma sequência de 64 caracteres, precisa ser igual ao da linha em [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Não abra o arquivo** se a soma de verificação não estiver lá ou for diferente. Uma soma de verificação igual não confirma a identidade do editor.

Coloque o nome do arquivo no lugar de `FILE`:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[O que fazer quando o sistema mostra um aviso, passo a passo](docs/download-warnings.md#if-your-system-warns-about-a-download). Qual é o seu Mac? O menu Apple, em **Sobre Este Mac**, mostra o chip ou o processador. Vai atualizar? Primeiro, [salve uma cópia dos seus dados](docs/storage.md#move-to-another-computer).

</details>

| Sistema | Baixar |
| --- | --- |
| **Windows** (x64, quase qualquer PC) | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, chip Apple (M1 ou mais novo) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, processador Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| **Android** 10 ou mais novo (ARM64, a maioria dos celulares) | [Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [SHA-256](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk.sha256) |
| **iPhone** | [Três formas de conectar, sem precisar do nosso aplicativo](docs/start/phone-iphone.pt.md) |
| Qualquer sistema com Python 3.11 ou mais novo | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalação](docs/manual.en.md#install) |

[Todos os downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Código-fonte](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

<table>
<tr>

<td width="50%" valign="top">

### Abrir sites bloqueados

Uma VPN grátis para o computador e o celular.

**1.** Abra o aplicativo e escolha **Abrir sites bloqueados**.

**2.** Clique em **Conectar**. Na primeira vez, o aplicativo pergunta se pode usar servidores gratuitos de outras pessoas.

**3.** Espere aparecer **Conectado** e abra o site.

<a href="docs/start/connect.pt.md"><img src="docs/assets/screenshots/open/connected.webp" alt="A página Abrir sites bloqueados: conectada, com o país e o grande botão redondo"></a>

**[Como conectar, passo a passo →](docs/start/connect.pt.md)**

</td>

<td width="50%" valign="top">

### Encontrar proxies que funcionam

Endereços grátis para testes, scripts e programas.

**1.** Abra **Varredura → Início rápido** e escolha para que precisa, ou digite o endereço de um site para testar.

**2.** Clique em **Encontrar e verificar**. O aplicativo mantém só os proxies que realmente abrem o site.

**3.** Clique em **Copiar** ou configure seu programa com um endereço que troca de proxy sozinho.

<a href="docs/start/find-free-proxies.pt.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="O Início rápido encontrou proxies que funcionam e mostra o botão Copiar"></a>

**[Como encontrar proxies, passo a passo →](docs/start/find-free-proxies.pt.md)**

</td>

</tr>
</table>

## Grátis ou com servidor próprio

O aplicativo é grátis de qualquer jeito. Você escolhe de quem são os servidores e pode mudar de ideia quando quiser.

|  | Servidores grátis de outras pessoas | Uma VPN ou um proxy pago | Seu próprio servidor |
| --- | --- | --- | --- |
| **Preço** | Grátis | O valor cobrado pelo serviço | Aluguel de um servidor pequeno, pago a uma empresa de hospedagem |
| **Velocidade** | Muda a cada vez. O aplicativo escolhe o mais rápido que encontrar | Geralmente estável, depende do serviço | Estável, sem dividir com outras pessoas |
| **Quem vê quais sites você abre** | A pessoa que mantém o servidor | O serviço | A empresa de hospedagem pode ver os endereços e sabe quem paga |
| **Bom para** | Sites, notícias e vídeos. Evite senhas e o banco | Uso diário, um endereço estável, um país à sua escolha | Uso diário, e-mail e trabalho, compartilhar com a família |
| **Como começar** | [Clique em um botão](docs/start/connect.pt.md) | [Paste the line from the seller](docs/start/own-proxy.pt.md) | [Deixe o aplicativo configurar](docs/start/own-server.pt.md) |

## Tudo o que dá para fazer

### VPN no computador

- **[Um botão](docs/start/connect.pt.md).** O aplicativo testa seus servidores, uma forma sem servidor, servidores grátis, proxies grátis verificados e Tor.
- **[País](docs/start/connect.pt.md).** O mais rápido ou outro da lista.
- **[Your own proxy](docs/start/own-proxy.pt.md).** Paste the line from the seller and press **Check and connect**.
- **[Quando um servidor para](docs/start/connect.pt.md),** o aplicativo passa para o próximo que funciona.
- **[O computador inteiro ou só o navegador](docs/start/whole-computer.pt.md).** Você escolhe quais programas usam a VPN.
- **[Quais sites](docs/start/whole-computer.pt.md).** Todos, só os da sua lista ou todos menos eles, como o banco.
- **[Sites que precisam abrir](docs/start/connect.pt.md).** Indique até oito. O aplicativo só conecta por um servidor que abre todos eles.
- **[Ocultar meu endereço](docs/start/connect.pt.md).** O aplicativo deixa de lado as formas que mostram seu endereço aos sites.
- **[Ficar sem internet se a conexão cair](docs/start/whole-computer.pt.md).** Os sites esperam pela VPN em vez de abrir sem ela. Fica desligado até você ativar.
- **[Conectar de novo depois de reiniciar](docs/start/connect.pt.md),** se você estava conectado antes.
- **[Menu ao lado do relógio](docs/start/connect.pt.md).** Mostra o estado e desconecta sem abrir o aplicativo.
- **[Um site sem servidor](docs/start/site-does-not-open.pt.md).** O aplicativo envia o nome do site em partes, e alguns filtros não percebem.
- **[Telegram](docs/start/telegram.pt.md).** As mensagens voltam a funcionar sem servidor e sem cadastro.
- **[DNS criptografado](docs/manual.en.md#open).** A rede não consegue ler nem falsificar os endereços dos sites que você procura.
- **[Outro endereço](docs/manual.en.md#open).** Use outro servidor ou peça um endereço novo para seu modem, proxy móvel ou servidor na nuvem.
- **[Por que um site não abre](docs/start/site-does-not-open.pt.md).** Digite o endereço para saber o motivo em palavras simples e ver um botão que pode ajudar.

### Android

- **[O mesmo botão no celular](docs/start/phone-android.pt.md).** Um aplicativo nosso, sem computador nem cadastro.
- **[Países](docs/start/phone-android.pt.md).** O mais rápido ou o que você escolher.
- **[Quais aplicativos usam a VPN](docs/start/phone-android.pt.md).** Deixe o banco e outros de fora.
- **[Seu servidor](docs/start/phone-android.pt.md).** Cole um link, leia um código ou abra um arquivo.
- **[Um site não abre?](docs/start/phone-android.pt.md)** O celular procura o motivo sozinho.
- **[Compartilhar com alguém próximo](docs/start/without-internet.pt.md).** O aplicativo passa de um celular para outro até sem internet.

É novo e ainda não foi testado em um celular de verdade.

### iPhone, três formas

- **[Sem nada seu](docs/start/phone-iphone.pt.md).** O computador encontra servidores grátis e dá ao celular uma lista que se atualiza sozinha.
- **[Sem aplicativo](docs/start/phone-iphone.pt.md).** O iPhone acessa a internet pelo computador, na mesma rede Wi-Fi.
- **[Com seu link ou servidor](docs/start/phone-iphone.pt.md).** Um aplicativo da App Store lê um código no computador.

Essas formas foram testadas sem um iPhone de verdade.

### Serviços de IA

- **[Teste de verdade](docs/start/ai-services.pt.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral: cada um aceita o seu endereço e o seu país?
- **[Encontrar uma forma e conectar](docs/start/ai-services.pt.md).** Marque os serviços de que precisa. O aplicativo procura um endereço aceito por todos eles.

### Redes que só abrem sites autorizados

- **[Descubra](docs/start/allowed-sites-only.pt.md)** se a sua rede é assim.
- **[Reserve](docs/start/allowed-sites-only.pt.md).** Enquanto a rede ainda está aberta, o aplicativo guarda até 200 servidores ativos para quando não der mais para baixar nada.

Ninguém pode prometer uma saída dessa rede. Depende da operadora e da região e pode mudar de um dia para o outro.

### Para ajudar outras pessoas

- **[Passe o aplicativo sem internet](docs/start/without-internet.pt.md).** Em um pendrive, pelo Wi-Fi ou com códigos na tela.
- **[Links protegidos por senha](docs/start/without-internet.pt.md).** Seus servidores vão juntos em um arquivo protegido.
- **[Conecte um celular](docs/start/phone-iphone.pt.md)** com um código QR.

### Proxies

- **[Listas grátis](docs/start/find-free-proxies.pt.md).** 80 listas públicas já vêm ativadas, e você pode adicionar as suas.
- **[Seus proxies em qualquer formato](docs/start/own-proxy.pt.md).** Cole uma linha, tabela, mensagem do serviço ou link.
- **[Uma VPN por proxies grátis](docs/start/free-proxies-vpn.pt.md).** O aplicativo só conecta se seus sites abrirem pelo proxy.
- **[Testes nos seus sites](docs/start/check-my-list.pt.md).** Faça pedidos de verdade quantas vezes quiser e confira se a resposta é a esperada.
- **[País, velocidade e tempo de resposta](docs/speed-test.md)** de cada proxy.
- **[Anonimato](docs/manual.en.md#check).** Veja se o proxy repassa seu endereço ao site.
- **[Certificados falsos](docs/start/free-proxies-vpn.pt.md).** O aplicativo descarta proxies que trocam o certificado de um site.
- **[Motivos](docs/manual.en.md#check).** Cada falha vem explicada: sem resposta, senha incorreta, recusa do site e outros.
- **[Histórico](docs/manual.en.md#check).** Os testes anteriores ficam salvos para você ver quais proxies duram mais.
- **[Agendamentos](docs/schedule-cli.md).** O aplicativo testa de novo nos horários escolhidos, inclusive em um servidor doméstico.
- **[Contas pagas](docs/provider-adapters.md).** Carregue sua lista do serviço e compare os serviços nos seus próprios sites.
- **[Fácil de usar no roteador de casa](docs/start/find-free-proxies.pt.md).** Se o roteador recusar novas conexões, a busca fica mais lenta e tenta de novo.

### Um endereço para seus programas

- **[Um endereço](docs/start/one-address.pt.md),** `127.0.0.1:8899`, aceita HTTP e SOCKS5 e usa um proxy que funciona em cada conexão.
- **[Troca sozinho](docs/exit-rotation.md)** quando um site recusa, a conexão falha ou passam alguns minutos.
- **[Seus proxies e os pagos](docs/exit-rotation.md)** também entram na lista. Os pagos têm limite diário.
- **[Proxies móveis](docs/exit-rotation.md).** O aplicativo acessa o link do serviço e espera pelo novo endereço.
- **[Manter o mesmo endereço](docs/manual.en.md#gateway).** Um nome de sessão no login mantém o mesmo proxy pelo tempo que você definir.
- **[Grupos](docs/group-ports.md).** Uma porta para um país, outra porta para outra tarefa.
- **[Sua rede doméstica](docs/manual.en.md#gateway).** Outros aparelhos podem usar o endereço com uma senha.

### Exportar

- **[Arquivos](docs/manual.en.md#export).** TXT, CSV, JSON, lista para proxychains, arquivo PAC ou um formato próprio.
- **[Navegadores antidetect](docs/antidetect.md).** AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin e Kameleo.
- **[Clash e sing-box](docs/manual.en.md#export).** Perfis prontos para esses clientes.
- **[Sua faixa IPv6](docs/ipv6-prefix.md).** Um servidor alugado vira um proxy com um novo endereço a cada conexão.

### Automação

- **[API](docs/api.md).** Inicie testes e leia os resultados por HTTP local.
- **[MCP](docs/mcp-status.md).** Um servidor local para agentes de IA. Ele só lê até você permitir mais.
- **[n8n](docs/n8n.md).** Nodes da comunidade `n8n-nodes-proxy-workbench`.
- **[Docker](docs/docker.md).** Testes, API e gateway em um servidor ou NAS.
- **[Linha de comando](docs/guide.md).** Quase tudo também funciona no terminal: `proxy-workbench --help`.

### Conforto e privacidade

- **12 idiomas,** tema escuro e claro.
- **Sem cadastro** e sem estatísticas de uso.
- **[Tudo fica com você](docs/privacy.md).** Links, configurações e resultados ficam em uma pasta no seu computador.
- **[Mudar para outro computador](docs/storage.md#move-to-another-computer).** Leve uma cópia dessa pasta.

### For experienced people

- **[Seu servidor ou proxy](docs/start/i-have-a-key.pt.md).** Links e assinaturas: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard e AmneziaWG.
- **[Configurar um servidor novo de uma vez](docs/start/own-server.pt.md).** Alugue um com Debian ou Ubuntu. O aplicativo mostra cada mudança e faz a configuração.
- **[Compartilhe sua internet](docs/start/help-relatives.pt.md).** Alguém próximo acessa a internet pelo seu computador, com um limite diário que você define.
- **[Seu próprio servidor de entrada](docs/start/own-entry-server.pt.md).** São sete passos. O endereço é testado antes de você pagar mais.
- **[Tor](docs/start/connect.pt.md).** Precisa do Tor Browser no computador. Tem pontes para redes que bloqueiam o Tor.
- **[Cloudflare WARP](docs/start/connect.pt.md).** O aplicativo consegue um link grátis para você depois que aceitar os termos da Cloudflare.
- **[Psiphon](docs/manual.en.md#open).** Use o programa Psiphon que já tem como mais uma opção.
- **[Quando nada mais conecta](docs/manual.en.md#open).** Um túnel por DNS ou um servidor para chamadas (TURN), para quem já tem experiência.
- **[Ajude desconhecidos a acessar o Tor](docs/manual.en.md#open).** Seu computador encaminha tráfego criptografado nos horários que você escolher.
- **[Conte o que funciona com sua operadora](docs/manual.en.md#open).** Um texto sem dados pessoais que você lê antes de publicar.

You do not need any of this to begin. Try the one button first.

## Guias para o que você precisa

Não sabe por onde começar? [Quatro perguntas levam à página certa](docs/start/choose.pt.md).

- **Open sites:** [on this computer](docs/start/connect.pt.md) · [on Android](docs/start/phone-android.pt.md) · [on an iPhone](docs/start/phone-iphone.pt.md) · [through my own proxy](docs/start/own-proxy.pt.md) · [AI services](docs/start/ai-services.pt.md) · [Telegram](docs/start/telegram.pt.md) · [for the whole computer](docs/start/whole-computer.pt.md)
- **Proxies:** [encontrar grátis](docs/start/find-free-proxies.pt.md) · [conectar por eles](docs/start/free-proxies-vpn.pt.md) · [testar uma lista](docs/start/check-my-list.pt.md) · [um endereço para um programa](docs/start/one-address.pt.md) · [scripts, agentes de IA, n8n](docs/start/api-mcp-n8n.pt.md)
- **Give the app to somebody:** [without internet](docs/start/without-internet.pt.md)
- **Problemas:** [não funciona](docs/start/it-does-not-work.pt.md) · [um site não abre](docs/start/site-does-not-open.pt.md) · [só alguns sites abrem](docs/start/allowed-sites-only.pt.md)
- **For experienced people:** [your own server](docs/start/i-have-a-key.pt.md) · [a new server](docs/start/own-server.pt.md) · [your own entry server](docs/start/own-entry-server.pt.md) · [share your internet](docs/start/help-relatives.pt.md)

[Guia do usuário](docs/manual.en.md) · [Todos os documentos](docs/README.md) · [Site](https://davidvoitenko.github.io/proxy-workbench/)

## O que você precisa saber antes de começar

- Nenhuma forma funciona em todas as redes. O aplicativo tenta várias e, às vezes, nenhuma resolve.
- O projeto não tem servidores próprios nem vende nada. Servidores e proxies grátis são de desconhecidos: não digite senhas nem acesse seu banco por eles.
- Uma VPN oculta seu endereço dos sites, mas não de quem mantém o servidor.
- Um teste aprovado vale para aquele site naquele momento.
- As leis sobre VPNs e sites bloqueados variam de país para país. Informe-se sobre as regras do lugar onde você mora.
- A VPN foi testada com um núcleo de verdade, um servidor Ubuntu de verdade e a rede Tor real. Ainda não foi testada em uma rede com bloqueio real nem em um celular de verdade. [O que foi testado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Privacidade

Sem cadastro, análise de uso nem relatórios automáticos de falhas. Seus links e resultados ficam no computador.<br>
Os sites, servidores e proxies usados por você veem suas solicitações. [O que fica guardado e onde](docs/privacy.md)

## Para desenvolvedores

Python 3.11 ou mais novo, interface web local e aplicativo nativo para Android. [Como o código está organizado e é testado](CONTRIBUTING.pt.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Planos](docs/next.pt.md) · [Histórico de mudanças](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## Como ajudar

Conte o que funciona no seu país e o que não funciona: [Discussões](https://github.com/DavidVoitenko/proxy-workbench/discussions), em qualquer idioma. Quer programar? Pegue uma [boa primeira tarefa](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue); cada uma informa os arquivos e como conferir o resultado. As instruções estão em [CONTRIBUTING.md](CONTRIBUTING.pt.md).

Obrigado a todos que ajudaram:

[![Contribuidores](https://contrib.rocks/image?repo=DavidVoitenko/proxy-workbench)](https://github.com/DavidVoitenko/proxy-workbench/graphs/contributors)

## Licença

[MIT](LICENSE). O aplicativo para Android tem licença própria, [GPL-3.0](native/android-vpn/LICENSE).
