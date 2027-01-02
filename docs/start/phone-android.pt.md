---
layout: guide
lang: pt
title: "Abra sites bloqueados em um celular Android"
description: "Instale um aplicativo e toque em um botão. Você não precisa de computador nem de cadastro."
entrance: open
order: 2
---

# Abra sites bloqueados em um celular Android

[English](phone-android.md)

O celular tem um aplicativo gratuito próprio, o Workbench VPN. Você não precisa de computador nem de cadastro. Ele foi feito para celulares e [tablets](tablet.pt.md) com Android 8 ou mais recente.

**O botão que você precisa: Conectar**

## O que fazer

1. No celular, abra a [página de download](https://proxyworkbench.com/download.pt.html#android) e toque no arquivo Android, `.apk`. Baixe-o somente nessa página, nunca por um chat. O arquivo principal (`ARM64`) serve para quase todo celular. Não instala? Veja [o que fazer](#does-not-install).
2. Abra o arquivo. O Android pergunta se o navegador pode instalar aplicativos. Permita e toque em **Instalar**.
3. Abra o **Workbench VPN**, toque em **Começar** e depois em **Conectar**. O aplicativo avisa sobre os servidores de outras pessoas: toque em **Entendi, conectar**. Se não quiser que seus sites passem por eles, toque em **Sem servidores de outras pessoas**.
4. O Android avisa que o aplicativo pode monitorar seu tráfego. Ele mostra esse aviso para todos os aplicativos de VPN, pois todo o tráfego passa por eles. O dono de um servidor gratuito pode ver quais sites você abre. Se estiver de acordo, aceite.
5. Quando aparecer **Conectado**, abra o site que não abria antes.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN no celular: conectado, com o país e a velocidade" width="260">

**É bom saber.** Os servidores gratuitos pertencem a desconhecidos, e o dono pode ver quais sites você acessa. Tudo bem para sites e vídeos, mas é melhor não usá-los para senhas nem para acessar o banco. Quando o aplicativo usa uma opção sem servidor, seu provedor de internet ainda vê quais sites você acessa.

## O que mais o aplicativo faz

<p><img src="../assets/screenshots/open/android-countries.webp" alt="A página Países: Mais rápido e a lista; as barras mostram a rapidez de resposta de cada país" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="A página Meu servidor ou proxy, com o botão Verificar e conectar" width="260"></p>

- **Outro país.** Toque em **Países** na parte de baixo e escolha um. No início, a opção é **Mais rápido**. [Saiba mais](choose-country.pt.md)
- **Para quê.** Toque em **Para quê: tudo** abaixo do país na tela inicial e escolha **Tudo**, **Vídeo** (servidores mais rápidos primeiro), **Chamadas** (voz sem cortes), **Jogos** (resposta mais rápida) ou **IA** (os serviços de **Para serviços de IA**). O aplicativo compara vários servidores. Nos dados móveis, a verificação de velocidade para vídeo, de no máximo 1 MB por servidor, espera você tocar. Sua escolha é mantida quando o aplicativo troca de servidor. Se nada servir, ele conecta normalmente e avisa.
- **Este servidor é bom?** Toque em **Mais → Velocidade e endereço** e depois em **Verificar**. [O que os termos significam](check-connection.pt.md)
- **O que abre por este servidor.** Toque em **Mais** e depois em **O que abre**. O aplicativo verifica YouTube, Telegram, Instagram, serviços de IA e outros. Toque em um serviço que não abriu para procurar um servidor que o abra.
- **Proteção.** Toque em **Mais** e depois em **Proteção**. Escolha **Padrão** (um servidor), **Selada** (um servidor com o Cloudflare WARP por trás, para que o dono do servidor não veja os sites que você acessa e a Cloudflare não veja seu endereço) ou **Dupla** (dois servidores em dois países). [Saiba mais](../vpn/double-protection.md)
- **Redes em que só abrem sites permitidos.** Toque em **Mais** e depois em **Redes bloqueadas**. Veja se esta é uma dessas redes e se a reserva de servidores está pronta. [Saiba mais](allowed-sites-only.pt.md)
- **Compartilhar VPN com uma TV ou console.** Enquanto estiver conectado por um servidor, toque em **Compartilhar VPN com uma TV** na tela inicial (ou em **Mais** e depois em **Compartilhar VPN**) para compartilhar a VPN do celular por Wi-Fi ou pelo ponto de acesso com um PlayStation, Switch, notebook, tablet ou TV que tenha um menu de proxy. [Por que um ponto de acesso comum pula a VPN](android-hotspot-vpn.pt.md) · [Saiba mais](tv-console-router.pt.md)
- **Deixar o banco fora da VPN.** Toque em **Mais** e depois em **Aplicativos que usam a VPN**, e desative o banco na lista. Todos os aplicativos do celular estão lá, e a busca encontra cada um pelo nome.
- **Android Auto, mensagens, chamadas por Wi-Fi e pagamentos.** Eles costumam falhar com a VPN ligada. Depois de conectar, a tela inicial pergunta uma vez se deve deixá-los fora da VPN: toque em **Deixar fora da VPN**. Com **Só os bloqueados**, eles passam fora dela por conta própria. [O que exatamente e quando](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **Jogos e chamadas.** Toque em **Mais** e depois em **Jogos e chamadas**. Veja o tempo de resposta do servidor e os pacotes perdidos para chamadas e jogos, procure um servidor com menos atraso e menos perdas e deixe apenas um jogo escolhido usar a VPN. Uma VPN raramente reduz o ping; ela ajuda quando o jogo ou os servidores estão bloqueados.
- **Seu proxy.** Toque em **Mais** e depois em **Meu servidor ou proxy**. Cole a linha do vendedor e toque em **Verificar e conectar**. [Saiba mais](own-proxy.pt.md)
- **ChatGPT e outros serviços de IA.** Toque em **Mais** e depois em **Para serviços de IA**. Escolha os que você precisa; o aplicativo procura um servidor que permita acessar todos eles. [Saiba mais](ai-services.pt.md)
- **Conectar automaticamente.** Toque em **Mais** e depois em **Ativar automaticamente**. A página mostra três etapas nas configurações do Android.
- **Ativar em um Wi-Fi desconhecido.** Em **Mais → Ativar automaticamente → Ativar em Wi-Fi desconhecido** (desativado por padrão), a VPN se conecta sozinha em qualquer Wi-Fi que não esteja marcado como **É minha rede de casa**, usando o último país, a proteção e os sites escolhidos. As redes móveis têm um botão próprio. As redes são reconhecidas sem permissão de localização nem nomes de Wi-Fi, então marque **É minha rede de casa** novamente se trocar de roteador. Uma VPN desligada manualmente continua desligada até a rede mudar, e um Wi-Fi com página de autenticação aguarda até você entrar. Com o aplicativo fechado, a VPN sempre ativa do Android é mais confiável; sem restrições de bateria, ela também pode iniciar em segundo plano. Se o Android impedir isso, aparece uma notificação com um único botão **Conectar**.
- **Pausar e desativar automaticamente.** Enquanto estiver conectado, toque em **Pausar** para desligar a VPN por 5 ou 15 minutos, ou por 1 hora, e reativá-la automaticamente. Você também pode escolher **Desativar em uma hora**.
- **Botões na notificação.** Enquanto estiver conectado, a notificação mostra **Desconectar**, **Outro servidor** e **Pausar** (15 minutos). Em um celular bloqueado, **Desconectar** e **Pausar** exigem seu PIN ou sua impressão digital (Android 12 ou mais recente).
- **Widget na tela inicial.** Adicione o botão 2x1 em **Mais → Ativar automaticamente → Adicionar botão à tela inicial** para ver o estado da VPN e ativá-la ou desativá-la.
- **Países recentes.** Na tela inicial, toque na bandeira de um dos três últimos países para se conectar a ele. Mantenha-a pressionada para removê-la.
- **Passar o aplicativo para alguém por perto.** Toque em **Mais** e depois em **Compartilhar o app**. O código precisa de internet no outro celular. Sem internet, toque em **O GitHub não abre?** na mesma página e depois em **Compartilhar por Wi-Fi** ou **Enviar como arquivo**.
- **Mudar para outro celular.** Toque em **Mais** e depois em **Mudar para outro celular** (ou em **Já tenho este aplicativo** na primeira tela de uma nova instalação). Veja abaixo.
- **Sempre ocultar seu endereço.** Toque em **Mais → Para quem entende do assunto → Sites que usam a VPN** e ative **Sempre ocultar meu endereço**. Assim, os sites só abrem por um servidor. Se o Android fechar o aplicativo sozinho, eles voltam a ver seu endereço. **Bloquear conexões sem VPN** nas configurações de VPN do Android impede isso.
- **Está tudo certo.** Toque em **Mais → Ajuda → Está tudo certo?** para verificar o celular, a rede e o aplicativo com um toque e copiar um relatório sem dados pessoais. [Saiba mais](it-does-not-work.pt.md#está-tudo-certo)
- **Receber novas versões.** O aplicativo se atualiza sozinho. Às vezes, o Android pede sua confirmação. Tudo fica em **Mais → Para quem entende do assunto → Atualização** (e em **Mais → Atualização** quando há uma atualização pronta).
- **Proxies gratuitos para outro aplicativo.** Toque em **Mais** e depois em **Proxies grátis**. [Saiba mais](find-free-proxies.pt.md#em-um-celular-android)
- **Um aplicativo que não chama atenção.** Em **Mais → Um aplicativo que não chama atenção**, você pode escolher um ícone e nome neutros na tela inicial (Calculadora, Notas, Clima ou Relógio), ativar um bloqueio com o PIN, padrão, impressão digital ou rosto do celular, ou tocar em **Apagar tudo** para excluir os dados salvos e fechar o aplicativo. O Android ainda mantém o nome verdadeiro nas configurações do Android, o ícone de VPN na barra de status durante a conexão e a notificação exigida pelo sistema.
- **Seu idioma.** O aplicativo fala 24 idiomas e acompanha o idioma do celular. **Mais → Idioma e tema** muda apenas o aplicativo.

**Depois da instalação.** Desfaça a permissão da etapa 2: nas configurações do celular, pesquise “aplicativos desconhecidos”, escolha seu navegador e desative a permissão.

**O que o aplicativo pode fazer.** Câmera: só para ler um código, e o Android pergunta antes. Bloqueio do celular: só quando você ativa o bloqueio do aplicativo. Instalar aplicativos: só as atualizações dele mesmo. Ele não pede contatos, localização, arquivos nem mensagens.

Abra **Mais → Celular → Configurações do celular**. Cada opção pode ser desativada aqui.

- **Modo simples** deixa apenas um botão grande. Toque em **Todos os recursos** para voltar.
- **Lembrar um servidor para cada rede** tenta primeiro o último servidor que funcionou. Desativar essa opção apaga as escolhas salvas.
- Em **Na estrada**, confira a lista antes de permitir **Mapas e música fora da VPN**. Esses apps veem seu IP. Deixe o botão desativado para manter suas regras de sempre. Uma proteção mais forte tem prioridade.
- **Economizar dados móveis** adia as atualizações automáticas até você entrar no Wi-Fi. Toque em **Atualizar listas de servidores agora** para verificar na hora.
- Para o Tasker, primeiro aprove o acesso à VPN no Android, depois ative **Permitir que o Tasker controle a VPN** e copie o código antes de sair da tela. Desative a opção para cancelar o acesso.

## Mudar para outro celular

Uma etapa transfere seus próprios servidores e nomes, o país escolhido e o nível de proteção, servidores favoritos e ocultos, regras de aplicativos e sites, rotação, idioma e tema. As listas públicas, os resultados das verificações, os registros e os cadastros do aparelho (inclusive da Cloudflare) continuam no celular antigo.

1. No celular antigo, abra **Mais → Mudar para outro celular** (também fica em **Mais → Ajuda**), toque em **Enviar deste celular** e escolha **Código na tela**, **Arquivo** ou **Por Wi-Fi sem internet**. O aplicativo cria uma frase de uso único e a mostra uma vez.
2. No celular novo, toque em **Já tenho este aplicativo** na primeira tela (ou abra **Mais → Mudar para outro celular → Trazer para este celular**), depois leia o código ou abra o arquivo e informe a frase.
3. Leia o que será transferido e escolha **Substituir tudo neste celular** ou **Adicionar ao que já existe**. Nada se conecta sozinho depois da transferência.

Nunca envie o arquivo junto com a frase. Uma versão antiga do aplicativo no celular recusa sem erro códigos de transferência mais novos. O mesmo arquivo `.pwopen` também pode ser aberto no programa para computador: ele importa seus próprios servidores e ignora as configurações do celular sem gerar erro.

<a id="does-not-install"></a>

## O arquivo não instala

Veja o que aparece na tela do celular.

- **“Ocorreu um problema ao analisar o pacote”.** Na maioria das vezes, o celular é antigo demais. Abra **Configurações** e depois **Sobre o telefone**: é preciso ter Android 8 ou mais recente. Em versões anteriores o aplicativo não roda, mas o celular pode [passar pelo computador](tv-console-router.pt.md). Se a versão do Android estiver certa, o download ficou incompleto: apague o arquivo e baixe de novo.
- **“Como o app não é compatível com seu smartphone, ele não foi instalado”.** Este é o arquivo errado. Na [página de download](https://proxyworkbench.com/download.pt.html#android), toque no botão grande: esse arquivo serve para quase todo celular. Se ele também não instalar e o aparelho for antigo ou uma TV box, abra os outros arquivos abaixo do botão e escolha `ARMv7`. Para Chromebook ou emulador, use `x86-64`.
- **“Como o pacote tem um conflito com um pacote já existente, o app não foi instalado”.** O celular já tem um Workbench VPN vindo de outro lugar. Remova-o e instale o arquivo da nossa página.
- **Um celular Samsung não deixa instalar ou atualizar.** A proteção Bloqueador automático (Auto Blocker) está bloqueando. Abra **Configurações**, depois **Segurança e privacidade**, depois **Bloqueador automático**. Desative essa opção, instale o aplicativo e ative novamente.
- **O celular diz que esta fonte não pode instalar aplicativos.** Toque em **Configurações** nessa mensagem e permita que o navegador instale aplicativos. Depois, retire essa permissão.
- **O celular faz você esperar ou bloqueia um aplicativo de fora da loja.** Você pode [instalar no celular por cabo](#by-cable) pelo Proxy Workbench em um computador via USB.
- **Falta de espaço.** Libere pelo menos 200 MB.

Nada resolveu? [Escreva para nós](https://github.com/DavidVoitenko/proxy-workbench/issues/new/choose): o modelo do celular, a versão do Android e o texto que aparece na tela.

<a id="by-cable"></a>

## Instalar no celular por cabo

O Google criou a [Verificação de desenvolvedores Android](https://developer.android.com/developer-verification) (lançamento inicial em 2026 em algumas regiões, expansão global em 2027). Quando o Android pedir para verificar um `.apk` de fora do Google Play, você tem duas opções:

1. Se o Android oferecer o fluxo avançado de instalação para aplicativos não verificados, faça a configuração única em Opções do desenvolvedor (incluindo o tempo de espera) e instale o `.apk` da nossa página de download. Sempre confira o SHA-256 lá e nunca desative avisos de malware.
2. Para instalar por um cabo USB a partir de um computador sem esse tempo de espera, siga as etapas abaixo. O Google mantém a instalação USB via `adb` disponível como antes.

No Proxy Workbench do computador, abra **Todos os métodos e ajustes → Celular e outros dispositivos → Celular Android** e pressione **Instalar no celular por cabo**. O cartão acompanha o celular e mostra em que etapa você está.

1. **Conecte o celular com o cabo.** Use um cabo USB que transfira dados, não só energia.
2. **Ative a depuração USB.**
   - **Android:** **Configurações → Sobre o telefone** → toque em **Número da versão** 7 vezes → volte para **Configurações → Sistema → Opções do desenvolvedor** → ative **Depuração USB**.
   - **Samsung:** **Configurações → Sobre o telefone → Informações do software** → toque em **Número de compilação** 7 vezes, depois **Opções do desenvolvedor → Depuração USB** (desative **Bloqueador automático** em **Segurança e privacidade** se a Samsung bloquear a instalação).
   - **Xiaomi:** **Configurações → Sobre o telefone** → toque em **Versão do SO** 7 vezes, depois **Configurações adicionais → Opções do desenvolvedor** → ative **Depuração USB** e **Instalar via USB**.
3. **Autorize este computador no celular.** Desbloqueie a tela e toque em **Permitir** quando o celular perguntar sobre a depuração USB.
4. **Pressione Instalar.** O programa pergunta ao celular qual é o tipo de processador, baixa o APK correspondente da versão só depois que você pressiona o botão e confere tanto o SHA-256 quanto o certificado de assinatura do projeto.

Se o computador não tiver o Android Platform Tools (`adb`), o cartão mostra o link oficial do Google ([developer.android.com/tools/releases/platform-tools](https://developer.android.com/tools/releases/platform-tools)). Baixe o ZIP, extraia na pasta **Downloads** de modo que `platform-tools` fique dentro dela e clique em **Verificar novamente** (ou coloque `platform-tools` na pasta padrão do Android SDK: `%USERPROFILE%\AppData\Local\Android\Sdk\` no Windows, `~/Library/Android/sdk/` no macOS, `~/Android/Sdk/` no Linux). O programa nunca baixa o `adb` em silêncio.

O celular precisa de Android 8 ou mais recente. Se a mesma versão ou uma mais recente já estiver instalada, o cartão avisa. Uma cópia assinada por outra pessoa nunca é removida automaticamente. Depois que o aplicativo instalar e abrir no celular, desative a **Depuração USB** novamente em **Opções do desenvolvedor**.

## Se não funcionar

- **O celular avisa sobre o arquivo.** “Desenvolvedor desconhecido” é um aviso comum para aplicativos de fora da loja. Se o celular disser que há um vírus ou que o aplicativo é perigoso, pare e não desative a proteção.
- **“Ainda sem conexão”.** Toque em **Tentar de novo**. Se aparecer **Escolher outra rede**, tente essa opção.
- **Um site não abre.** Toque em **Mais**, depois em **Um site não abre?**. Digite o endereço.
- **Outra VPN está ativa.** O Android permite usar uma por vez. Desative a outra.
- **O Android Auto não inicia, ou os chats RCS e as chamadas por Wi-Fi não chegam.** Toque em **Mais**, depois em **Aplicativos que usam a VPN**, e desative **Android Auto** ou **SMS, chats RCS e chamadas por Wi-Fi** acima da lista. [Saiba mais](../phone/phone-extras.md#android-auto-messages-and-wi-fi-calls)
- **PayPal, eBay ou um banco pede mais confirmações ou bloqueia a conta.** Não entre nesses sites por um servidor gratuito. Ative [**Bancos, pagamentos e contas de vendedor**](../phone/phone-extras.md#banks-payments-and-seller-accounts), e esses sites passam fora da VPN.
- **Um aplicativo não aparece na lista.** Ative **Mostrar apps do sistema** acima dela ou digite o nome. [Saiba mais](../phone/phone-extras.md#an-app-is-not-in-the-list)
- **Só alguns sites abrem, como os bancos.** Leia [só sites permitidos abrem](allowed-sites-only.pt.md).

## Para quem entende do assunto

- **Mudar o endereço automaticamente.** Em **Mais → Para quem entende do assunto → Trocar endereço automaticamente**, escolha 10, 30 ou 60 minutos. O aplicativo procura outro servidor enquanto mantém a conexão e só muda quando ele funciona.
- **Seu próprio servidor.** O campo em **Mais → Meu servidor ou proxy** também aceita links como `vless://…`. [Seu próprio servidor](i-have-a-key.pt.md)
- **Seus servidores do computador.** No computador, pressione **Todos os métodos e ajustes**, depois **Conectar um celular, uma TV, um console ou um roteador**, escolha **Android** e aponte a câmera para o código: isso instala o aplicativo. Pressione **O aplicativo está instalado**. No próprio aplicativo, leia o próximo código com seus servidores: **Mais → Meu servidor ou proxy → Escanear um código QR**.

Algo não funciona? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
