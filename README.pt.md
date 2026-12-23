<!-- Generated. Edit packaging/readme/pt.yml and run python packaging/readme/build.py -->

<div align="center">

<picture><source media="(prefers-color-scheme: dark)" srcset="docs/assets/hero-dark.webp"><img src="docs/assets/hero-light.webp" alt="Um portão aberto com um caminho iluminado até um globo brilhante, um notebook e um celular com um grande botão redondo de ligar" width="100%"></picture>

# Proxy Workbench

**VPN grátis e proxies grátis em um só aplicativo. Um botão, sem cadastro.**

Pressione **Conectar**: o aplicativo procura uma forma de abrir sites bloqueados e se conecta sozinho.

<a href="#download"><img src="docs/assets/readme/download.pt.svg" alt="Baixar" height="56"></a>

Windows · macOS · Linux · Android · iPhone com um aplicativo da App Store

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=vers%C3%A3o&amp;color=0f9d6b" alt="versão" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=downloads&amp;color=0f9d6b" alt="downloads" height="20"></a> <a href="LICENSE"><img src="https://img.shields.io/static/v1?label=licen%C3%A7a&amp;message=MIT&amp;color=0f9d6b" alt="licença" height="20"></a>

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

[O que fazer quando o sistema mostra um aviso, passo a passo](docs/download-warnings.md#if-your-system-warns-about-a-download). Qual é o seu Mac? O menu Apple, em **Sobre Este Mac**, mostra o chip ou o processador. Vai atualizar? Primeiro, [salve uma cópia dos seus dados](docs/storage.md#move-to-another-computer): feche o aplicativo e copie toda a pasta de dados. A cópia integrada não inclui seus links de VPN, servidores próprios nem proxies salvos.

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

O GitHub não abre para alguém? [Passe o aplicativo sem internet](docs/start/without-internet.pt.md).

<p align="center"><a href="docs/start/connect.pt.md"><img src="docs/assets/screenshots/open/connected.webp" alt="A página Internet: conectada, com o país e o grande botão redondo" width="76%"></a> <a href="docs/start/phone-android.pt.md"><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN no celular: conectado, com o país e a velocidade" width="21%"></a></p>

<table>
<tr>

<td width="50%" valign="top">

### Abrir sites bloqueados

Uma VPN grátis para o computador e o celular.

**1.** Abra o aplicativo e escolha **Internet**.

**2.** Clique em **Conectar**. Na primeira vez, o aplicativo pergunta se pode usar servidores gratuitos de outras pessoas.

**3.** Espere aparecer **Você está conectado** ou **Ativado, sem servidor** e abra o site.

**[Como conectar, passo a passo →](docs/start/connect.pt.md)**

</td>

<td width="50%" valign="top">

### Encontrar proxies que funcionam

Endereços grátis para testes, scripts e programas.

**1.** Escolha **Teste** e digite um site que você pode verificar ou deixe o campo vazio.

**2.** Clique em **Procurar**. O aplicativo mantém só os proxies que realmente abrem o site.

**3.** Clique em **Copiar** ou configure seu programa com um endereço que troca de proxy sozinho.

**[Como encontrar proxies, passo a passo →](docs/start/find-free-proxies.pt.md)**

</td>

</tr>
</table>

## Grátis ou com seu próprio proxy ou servidor

O aplicativo é grátis de qualquer jeito. Comece com um botão. Se quiser um endereço fixo, use um proxy que você comprou. Comprou uma VPN? Então use o aplicativo dela.

|  | Servidores grátis de outras pessoas | Seu próprio proxy | Seu próprio servidor, para quem tem experiência |
| --- | --- | --- | --- |
| **Preço** | Grátis | O valor cobrado pelo serviço | Aluguel de um servidor pequeno, pago a uma empresa de hospedagem |
| **Velocidade** | Muda a cada vez. O aplicativo escolhe o mais rápido que encontrar | Geralmente estável, depende do serviço | Estável, sem dividir com outras pessoas |
| **Quem vê quais sites você abre** | Um desconhecido que mantém o servidor. Com um proxy grátis ou sem servidor, seu provedor de internet também | O vendedor e seu provedor de internet | A empresa de hospedagem pode ver os endereços e sabe quem paga |
| **Bom para** | Sites, notícias e vídeos. Evite senhas e o banco | Uso diário, um endereço estável, um país à sua escolha | Uso diário, e-mail e trabalho, compartilhar com a família |
| **Como começar** | [Clique em um botão](docs/start/connect.pt.md) | [Cole a linha enviada pelo vendedor](docs/start/own-proxy.pt.md) | [Deixe o aplicativo configurar](docs/start/own-server.pt.md) |

## Tudo o que dá para fazer

| O que dá para fazer | No computador | Em um celular Android |
| --- | --- | --- |
| Abrir sites bloqueados com um botão | ✓ | ✓ |
| Escolher o país | ✓ | ✓ |
| Conectar usando seu próprio proxy | ✓ | ✓ |
| Deixar o banco fora da VPN | ✓ | ✓ |
| Descobrir por que um site não abre | ✓ | ✓ |
| Encontrar uma forma aceita pelos serviços de IA | ✓ |  |
| Fazer o Telegram funcionar de novo sem servidor | ✓ |  |
| Guardar servidores de reserva para redes que só abrem sites autorizados | ✓ | ✓ |
| Encontrar proxies grátis e testá-los nos seus sites | ✓ |  |
| Um endereço para programas, com proxies que mudam por trás dele | ✓ |  |
| Passar o aplicativo sem internet | ✓ | ✓ |
| Conectar de novo depois de reiniciar | ✓ | ✓ |
| Atualizar sozinho | ✓ | ✓ |
| API, MCP, n8n e Docker | ✓ |  |

O aplicativo ajudou você? Dê uma estrela no alto desta página: assim outras pessoas também vão encontrá-lo.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="docs/assets/readme/star.svg" alt="Star" height="44"></a>

No GitHub account? Send somebody the [link to the website](https://davidvoitenko.github.io/proxy-workbench/).

### VPN no computador

- **[Um botão](docs/start/connect.pt.md).** O aplicativo procura uma forma: sem servidor, por servidores grátis ou por proxies grátis verificados.
- **[País](docs/start/connect.pt.md).** O mais rápido ou outro da lista.
- **[Seu próprio proxy](docs/start/own-proxy.pt.md).** Cole a linha enviada pelo vendedor e clique em **Verificar e conectar**.
- **[Quando um servidor para](docs/start/connect.pt.md),** o aplicativo passa para o próximo que funciona. Se você permitiu servidores grátis, pode ser um deles.
- **[O computador inteiro ou o navegador](docs/start/whole-computer.pt.md).** Uma opção inclui todos os programas. Sem ela, a VPN atende ao navegador e à maioria dos programas.
- **[Quais sites](docs/start/whole-computer.pt.md).** Todos, só os da sua lista ou todos menos eles, como o banco.
- **[Sites que precisam abrir](docs/start/connect.pt.md).** Informe até oito, e o aplicativo só conecta por uma forma que abra todos eles.
- **[Sempre ocultar meu endereço](docs/start/connect.pt.md).** O aplicativo deixa de lado as formas sem servidor. Sem **Todo o computador**, chamadas feitas pelo navegador e alguns programas ainda podem passar por fora da VPN.
- **[Ficar sem conexão se ela cair](docs/start/whole-computer.pt.md).** Vem desligado. Os sites no navegador esperam pela VPN em vez de abrir sem ela. Para todos os programas, ative também **Computador inteiro**.
- **[Conecta de novo depois de reiniciar](docs/start/connect.pt.md)** se você marcar **Conectar quando o computador iniciar**. Com **Computador inteiro** ativado, clique em **Conectar** você mesmo: o sistema pede autorização toda vez.
- **[Menu ao lado do relógio](docs/start/connect.pt.md)** no Mac. No Windows, primeiro ative **Modo avançado**, depois **Como funciona → Camada em segundo plano → Mostrar ícone na bandeja do sistema** e clique em **Aplicar**.
- **[Um site sem servidor](docs/start/site-does-not-open.pt.md).** O aplicativo envia o nome do site em partes, e alguns filtros não percebem.
- **[Telegram](docs/start/telegram.pt.md).** As mensagens voltam a funcionar sem servidor e sem cadastro.
- **[DNS criptografado](docs/manual.en.md#open).** O aplicativo pede os endereços dos sites por um canal protegido. Se ninguém responder por ele, pergunta à sua rede como antes.
- **[Outro endereço](docs/manual.en.md#open).** Use outro servidor ou peça um endereço novo para seu modem, proxy móvel ou servidor na nuvem.
- **[Por que um site não abre](docs/start/site-does-not-open.pt.md).** Digite o endereço para saber o motivo em palavras simples e ver um botão que pode ajudar.

### Android

- **[O mesmo botão no celular](docs/start/phone-android.pt.md).** Um aplicativo nosso, sem computador nem cadastro.
- **[Países](docs/start/phone-android.pt.md).** O mais rápido ou o que você escolher.
- **[Quais aplicativos usam a VPN](docs/start/phone-android.pt.md).** Deixe o banco e outros de fora.
- **[Seu próprio proxy](docs/start/phone-android.pt.md).** Cole a linha enviada pelo vendedor ou leia um código.
- **[Um site não abre?](docs/start/phone-android.pt.md)** O celular procura o motivo sozinho.
- **[Compartilhar com alguém próximo](docs/start/without-internet.pt.md).** O aplicativo passa de um celular para outro até sem internet.

O aplicativo Android foi testado em um emulador com Android 10 e 14 e conectou em um celular de verdade. Ainda não foi testado em uma rede com bloqueios reais.

<p><img src="docs/assets/screenshots/open/android-on.webp" alt="Workbench VPN no celular: conectado, com o país e a velocidade" width="30%"> <img src="docs/assets/screenshots/open/android-countries.webp" alt="Workbench VPN: a página Países, com barras que mostram a velocidade de resposta de cada um" width="30%"> <img src="docs/assets/screenshots/open/android-own-proxy.webp" alt="Workbench VPN: a página Meu proxy com o botão Verificar e conectar" width="30%"></p>

### iPhone, três formas

- **[Sem nada seu](docs/start/phone-iphone.pt.md).** O computador encontra servidores grátis e dá ao celular uma lista que se atualiza sozinha.
- **[Sem aplicativo](docs/start/phone-iphone.pt.md).** O iPhone acessa a internet pelo computador, na mesma rede Wi-Fi.
- **[Com seu próprio proxy](docs/start/phone-iphone.pt.md).** Depois de ler um código no computador, o celular funciona sem ele.

Essas formas foram testadas sem um iPhone de verdade.

### Serviços de IA

- **[Teste de verdade](docs/start/ai-services.pt.md).** ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral: cada um aceita o seu endereço e o seu país?
- **[Encontrar uma forma e conectar](docs/start/ai-services.pt.md).** Marque os serviços de que precisa. O aplicativo procura um endereço aceito por todos eles.

### Redes que só abrem sites autorizados

- **[Um teste](docs/start/allowed-sites-only.pt.md).** Descubra se sua rede é uma delas. Por enquanto, o aplicativo conhece os sites autorizados de apenas um país. O guia explica como testar manualmente.
- **[Reserve](docs/start/allowed-sites-only.pt.md).** Enquanto a rede ainda está aberta, o aplicativo guarda até 200 servidores ativos para quando não der mais para baixar nada.

Ninguém pode prometer uma saída dessa rede. Depende da operadora e da região e pode mudar de um dia para o outro.

### Para ajudar outras pessoas

- **[Passe o aplicativo sem internet](docs/start/without-internet.pt.md).** Em um pendrive, pelo Wi-Fi ou com códigos na tela.
- **[Protegidos por senha](docs/start/without-internet.pt.md).** Servidores que funcionam podem ir junto em um arquivo protegido.
- **[Conecte um celular](docs/start/phone-iphone.pt.md)** com um código QR.

### Proxies

- **[Listas grátis](docs/start/find-free-proxies.pt.md).** 112 listas públicas já vêm ativadas, e você pode adicionar as suas.
- **[Seus proxies em qualquer formato](docs/start/own-proxy.pt.md).** Cole uma linha, tabela, mensagem do serviço ou link.
- **[Uma VPN por proxies grátis](docs/start/free-proxies-vpn.pt.md).** O aplicativo só conecta se seus sites abrirem pelo proxy.
- **[Testes nos seus sites](docs/start/check-my-list.pt.md).** Faça pedidos de verdade quantas vezes quiser e confira se a resposta é a esperada.
- **[País, velocidade e tempo de resposta](docs/speed-test.md)** de cada proxy.
- **[Anonimato](docs/manual.en.md#check).** Veja se o proxy repassa seu endereço ao site.
- **[Certificados falsos](docs/start/free-proxies-vpn.pt.md).** O aplicativo descarta um proxy quando detecta que ele trocou o certificado de um site verificado.
- **[Motivos](docs/manual.en.md#check).** Cada falha vem explicada: sem resposta, senha incorreta, recusa do site e outros.
- **[Histórico](docs/manual.en.md#check).** Os testes anteriores ficam salvos para você ver quais proxies duram mais.
- **[Agendamentos](docs/schedule-cli.md).** O aplicativo testa de novo nos horários escolhidos, inclusive em um servidor doméstico.
- **[Contas pagas](docs/provider-adapters.md).** Carregue sua lista do serviço e compare os serviços nos seus próprios sites.
- **[Fácil de usar no roteador de casa](docs/start/find-free-proxies.pt.md).** Se o roteador recusar novas conexões, a busca fica mais lenta e tenta de novo.

<a href="docs/start/find-free-proxies.pt.md"><img src="docs/assets/screenshots/open/quick-start-found.webp" alt="O aplicativo encontrou proxies que funcionam e mostra o botão Copiar" width="100%"></a>

### Um endereço para seus programas

- **[Um endereço](docs/start/one-address.pt.md),** `127.0.0.1:8899`, com login e senha, aceita HTTP e SOCKS5 e coloca um proxy que funciona atrás de cada conexão.
- **[Troca sozinho](docs/exit-rotation.md)** quando a conexão falha ou a cada poucos minutos, se você ativar essa opção. Quando um site https:// recusar, pressione **Mudar agora** ou deixe o seu script pedir a troca.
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
- **[GitHub Action](docs/github-action.md).** Tests a list of proxies, or your own proxy server, in a repository and makes a badge with real numbers.
- **[Extensão para navegador](docs/browser-extension.md)** no Chrome e no Firefox. Também há arquivos prontos para [Home Assistant](docs/home-assistant.md), [Grafana](docs/group-metrics.md) e [Crawlee](docs/crawlee.md).
- **[Linha de comando](docs/guide.md).** Quase tudo também funciona no terminal: `proxy-workbench --help` no pacote Python ou `proxy-workbench-cli --help` no instalador para Windows.

### Conforto e privacidade

- **12 idiomas,** tema escuro e claro.
- **[O aplicativo se atualiza sozinho](docs/auto-update.md)** pelo GitHub e verifica o arquivo antes. No Mac, você faz a última etapa; no Android, talvez seja preciso confirmar. Você pode desativar isso.
- **Sem cadastro** e sem estatísticas de uso.
- **[Seus links e resultados ficam no computador](docs/privacy.md),** em uma pasta junto com as configurações.
- **[Mudar para outro computador](docs/start/new-computer.pt.md).** Feche o aplicativo e copie toda a pasta de dados. A cópia integrada não inclui seus links de VPN, servidores próprios nem proxies salvos.

### Para quem entende do assunto

- **[Conecte seu próprio servidor](docs/start/i-have-a-key.pt.md).** Links e assinaturas: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard e AmneziaWG.
- **[Configurar um servidor novo de uma vez](docs/start/own-server.pt.md).** Alugue um com Debian ou Ubuntu. O aplicativo mostra cada mudança e faz a configuração.
- **[Compartilhe sua internet](docs/start/help-relatives.pt.md).** Alguém próximo acessa a internet pelo seu computador, com um limite diário que você define.
- **[Seu próprio servidor de entrada](docs/start/own-entry-server.pt.md).** São sete passos. O endereço é testado antes de você pagar mais.
- **[Tor](docs/start/connect.pt.md).** Precisa do Tor Browser no computador. Tem pontes para redes que bloqueiam o Tor.
- **[Cloudflare WARP](docs/start/connect.pt.md).** O aplicativo consegue um link grátis para você depois que aceitar os termos da Cloudflare.
- **[Psiphon](docs/manual.en.md#open).** Funciona com o cliente de linha de comando do Psiphon e o arquivo de configurações, que você precisa trazer.
- **[Quando nada mais funciona](docs/manual.en.md#open).** Um túnel por DNS ou um servidor para chamadas (TURN).
- **[Ajude desconhecidos a acessar o Tor](docs/manual.en.md#open).** Seu computador encaminha tráfego criptografado nos horários que você escolher.
- **[Conte o que funciona com sua operadora](docs/manual.en.md#open).** Um texto sem dados pessoais que você lê antes de publicar.

Você não precisa de nada disso para começar. Experimente primeiro o botão.

<a id="where-it-works"></a>

## Where it works

There is no table yet. It appears when at least five people have written about the same kind of network in one country.

**[Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml)**: four choices, two minutes. What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

## Guias para o que você precisa

Não sabe por onde começar? [Quatro perguntas levam à página certa](docs/start/choose.pt.md).

- **Abrir sites:** [neste computador](docs/start/connect.pt.md) · [no Android](docs/start/phone-android.pt.md) · [no iPhone](docs/start/phone-iphone.pt.md) · [com meu próprio proxy](docs/start/own-proxy.pt.md) · [serviços de IA](docs/start/ai-services.pt.md) · [Telegram](docs/start/telegram.pt.md) · [no computador inteiro](docs/start/whole-computer.pt.md)
- **Proxies:** [encontrar grátis](docs/start/find-free-proxies.pt.md) · [conectar por eles](docs/start/free-proxies-vpn.pt.md) · [testar uma lista](docs/start/check-my-list.pt.md) · [um endereço para um programa](docs/start/one-address.pt.md) · [scripts, agentes de IA, n8n](docs/start/api-mcp-n8n.pt.md)
- **Passe o aplicativo para alguém:** [sem internet](docs/start/without-internet.pt.md)
- **Problemas:** [não funciona](docs/start/it-does-not-work.pt.md) · [um site não abre](docs/start/site-does-not-open.pt.md) · [só alguns sites abrem](docs/start/allowed-sites-only.pt.md) · [mudar para um computador novo](docs/start/new-computer.pt.md) · [remover o aplicativo](docs/start/remove-the-app.pt.md)
- **Para quem entende do assunto:** [seu próprio servidor](docs/start/i-have-a-key.pt.md) · [um servidor novo](docs/start/own-server.pt.md) · [seu próprio servidor de entrada](docs/start/own-entry-server.pt.md) · [compartilhe sua internet](docs/start/help-relatives.pt.md)

[Guia do usuário](docs/manual.en.md) · [Todos os documentos](https://davidvoitenko.github.io/proxy-workbench/guides.pt.html) · [Site](https://davidvoitenko.github.io/proxy-workbench/)

## O que você precisa saber antes de começar

- Nenhuma forma funciona em todas as redes. O aplicativo tenta várias e, às vezes, nenhuma resolve.
- O projeto não tem servidores próprios nem vende nada. Servidores e proxies grátis são de desconhecidos: não digite senhas nem acesse seu banco por eles.
- Uma VPN oculta seu endereço dos sites, mas não de quem mantém o servidor.
- Um teste aprovado vale para aquele site naquele momento.
- As leis sobre VPNs e sites bloqueados variam de país para país. Informe-se sobre as regras do lugar onde você mora.
- O aplicativo Android foi testado em um emulador com Android 10 e 14 e conectou em um celular de verdade. Ainda não foi testado em uma rede com bloqueios reais.
- A VPN no computador foi testada com um núcleo real, um servidor Ubuntu real e a rede Tor, mas ainda não foi testada em uma rede com bloqueios reais. [O que foi testado](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

## Privacidade

Sem cadastro, análise de uso nem relatórios automáticos de falhas. Seus links e resultados ficam no computador.<br>
Os sites, servidores e proxies usados por você veem suas solicitações. [O que fica guardado e onde](docs/privacy.md)

## Para desenvolvedores

Python 3.11 ou mais novo, interface web local e aplicativo nativo para Android. [Como o código está organizado e é testado](CONTRIBUTING.pt.md) · [API](docs/api.md) · [MCP](docs/mcp-status.md) · [Planos](docs/next.pt.md) · [Histórico de mudanças](CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

<a id="help"></a>

## Help in 5 minutes

What you post on GitHub is public and shows your GitHub name. If that can harm you, do not post: everything in the app works without it.

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.
- **Without a GitHub account.** Send the [link to the website](https://davidvoitenko.github.io/proxy-workbench/) to somebody who needs it. Votes and answers on GitHub need an account, the app does not.

Conte o que funciona no seu país e o que não funciona: [Discussões](https://github.com/DavidVoitenko/proxy-workbench/discussions), em qualquer idioma. Quer programar? Pegue uma [boa primeira tarefa](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue); cada uma informa os arquivos e como conferir o resultado. As instruções estão em [CONTRIBUTING.md](CONTRIBUTING.pt.md).

Obrigado a todos que ajudaram:

<a href="https://github.com/olaf6630"><img src="https://avatars.githubusercontent.com/u/218727472?s=96&amp;v=4" alt="olaf6630" title="olaf6630" width="48" height="48"></a>
<a href="https://github.com/MuhammadArsalanSiddique"><img src="https://avatars.githubusercontent.com/u/354846928?s=96&amp;v=4" alt="MuhammadArsalanSiddique" title="MuhammadArsalanSiddique" width="48" height="48"></a>
<a href="https://github.com/offline20"><img src="https://avatars.githubusercontent.com/u/125842988?s=96&amp;v=4" alt="offline20" title="offline20" width="48" height="48"></a>
<a href="https://github.com/nextammy"><img src="https://avatars.githubusercontent.com/u/211279635?s=96&amp;v=4" alt="nextammy" title="nextammy" width="48" height="48"></a>
<a href="https://github.com/Thejas10042001"><img src="https://avatars.githubusercontent.com/u/124007430?s=96&amp;v=4" alt="Thejas10042001" title="Thejas10042001" width="48" height="48"></a>
<a href="https://github.com/sapeyasapeya-create"><img src="https://avatars.githubusercontent.com/u/369740036?s=96&amp;v=4" alt="sapeyasapeya-create" title="sapeyasapeya-create" width="48" height="48"></a>
<a href="https://github.com/Ayuush2444"><img src="https://avatars.githubusercontent.com/u/100771119?s=96&amp;v=4" alt="Ayuush2444" title="Ayuush2444" width="48" height="48"></a>
<a href="https://github.com/m7wr"><img src="https://avatars.githubusercontent.com/u/191619217?s=96&amp;v=4" alt="m7wr" title="m7wr" width="48" height="48"></a>
<a href="https://github.com/gravion-ux"><img src="https://avatars.githubusercontent.com/u/257365443?s=96&amp;v=4" alt="gravion-ux" title="gravion-ux" width="48" height="48"></a>
<a href="https://github.com/epangar"><img src="https://avatars.githubusercontent.com/u/27685802?s=96&amp;v=4" alt="epangar" title="epangar" width="48" height="48"></a>
<a href="https://github.com/techkayacodes"><img src="https://avatars.githubusercontent.com/u/74741855?s=96&amp;v=4" alt="techkayacodes" title="techkayacodes" width="48" height="48"></a>
<a href="https://github.com/Preethikka12"><img src="https://avatars.githubusercontent.com/u/228422776?s=96&amp;v=4" alt="Preethikka12" title="Preethikka12" width="48" height="48"></a>
<a href="https://github.com/sapeya-dev"><img src="https://avatars.githubusercontent.com/u/371130022?s=96&amp;v=4" alt="sapeya-dev" title="sapeya-dev" width="48" height="48"></a>
<a href="https://github.com/vishwajeetbedse"><img src="https://avatars.githubusercontent.com/u/224478983?s=96&amp;v=4" alt="vishwajeetbedse" title="vishwajeetbedse" width="48" height="48"></a>
<a href="https://github.com/wilsonccccc"><img src="https://avatars.githubusercontent.com/u/6146503?s=96&amp;v=4" alt="wilsonccccc" title="wilsonccccc" width="48" height="48"></a>
<a href="https://github.com/dantebo3010"><img src="https://avatars.githubusercontent.com/u/307646199?s=96&amp;v=4" alt="dantebo3010" title="dantebo3010" width="48" height="48"></a>
<a href="https://github.com/ds0008"><img src="https://avatars.githubusercontent.com/u/174370393?s=96&amp;v=4" alt="ds0008" title="ds0008" width="48" height="48"></a>
<a href="https://github.com/Pushkar-33"><img src="https://avatars.githubusercontent.com/u/311401442?s=96&amp;v=4" alt="Pushkar-33" title="Pushkar-33" width="48" height="48"></a>

## Licença

[MIT](LICENSE). O aplicativo para Android tem licença própria, [GPL-3.0](native/android-vpn/LICENSE).
