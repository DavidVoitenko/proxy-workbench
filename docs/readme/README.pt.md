<!-- Generated. Edit packaging/readme/pt.yml and run python packaging/readme/build.py -->

<div align="center">

<sub><a href="../../README.md">English</a> · <a href="README.ru.md">Русский</a> · <a href="README.uk.md">Українська</a> · <a href="README.pl.md">Polski</a> · <a href="README.de.md">Deutsch</a> · <a href="README.fr.md">Français</a> · <a href="README.es.md">Español</a> · <b>Português</b> · <a href="README.it.md">Italiano</a> · <a href="README.tr.md">Türkçe</a> · <a href="README.ja.md">日本語</a> · <a href="README.zh-CN.md">简体中文</a></sub>

<img src="../assets/icon.png" alt="" width="88">

# Proxy Workbench

### VPN grátis e proxies grátis em um só aplicativo.<br>Um botão, sem cadastro.

VPN: one button looks for a live server and connects when pages open through it.

Proxies: the app knows 112 public lists and keeps only the proxies that answer now.

Windows, macOS, Linux and Android. An iPhone connects through a computer.

<a href="#download"><img src="https://img.shields.io/github/v/release/DavidVoitenko/proxy-workbench?label=vers%C3%A3o&amp;color=0f9d6b" alt="versão" height="20"></a> <a href="#download"><img src="https://img.shields.io/github/downloads/DavidVoitenko/proxy-workbench/total?label=downloads&amp;color=0f9d6b" alt="downloads" height="20"></a> <a href="#license"><img src="https://img.shields.io/static/v1?label=licen%C3%A7a&amp;message=MIT%20%C2%B7%20GPL-3.0&amp;color=0f9d6b" alt="licença" height="20"></a>

<a href="https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/connected-dark.pt.webp"><img src="../assets/screenshots/readme/connected-light.pt.webp" alt="A página Internet: conectada, com o país e o grande botão redondo" width="410"></picture></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pt.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/quick-start-found-dark.pt.webp"><img src="../assets/screenshots/readme/quick-start-found-light.pt.webp" alt="O aplicativo encontrou proxies que funcionam e mostra o botão Copiar" width="410"></picture></a>

<sub>The app with example data.</sub>

<a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk"><img src="../assets/buttons/android.svg" height="44" alt="Download for Android"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe"><img src="../assets/buttons/windows.svg" height="44" alt="Download for Windows"></a> <a href="#download"><img src="../assets/buttons/mac.svg" height="44" alt="Choose the file for a Mac"></a> <a href="https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage"><img src="../assets/buttons/linux.svg" height="44" alt="Download for Linux"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pt.html"><img src="../assets/buttons/iphone.svg" height="44" alt="Connect an iPhone, step by step"></a>

