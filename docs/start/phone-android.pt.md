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

O celular tem um aplicativo gratuito próprio, o Workbench VPN. Você não precisa de computador nem de cadastro. Ele foi feito para celulares com Android 10 ou mais recente.

**O botão que você precisa: Conectar**

## O que fazer

1. No celular, abra a [página de download](https://davidvoitenko.github.io/proxy-workbench/download.pt.html) e toque no arquivo Android, `.apk`. Baixe-o somente nessa página, nunca por um chat.
2. Abra o arquivo. O Android pergunta se o navegador pode instalar aplicativos. Permita e toque em **Instalar**.
3. Abra o **Workbench VPN**, toque em **Começar**, depois em **Conectar** e **Entendi, conectar**. Para não usar servidores gratuitos, toque em **Sem servidores de outras pessoas**.
4. O Android avisa que o aplicativo pode monitorar seu tráfego. Ele mostra esse aviso para todos os aplicativos de VPN, pois todo o tráfego passa por eles. O dono de um servidor gratuito pode ver quais sites você abre. Se estiver de acordo, aceite.
5. Quando aparecer **Conectado**, abra o site que não abria antes.

<img src="../assets/screenshots/open/android-on.webp" alt="Workbench VPN no celular: conectado, com o país e a velocidade" width="260">

**É bom saber.** Os servidores gratuitos pertencem a desconhecidos, e o dono pode ver quais sites você acessa. Tudo bem para sites e vídeos, mas é melhor não usá-los para senhas nem para acessar o banco.

## O que mais o aplicativo faz

<p><img src="../assets/screenshots/open/android-countries.webp" alt="A página Países: Mais rápido e a lista; as barras mostram a rapidez de resposta de cada país" width="260"> <img src="../assets/screenshots/open/android-own-proxy.webp" alt="A página Meu servidor ou proxy, com o botão Verificar e conectar" width="260"></p>

- **Outro país.** Toque em **Países** na parte de baixo e escolha um. No início, a opção é **Mais rápido**. [Saiba mais](choose-country.pt.md).
- **Este servidor é bom?** Toque em **Velocidade e endereço** e depois em **Verificar**. [O que os termos significam](check-connection.pt.md).
- **O que abre por este servidor.** Toque em **Velocidade e endereço** e depois em **O que abre**. O aplicativo verifica YouTube, Telegram, Instagram, serviços de IA e outros. Toque em um serviço que não abriu para procurar um servidor que o abra.
- **Redes em que só abrem sites permitidos.** Toque em **Mais** e depois em **Redes bloqueadas**. Veja se esta é uma dessas redes e se a reserva de servidores está pronta. [Saiba mais](allowed-sites-only.pt.md).
- **Deixar o banco fora da VPN.** Toque em **Mais** e depois em **Aplicativos que usam a VPN**. Desative o banco na lista.
- **Jogos e chamadas.** Toque em **Mais** e depois em **Jogos e chamadas**. Veja o tempo de resposta do servidor para chamadas e jogos, procure um servidor com menos atraso e escolha um jogo para usar a VPN. Uma VPN raramente reduz o ping; ela ajuda quando o jogo ou os servidores estão bloqueados.
- **Seu proxy.** Toque em **Mais** e depois em **Meu servidor ou proxy**. Cole a linha do vendedor e toque em **Verificar e conectar**. [Saiba mais](own-proxy.pt.md).
- **ChatGPT e outros serviços de IA.** Toque em **Mais** e depois em **Para serviços de IA**. Escolha os que você precisa; o aplicativo procura um servidor que permita acessar todos eles. [Saiba mais](ai-services.pt.md).
- **Proxies gratuitos para outro aplicativo.** Toque em **Mais** e depois em **Proxies gratuitos**. [Saiba mais](find-free-proxies.pt.md#em-um-celular-android).
- **Seu idioma.** O aplicativo fala 18 idiomas e acompanha o idioma do celular. **Mais → Idioma** muda apenas o aplicativo.
- **Conectar automaticamente.** Toque em **Mais** e depois em **Ativar automaticamente**. A página mostra duas etapas nas configurações do Android.
- **Pausar e desativar automaticamente.** Enquanto estiver conectado, toque em **Pausar** para desligar a VPN por 5 ou 15 minutos, ou por 1 hora, e reativá-la automaticamente. Você também pode escolher **Desativar em uma hora**.
- **Botões na notificação.** Enquanto estiver conectado, a notificação mostra **Desconectar**, **Outro servidor** e **Pausar** (15 minutos).
- **Widget na tela inicial.** Adicione o botão 2x1 em **Mais → Ativar automaticamente → Adicionar botão à tela inicial** para ver o estado da VPN e ativá-la ou desativá-la.
- **Países recentes.** Na página inicial, toque na bandeira de um dos três últimos países para se conectar a ele. Mantenha-a pressionada para removê-la.
- **Passar o aplicativo para alguém por perto.** Toque em **Mais** e depois em **Compartilhar o app**. O código precisa de internet no outro celular. Sem internet, use **Compartilhar por Wi-Fi** ou **Enviar como arquivo**.
- **Sempre ocultar seu endereço.** Toque em **Mais** e depois em **Sites que usam a VPN**. Ative **Sempre ocultar meu endereço**. Assim, os sites só abrem por um servidor. Se o Android fechar o aplicativo sozinho, eles voltam a ver seu endereço. Ative **Bloquear conexões sem VPN** nas configurações de VPN do Android para evitar isso.
- **Receber novas versões.** O aplicativo se atualiza sozinho. Às vezes, o Android pede sua confirmação. Tudo fica em **Mais → Atualização**.

**Depois da instalação.** Desfaça a permissão da etapa 2: nas configurações do celular, pesquise “aplicativos desconhecidos”, escolha seu navegador e desative a permissão.

**O que o aplicativo pode fazer.** Câmera: só para ler um código, e o Android pergunta antes. Instalar aplicativos: só as atualizações dele mesmo. Ele não pede contatos, localização, arquivos nem mensagens.

## Se não funcionar

- **O celular avisa sobre o arquivo.** “Desenvolvedor desconhecido” é um aviso comum para aplicativos de fora da loja. Se o celular disser que há um vírus ou que o aplicativo é perigoso, pare e não desative a proteção.
- **O arquivo não instala.** Nas configurações, abra **Sobre o telefone** e confira se você tem Android 10 ou mais recente.
- **“Ainda não foi possível conectar”.** Toque em **Tentar de novo**. Se aparecer **Escolher outra rede**, tente essa opção.
- **Um site não abre.** Toque em **Mais**, depois em **Um site não abre?**. Digite o endereço.
- **Outra VPN está ativa.** O Android permite usar uma por vez. Desative a outra.
- **Só alguns sites abrem, como os bancos.** Leia [só sites permitidos abrem](allowed-sites-only.pt.md).

## Para quem entende do assunto

- **Mudar o endereço automaticamente.** Em **Mais → Trocar endereço automaticamente**, escolha 10, 30 ou 60 minutos. O aplicativo procura outro servidor enquanto mantém a conexão e só muda quando ele funciona.
- **Seu próprio servidor.** O campo em **Mais → Meu servidor ou proxy** também aceita links como `vless://…`. [Seu próprio servidor](i-have-a-key.pt.md).
- **Seus servidores do computador.** No computador, pressione **Todos os métodos e ajustes**, depois **Conectar um celular, uma TV, um console ou um roteador**, escolha **Android** e aponte a câmera para o código: ele instala o aplicativo. Pressione **O aplicativo está instalado**. No próprio aplicativo, leia o próximo código com seus servidores: **Mais → Meu servidor ou proxy → Escanear um código QR**.

Não deu certo? Pergunte a uma IA ou escreva para o [suporte do projeto](https://github.com/DavidVoitenko/proxy-workbench/discussions).