<sub>The files have no publisher signature yet: [how to check and open them](#check-the-file).</sub>

[Try it in the browser](https://davidvoitenko.github.io/proxy-workbench/demo.html?lang=pt) · [Is it safe?](#know) · [Everything it can do](#everything) · [Guides](#guides)

</div>

> Why free? The servers belong to other people, the project has none of its own. Do not type passwords or open your bank through them.

<a id="free-vpn"></a>

## Free VPN

1. Abra o aplicativo e escolha **Internet**.
2. Clique em **Conectar**. Na primeira vez, o aplicativo pergunta se pode usar servidores gratuitos de outras pessoas.
3. Espere aparecer **Você está conectado** ou **Ativado, sem servidor** e abra o site.

[Como conectar, passo a passo](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html)

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html"><img src="../assets/screenshots/readme/android-on.webp" alt="Workbench VPN no celular: conectado, com o país e a velocidade" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html"><img src="../assets/screenshots/readme/android-countries.webp" alt="Workbench VPN: a página Países, com barras que mostram a velocidade de resposta de cada um" width="31%"></a> <a href="https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html"><img src="../assets/screenshots/readme/android-own-proxy.webp" alt="Workbench VPN: a página Meu proxy com o botão Verificar e conectar" width="31%"></a><br><sub>The same button on an Android phone.</sub></p>

<a id="free-proxies"></a>

## Free proxies

1. Escolha **Teste** e digite um site que você pode verificar ou deixe o campo vazio.
2. Clique em **Procurar**. O aplicativo mantém só os proxies que realmente abrem o site.
3. Clique em **Copiar** ou configure seu programa com um endereço que troca de proxy sozinho.

20 working proxies were found in 4 to 5 seconds, version 3.3.3 took 10 to 31 (our measurement on a home connection).

On an Android phone: **More → Free proxies → Find proxies**.

[Como encontrar proxies, passo a passo](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pt.html)

<a id="know"></a>

## O que você precisa saber antes de começar

| You use | Quem vê quais sites você abre | Bom para |
| --- | --- | --- |
| **Servidores grátis de outras pessoas**<br><sub>Grátis</sub> | Um desconhecido que mantém o servidor. Com um proxy grátis ou sem servidor, seu provedor de internet também | Sites, notícias e vídeos. Evite senhas e o banco<br>**Never:** passwords and the bank |
| **Seu próprio proxy**<br><sub>O valor cobrado pelo serviço</sub> | O vendedor e seu provedor de internet | Uso diário, um endereço estável, um país à sua escolha<br>**Never:** passwords without HTTPS |
| **Seu próprio servidor, para quem tem experiência**<br><sub>Aluguel de um servidor pequeno, pago a uma empresa de hospedagem</sub> | A empresa de hospedagem pode ver os endereços e sabe quem paga | Uso diário, e-mail e trabalho, compartilhar com a família<br>**Never:** giving its link to strangers |

Your address is not always hidden. If the screen says **On, without a server**, sites see your real one. [Always hide my address](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html) rules that out. [Who sees what, in full](https://davidvoitenko.github.io/proxy-workbench/start/is-it-safe.html)<sup>EN</sup>

<details>
<summary><b>What else to know</b></summary>

- Nenhuma forma funciona em todas as redes. O aplicativo tenta várias e, às vezes, nenhuma resolve.
- When everything but a few sites is closed for you, nobody gets out, and neither does this app.
- The owner of a free server or proxy can read and change pages without HTTPS.
- As leis sobre VPNs e sites bloqueados variam de país para país. Informe-se sobre as regras do lugar onde você mora.

Sem cadastro, análise de uso nem relatórios automáticos de falhas. Seus links e resultados ficam no computador. Os sites, servidores e proxies usados por você veem suas solicitações. [O que fica guardado e onde](../privacy.md)<sup>EN</sup>

</details>

<details>
<summary><b>How to check us</b></summary>

- GitHub builds the files from this code and signs a record of it: `gh attestation verify FILE --repo DavidVoitenko/proxy-workbench`.
- More than 18 000 automated tests run on Windows, macOS and Linux. [See the runs](https://github.com/DavidVoitenko/proxy-workbench/actions/workflows/ci.yml)
- Found a weakness? Tell us [privately](https://github.com/DavidVoitenko/proxy-workbench/security/advisories/new), not in a public issue.

Inside is [Mihomo v1.19.35](https://github.com/MetaCubeX/mihomo), the open-source program that carries the VPN. An installation with pip, or Docker, downloads it at the first connection, about 20 MB.

</details>

<a id="download"></a>

## Baixar 4.0.0

<a id="check-the-file"></a>

<details>
<summary>O Windows ou o macOS avisou sobre o arquivo? Veja como conferir e abrir</summary>

As versões 4.0.0 para Mac e Windows não têm assinatura do editor, então o sistema mostra um aviso. Primeiro, confira se ninguém trocou o arquivo: o SHA-256, uma sequência de 64 caracteres, precisa ser igual ao da linha em [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS). **Não abra o arquivo** se a soma de verificação não estiver lá ou for diferente. Uma soma de verificação igual não confirma a identidade do editor.

Coloque o nome do arquivo no lugar de `FILE`:

Windows · `(Get-FileHash -Algorithm SHA256 -LiteralPath 'FILE').Hash`<br>
macOS · `shasum -a 256 'FILE'`<br>
Linux · `sha256sum 'FILE'`

[O que fazer quando o sistema mostra um aviso, passo a passo](../program/download-warnings.md#if-your-system-warns-about-a-download)<sup>EN</sup>. Qual é o seu Mac? O menu Apple, em **Sobre Este Mac**, mostra o chip ou o processador. Vai atualizar? Primeiro, [salve uma cópia dos seus dados](../program/storage.md#move-to-another-computer)<sup>EN</sup>: feche o aplicativo e copie toda a pasta de dados. A cópia integrada não inclui seus links de VPN, servidores próprios nem proxies salvos.

</details>

| Sistema | Baixar |
| --- | --- |
| **Android** 10 ou mais novo (ARM64, a maioria dos celulares) | [Download Workbench VPN (APK)](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/workbench-vpn-4.0.0-android-arm64.apk) · [How to install, step by step](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html) · [TV, old phone, Chromebook](../phone/personal-vpn-android.md#which-file-to-take)<sup>EN</sup> |
| **iPhone** | [Três formas de conectar, sem precisar do nosso aplicativo](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pt.html) |
| **Windows** (x64, quase qualquer PC) | [Instalador](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-setup.exe) · [ZIP portátil](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-windows-x64-portable.zip) |
| **Mac**, chip Apple (M1 ou mais novo) | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-arm64.zip) |
| **Mac**, processador Intel | [DMG](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.dmg) · [ZIP](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-macos-x86_64.zip) |
| **Linux** | [AppImage x86_64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-x86_64.AppImage) · [AppImage ARM64](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-4.0.0-linux-arm64.AppImage) |
| Qualquer sistema com Python 3.11 ou mais novo | [Python wheel](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy_workbench-4.0.0-py3-none-any.whl) · [Instalação](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#install) |

[Todos os downloads](https://github.com/DavidVoitenko/proxy-workbench/releases/tag/v4.0.0) · [SHA256SUMS](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/SHA256SUMS) · [Código-fonte](https://github.com/DavidVoitenko/proxy-workbench/releases/download/v4.0.0/proxy-workbench-v4.0.0.tar.gz)

Did it help? A star on the [project page](https://github.com/DavidVoitenko/proxy-workbench) makes the app easier to find. Everybody can see who gave one.

<a href="https://github.com/DavidVoitenko/proxy-workbench"><img src="../assets/buttons/star.svg" height="44" alt="Star"></a>

O GitHub não abre para alguém? [Passe o aplicativo sem internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pt.html).

---

<a id="everything"></a>

# Tudo o que dá para fazer

## Simple

| Function | <sub>No computador</sub> | <sub>Em um celular Android</sub> |
| --- | :---: | :---: |
| Abrir sites bloqueados com um botão | ✓ | ✓ |
| Escolher o país | ✓ | ✓ |
| Verificar a velocidade, se o endereço é confiável e se algo passa por fora da VPN | ✓ | ✓ |
| Conectar usando seu próprio proxy | ✓ | ✓ |
| Encontrar uma forma aceita pelos serviços de IA | ✓ | ✓ |
| Encontrar proxies grátis e testá-los nos seus sites | ✓ | ✓ |
| Descobrir por que um site não abre | ✓ | ✓ |
| Deixar o banco fora da VPN | ✓ | ✓ |
| Conectar só por um servidor que abre os sites de que você precisa | ✓ | ✓ |
| Dois servidores em sequência: nenhum deles vê ao mesmo tempo quem você é e quais sites acessa | ✓ | ✓ |
| Bloquear servidores de desconhecidos que falsificam sites e impedir que acessem páginas sem criptografia | ✓ | ✓ |
| Bloquear anúncios e rastreadores enquanto você está conectado | ✓ | ✓ |
| Verificar se jogos e chamadas funcionam | ✓ | ✓ |
| Guardar servidores de reserva para redes que só abrem sites autorizados | ✓ | ✓ |
| Passar o aplicativo sem internet | ✓ | ✓ |
| Conectar de novo depois de reiniciar | ✓ | ✓ |
| Nosso aplicativo em uma TV com Android TV ou Google TV | – | ✓ |
| Fazer o Telegram funcionar de novo sem servidor | ✓ | – |
| Excluir os países em que você não quer estar | ✓ | – |
| Conectar um console, uma TV ou um roteador | ✓ | – |
| Check proxies on your own site | ✓ | – |
| Restaurar todos os ajustes antes de remover o aplicativo | ✓ | – |

The same and more, each function with its guide:

<details>
<summary><b>VPN no computador</b> · <b>19</b></summary>

- [Um botão](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html). O aplicativo procura uma forma: sem servidor, por servidores grátis ou por proxies grátis verificados.
- [Country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one, or any country of the free lists: the app looks for a server there and checks that sites really see that country.
- [Leave out countries](../vpn/internet-connection.md)<sup>EN</sup> where you do not want to be, for example your own.
- [Speed and a clean address](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. One button shows the speed, how sites see the address and whether anything goes past the VPN.
- [Seu próprio proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.pt.html). Cole a linha enviada pelo vendedor e clique em **Verificar e conectar**.
- [Quando um servidor para](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html), o aplicativo passa para o próximo que funciona. Se você permitiu servidores grátis, pode ser um deles.
- [O computador inteiro ou o navegador](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pt.html). Uma opção inclui todos os programas. Sem ela, a VPN atende ao navegador e à maioria dos programas.
- [A console, a TV or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>. The computer gives a PlayStation, a Switch or a TV an address, and a router a file.
- [Quais sites](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pt.html). Todos, só os da sua lista ou todos menos eles, como o banco.
- [Programs without the VPN](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup>. Choose the file of the program itself: Snap, Flatpak and AppImage do not work this way. On a Mac with macOS 27 list the sites instead.
- [Block ads and trackers](../vpn/internet-connection.md)<sup>EN</sup>. Off at first. Ads inside videos may stay.
- [Sempre ocultar meu endereço](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html). O aplicativo deixa de lado as formas sem servidor. Sem **Todo o computador**, chamadas feitas pelo navegador e alguns programas ainda podem passar por fora da VPN.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. A free server that swaps a certificate or changes a page is dropped, and unencrypted pages do not go through it.
- [Double protection](../vpn/double-protection.md)<sup>EN</sup>. Two servers in a row in two countries: nobody on the way knows both you and your sites. It is slower.
- [Ficar sem conexão se ela cair](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pt.html). Vem desligado. Os sites no navegador esperam pela VPN em vez de abrir sem ela. Para todos os programas, ative também **Computador inteiro**.
- [A message when the connection is lost](../vpn/internet-connection.md)<sup>EN</sup>, also while the page is closed.
- [Conecta de novo depois de reiniciar](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html) se você marcar **Conectar quando o computador iniciar**. Com **Computador inteiro** ativado, clique em **Conectar** você mesmo: o sistema pede autorização toda vez.
- [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.pt.html). As mensagens voltam a funcionar sem servidor e sem cadastro.
- [Por que um site não abre](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.pt.html). Digite o endereço para saber o motivo em palavras simples e ver um botão que pode ajudar.

</details>

<details>
<summary><b>Proxies</b> · <b>8</b></summary>

- [Free lists](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pt.html). **Find** reads 13 lists chosen for a quick start. Tick **All enabled sources** under **More settings**, and it reads all 112. You can add your own.
- [Seus proxies em qualquer formato](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.pt.html). Cole uma linha, tabela, mensagem do serviço ou link.
- [Uma VPN por proxies grátis](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.pt.html). O aplicativo só conecta se seus sites abrirem pelo proxy.
- [Testes nos seus sites](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.pt.html). Faça pedidos de verdade quantas vezes quiser e confira se a resposta é a esperada.
- [Response time](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> of every proxy that works, with each search.
- [Country](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup> after one free download of the country database on the page **Sources**.
- [Speed and black lists](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> with the button **Check speed and cleanliness**. Or tick **Only fast** or **Only clean** before the search.
- [Motivos](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Cada falha vem explicada: sem resposta, senha incorreta, recusa do site e outros.

</details>

<details>
<summary><b>Android</b> · <b>16</b></summary>

- [O mesmo botão no celular](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html). Um aplicativo nosso, sem computador nem cadastro.
- [Countries](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup>. The fastest one or any country of the free lists.
- [Check the connection](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup>. Speed, a clean address and leaks.
- [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pt.html). The app looks for a server that ChatGPT, Claude, Gemini and others accept.
- [Free proxies](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pt.html). Up to 30 that work now, by country. Copy them or connect through one.
- [Quais aplicativos usam a VPN](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html). Deixe o banco e outros de fora.
- [Seu próprio proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html). Cole a linha enviada pelo vendedor ou leia um código.
- [Double protection](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html). Two servers in two countries: the first knows you and not the sites, the second the other way round.
- [Protection from strangers’ servers](../vpn/strangers-servers.md)<sup>EN</sup>. While you are connected the app goes on checking the certificates of well-known sites and drops a server that forges them.
- [Um site não abre?](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html) O celular procura o motivo sozinho.
- [Sites that must open](../phone/phone-extras.md)<sup>EN</sup>. Name up to four, and the app takes only a server that opens them all.
- [Block ads and trackers](../phone/phone-extras.md)<sup>EN</sup>. The list comes with the app. Ads inside videos may stay.
- [Calls and games](../phone/phone-extras.md)<sup>EN</sup>. After connecting, the app says whether they get through this server.
- [A button in the quick settings](../phone/phone-extras.md)<sup>EN</sup>. One tap turns the VPN on and off.
- [Android TV and Google TV](../phone/other-devices.md#android-tv)<sup>EN</sup>. The same app, with the remote.
- [Compartilhar com alguém próximo](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pt.html). O aplicativo passa de um celular para outro até sem internet.

</details>

<details>
<summary><b>iPhone, três formas</b> · <b>3</b></summary>

- [Sem nada seu](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pt.html). O computador encontra servidores grátis e dá ao celular uma lista que se atualiza sozinha.
- [Sem aplicativo](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pt.html). O iPhone acessa a internet pelo computador, na mesma rede Wi-Fi.
- [Com seu próprio proxy](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pt.html). Depois de ler um código no computador, o celular funciona sem ele.

</details>

<details>
<summary><b>Serviços de IA</b> · <b>2</b></summary>

- [Teste de verdade](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pt.html). ChatGPT, Claude, Gemini, Copilot, Grok, Perplexity, DeepSeek, Midjourney e Mistral: cada um aceita o seu endereço e o seu país?
- [Encontrar uma forma e conectar](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pt.html). Marque os serviços de que precisa. O aplicativo procura um endereço aceito por todos eles.

</details>

<details>
<summary><b>Redes que só abrem sites autorizados</b> · <b>2</b></summary>

- [Um teste](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.pt.html). Descubra se sua rede é uma delas. Por enquanto, o aplicativo conhece os sites autorizados de apenas um país. O guia explica como testar manualmente.
- [Reserve](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.pt.html). Enquanto a rede ainda está aberta, o aplicativo guarda até 200 servidores ativos para quando não der mais para baixar nada.

Ninguém pode prometer uma saída dessa rede. Depende da operadora e da região e pode mudar de um dia para o outro.

</details>

<details>
<summary><b>Para ajudar outras pessoas</b> · <b>3</b></summary>

- [Passe o aplicativo sem internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pt.html). Em um pendrive, pelo Wi-Fi ou com códigos na tela.
- [Protegidos por senha](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pt.html). Servidores que funcionam podem ir junto em um arquivo protegido.
- [Conecte um celular](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pt.html) com um código QR.

</details>

<details>
<summary><b>Conforto e privacidade</b> · <b>7</b></summary>

- 12 idiomas, tema escuro e claro.
- [All tools on one page](../program/all-tools.md)<sup>EN</sup>, with a search for what you want to do.
- [O aplicativo se atualiza sozinho](../program/auto-update.md)<sup>EN</sup> pelo GitHub e verifica o arquivo antes. No Mac, você faz a última etapa; no Android, talvez seja preciso confirmar. Você pode desativar isso.
- Sem cadastro e sem estatísticas de uso.
- [Seus links e resultados ficam no computador](../privacy.md)<sup>EN</sup>, em uma pasta junto com as configurações.
- [Mudar para outro computador](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.pt.html). Feche o aplicativo e copie toda a pasta de dados. A cópia integrada não inclui seus links de VPN, servidores próprios nem proxies salvos.
- [Remove everything](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.pt.html). One button gives the computer its own settings back and checks that.

</details>

<a id="experts"></a>

## Para quem entende do assunto

You do not need this to begin.

<details>
<summary><b>Your own server, Tor and other ways</b> · <b>11</b></summary>

- [Conecte seu próprio servidor](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.pt.html). Links e assinaturas: VLESS, VMess, Trojan, Shadowsocks, Hysteria 2, TUIC, AnyTLS, WireGuard e AmneziaWG.
- [A safe VPN of your own](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup>. Which server to rent, where, what it costs and what to press after that.
- [Configurar um servidor novo de uma vez](https://davidvoitenko.github.io/proxy-workbench/start/own-server.pt.html). Alugue um com Debian ou Ubuntu. O aplicativo mostra cada mudança e faz a configuração.
- [Compartilhe sua internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.pt.html). Alguém próximo acessa a internet pelo seu computador, com um limite diário que você define.
- [Seu próprio servidor de entrada](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.pt.html). São sete passos. O endereço é testado antes de você pagar mais.
- [Tor](../vpn/tor-and-warp.md)<sup>EN</sup>. On a computer it needs Tor Browser, on Android it is inside the app. With bridges for networks that block Tor.
- [Cloudflare WARP](../vpn/tor-and-warp.md)<sup>EN</sup>, on a computer and on Android, after you accept the terms of Cloudflare.
- [Psiphon](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Funciona com o cliente de linha de comando do Psiphon e o arquivo de configurações, que você precisa trazer.
- [Quando nada mais funciona](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Um túnel por DNS ou um servidor para chamadas (TURN).
- [Ajude desconhecidos a acessar o Tor](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Seu computador encaminha tráfego criptografado nos horários que você escolher.
- [Conte o que funciona com sua operadora](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Um texto sem dados pessoais que você lê antes de publicar.

</details>

<details>
<summary><b>The VPN in detail</b> · <b>5</b></summary>

- [Sites que precisam abrir](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html). Informe até oito, e o aplicativo só conecta por uma forma que abra todos eles.
- [Menu ao lado do relógio](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html) no Mac. No Windows, primeiro ative **Modo avançado**, depois **Como funciona → Camada em segundo plano → Mostrar ícone na bandeja do sistema** e clique em **Aplicar**.
- [Um site sem servidor](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.pt.html). O aplicativo envia o nome do site em partes, e alguns filtros não percebem.
- [DNS criptografado](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. O aplicativo pede os endereços dos sites por um canal protegido. Se ninguém responder por ele, pergunta à sua rede como antes.
- [Outro endereço](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#open)<sup>EN</sup>. Use outro servidor ou peça um endereço novo para seu modem, proxy móvel ou servidor na nuvem.

</details>

<details>
<summary><b>Checks of proxies in detail</b> · <b>7</b></summary>

- [Many proxies of your own](../proxies/own-proxies.md)<sup>EN</sup>. Paste the whole list from the seller. The address can change every few minutes, and each browser profile can have one of its own.
- [Anonimato](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Veja se o proxy repassa seu endereço ao site.
- [Certificados falsos](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.pt.html). O aplicativo descarta um proxy quando detecta que ele trocou o certificado de um site verificado.
- [Histórico](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#check)<sup>EN</sup>. Os testes anteriores ficam salvos para você ver quais proxies duram mais.
- [Agendamentos](../automation/schedule-cli.md)<sup>EN</sup>. O aplicativo testa de novo nos horários escolhidos, inclusive em um servidor doméstico.
- [Contas pagas](../proxies/provider-adapters.md)<sup>EN</sup>. Carregue sua lista do serviço e compare os serviços nos seus próprios sites.
- [Fácil de usar no roteador de casa](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pt.html). Se o roteador recusar novas conexões, a busca fica mais lenta e tenta de novo.

</details>

<details>
<summary><b>Um endereço para seus programas</b> · <b>7</b></summary>

- [Um endereço](https://davidvoitenko.github.io/proxy-workbench/start/one-address.pt.html), `127.0.0.1:8899`, com login e senha, aceita HTTP e SOCKS5 e coloca um proxy que funciona atrás de cada conexão.
- [Troca sozinho](../gateway/exit-rotation.md)<sup>EN</sup> quando a conexão falha ou a cada poucos minutos, se você ativar essa opção. Quando um site https:// recusar, pressione **Mudar agora** ou deixe o seu script pedir a troca.
- [Seus proxies e os pagos](../gateway/exit-rotation.md)<sup>EN</sup> também entram na lista. Os pagos têm limite diário.
- [Proxies móveis](../gateway/exit-rotation.md)<sup>EN</sup>. O aplicativo acessa o link do serviço e espera pelo novo endereço.
- [Manter o mesmo endereço](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Um nome de sessão no login mantém o mesmo proxy pelo tempo que você definir.
- [Grupos](../gateway/group-ports.md)<sup>EN</sup>. Uma porta para um país, outra porta para outra tarefa.
- [Sua rede doméstica](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#gateway)<sup>EN</sup>. Outros aparelhos podem usar o endereço com uma senha.

</details>

<details>
<summary><b>Exportar</b> · <b>4</b></summary>

- [Arquivos](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. TXT, CSV, JSON, lista para proxychains, arquivo PAC ou um formato próprio.
- [Navegadores antidetect](../gateway/antidetect.md)<sup>EN</sup>. AdsPower, Dolphin Anty, GoLogin, Multilogin, Octo Browser, Undetectable, Incogniton, MoreLogin e Kameleo.
- [Clash e sing-box](https://davidvoitenko.github.io/proxy-workbench/manual.en.html#export)<sup>EN</sup>. Perfis prontos para esses clientes.
- [Sua faixa IPv6](../gateway/ipv6-prefix.md)<sup>EN</sup>. Um servidor alugado vira um proxy com um novo endereço a cada conexão.

</details>

<details>
<summary><b>Automação</b> · <b>7</b></summary>

- [API](../automation/api.md)<sup>EN</sup>. Inicie testes e leia os resultados por HTTP local.
- [MCP](../automation/mcp-status.md)<sup>EN</sup>. Um servidor local para agentes de IA. Ele só lê até você permitir mais.
- [n8n](../automation/n8n.md)<sup>EN</sup>. Nodes da comunidade `n8n-nodes-proxy-workbench`.
- [Docker](../automation/docker.md)<sup>EN</sup>. Testes, API e gateway em um servidor ou NAS.
- [A Linux server without a screen](../vpn/linux-server.md)<sup>EN</sup>. A VPN for the whole server over SSH, and a start together with the system.
- [Extensão para navegador](../automation/browser-extension.md)<sup>EN</sup> no Chrome e no Firefox. Também há arquivos prontos para [Home Assistant](../automation/home-assistant.md)<sup>EN</sup>, [Grafana](../gateway/group-metrics.md)<sup>EN</sup> e [Crawlee](../automation/crawlee.md)<sup>EN</sup>.
- [Linha de comando](../program/guide.md)<sup>EN</sup>. Quase tudo também funciona no terminal: `proxy-workbench --help` no pacote Python ou `proxy-workbench-cli --help` no instalador para Windows.

</details>

<details>
<summary><b>Why not just take a list from GitHub?</b></summary>

<p align="center"><a href="https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pt.html"><picture><source media="(prefers-color-scheme: dark)" srcset="../assets/screenshots/readme/proxies-dark.pt.webp"><img src="../assets/screenshots/readme/proxies-light.pt.webp" alt="The page Proxies: twenty addresses, each with its country, its kind and how fast it answers" width="100%"></picture></a><br><sub>Example data.</sub></p>

The addresses are the same, the app reads such lists too. The check is different.

|  | A ready-made list | The app |
| --- | --- | --- |
| **When** | When the file was made: minutes, hours or days ago | Now, after you press **Find** |
| **From where** | The computer of its author | Your computer and your network |
| **On what** | A site of the author’s choice, if any | The site that you type |
| **One dies** | Your script gets an error | The gateway takes the next one |

Many free proxies die within minutes. Search right before you need them.

**What you learn about every proxy**

- **With every search:** whether it opens your site, how fast it answers, and the reason when it fails.
- **With one more button,** **Check speed and cleanliness:** the speed in Mbit/s and whether black lists name the address.
- **After one free download:** the country of every proxy. The **Country database** is on the page **Sources**.
- **In Advanced mode:** whether the proxy passes your own address on, and whether public spam lists (DNSBL) name it.

</details>

<details>
<summary><b>For your script</b></summary>

```sh
# one checked proxy from the running app
curl 'http://127.0.0.1:8765/random?protocol=socks5&format=txt'

# five proxies that open your site, then stop (Python package)
proxy-workbench run --url https://example.com/ --check-as-collected --want 5 --cancel-on-goal
```

Or enter one address, `127.0.0.1:8899`, and the app changes the proxies behind it. [How to do it](https://davidvoitenko.github.io/proxy-workbench/start/one-address.pt.html) · [API, MCP, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.pt.html)

</details>

[Every single function, one line each](../program/functions.md)<sup>EN</sup>

<a id="guides"></a>

## Guias para o que você precisa

Não sabe por onde começar? [Quatro perguntas levam à página certa](https://davidvoitenko.github.io/proxy-workbench/start/choose.pt.html).

Pages marked EN are in English.

- **Open sites:** [on this computer](https://davidvoitenko.github.io/proxy-workbench/start/connect.pt.html) · [on Android](https://davidvoitenko.github.io/proxy-workbench/start/phone-android.pt.html) · [on an iPhone](https://davidvoitenko.github.io/proxy-workbench/start/phone-iphone.pt.html) · [choose a country](https://davidvoitenko.github.io/proxy-workbench/start/choose-country.html)<sup>EN</sup> · [through my own proxy](https://davidvoitenko.github.io/proxy-workbench/start/own-proxy.pt.html) · [AI services](https://davidvoitenko.github.io/proxy-workbench/start/ai-services.pt.html) · [Telegram](https://davidvoitenko.github.io/proxy-workbench/start/telegram.pt.html) · [for the whole computer](https://davidvoitenko.github.io/proxy-workbench/start/whole-computer.pt.html) · [one program](https://davidvoitenko.github.io/proxy-workbench/start/one-program.html)<sup>EN</sup> · [a TV, a console or a router](https://davidvoitenko.github.io/proxy-workbench/start/tv-console-router.html)<sup>EN</sup>
- **Proxies:** [encontrar grátis](https://davidvoitenko.github.io/proxy-workbench/start/find-free-proxies.pt.html) · [conectar por eles](https://davidvoitenko.github.io/proxy-workbench/start/free-proxies-vpn.pt.html) · [testar uma lista](https://davidvoitenko.github.io/proxy-workbench/start/check-my-list.pt.html) · [um endereço para um programa](https://davidvoitenko.github.io/proxy-workbench/start/one-address.pt.html) · [scripts, agentes de IA, n8n](https://davidvoitenko.github.io/proxy-workbench/start/api-mcp-n8n.pt.html)
- **Passe o aplicativo para alguém:** [sem internet](https://davidvoitenko.github.io/proxy-workbench/start/without-internet.pt.html)
- **Trouble:** [it does not work](https://davidvoitenko.github.io/proxy-workbench/start/it-does-not-work.pt.html) · [a site does not open](https://davidvoitenko.github.io/proxy-workbench/start/site-does-not-open.pt.html) · [is this server any good?](https://davidvoitenko.github.io/proxy-workbench/start/check-connection.html)<sup>EN</sup> · [only a few sites open](https://davidvoitenko.github.io/proxy-workbench/start/allowed-sites-only.pt.html) · [move to a new computer](https://davidvoitenko.github.io/proxy-workbench/start/new-computer.pt.html) · [remove the app](https://davidvoitenko.github.io/proxy-workbench/start/remove-the-app.pt.html)
- **For experienced people:** [a VPN of your own: what to buy](https://davidvoitenko.github.io/proxy-workbench/start/buy-own-vpn.html)<sup>EN</sup> · [your own server](https://davidvoitenko.github.io/proxy-workbench/start/i-have-a-key.pt.html) · [a new server](https://davidvoitenko.github.io/proxy-workbench/start/own-server.pt.html) · [your own entry server](https://davidvoitenko.github.io/proxy-workbench/start/own-entry-server.pt.html) · [share your internet](https://davidvoitenko.github.io/proxy-workbench/start/help-relatives.pt.html)

[Guia do usuário](https://davidvoitenko.github.io/proxy-workbench/manual.en.html)<sup>EN</sup> · [Todos os documentos](https://davidvoitenko.github.io/proxy-workbench/guides.pt.html) · [Site](https://davidvoitenko.github.io/proxy-workbench/index.pt.html)

<a id="where-it-works"></a>

## Where it works

No table yet: it needs five answers about the same kind of network in one country.

[Tell us about yours](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): four questions, two minutes. What you write on GitHub is public. If that can harm you, do not write.

<a id="help"></a>

## Help in 5 minutes

- **1 minute.** [Vote for what comes next](https://github.com/DavidVoitenko/proxy-workbench/discussions/categories/ideas?discussions_q=category%3AIdeas+sort%3Atop): press the arrow beside an idea.
- **2 minutes.** [Tell whether it works in your network](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=where-it-works.yml): the country, the kind of network and what helped.
- **5 minutes.** [Correct a clumsy phrase](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=translation.yml) in your language.
- **5 minutes.** [Send a list](https://github.com/DavidVoitenko/proxy-workbench/issues/new?template=list.yml) of free proxies or servers that you have found or keep yourself.

Conte o que funciona no seu país e o que não funciona: [Discussões](https://github.com/DavidVoitenko/proxy-workbench/discussions), em qualquer idioma. Quer programar? Pegue uma [boa primeira tarefa](https://github.com/DavidVoitenko/proxy-workbench/labels/good%20first%20issue); cada uma informa os arquivos e como conferir o resultado. As instruções estão em [CONTRIBUTING.md](../contributing/CONTRIBUTING.pt.md).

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

## Para desenvolvedores

A service in Python on your own computer with a web page, data in SQLite, Mihomo for the VPN. The Android app is separate: Java and an engine in Go.

```mermaid
flowchart LR
  P["Web page<br>frontend/"] --> S["Local service<br>proxy_workbench/"]
  S --> D[("SQLite")]
  S --> L["Public lists"] --> C["Check on your sites"]
  S --> G["One address<br>127.0.0.1:8899"]
  S --> M["Mihomo"] --> I(("Internet"))
  A["Android app<br>native/android-vpn/"] --> I
```

Python 3.11 ou mais novo, interface web local e aplicativo nativo para Android. [Como o código está organizado e é testado](../contributing/CONTRIBUTING.pt.md) · [API](../automation/api.md)<sup>EN</sup> · [MCP](../automation/mcp-status.md)<sup>EN</sup> · [Planos](../development/next.pt.md) · [Histórico de mudanças](../../CHANGELOG.md)

[![Indexed on TensorBlock MCP Index](https://mcp-index.tensorblock.co/v1/servers/github-davidvoitenko-proxy-workbench-5317a722/badge.svg)](https://www.tensorblock.co/mcp/servers/github-davidvoitenko-proxy-workbench-5317a722)

## What is where

- [`proxy_workbench`](../../proxy_workbench): The app for the computer, in Python
- [`frontend`](../../frontend): Its pages, before they are built
- [`native`](../../native): The Android app and the Mac app
- [`docs`](..): Guides, this website and the translations
- [`packaging`](../../packaging): How the files for download, the demo and this page are made
- [`integrations`](../../integrations): n8n, Home Assistant, Grafana, browsers and others
- [`examples`](../../examples): Files to copy and change
- [`tests`](../../tests): What runs before every version

<a id="license"></a>

## Licença

Code of the program: [MIT](../../LICENSE). The Android app as a whole: [GPL-3.0](../../native/android-vpn/LICENSE), with the engine Mihomo inside. [All parts and their licences](../../THIRD_PARTY_NOTICES.md)
