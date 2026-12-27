---
layout: guide
lang: pt
title: "Seu iPhone: uma maneira que serve"
description: "Responda no máximo três perguntas curtas e veja uma maneira clara de abrir sites bloqueados no iPhone ou iPad, com todos os passos."
entrance: open
order: 2.5
styles:
  - iphone.css
scripts:
  - iphone.js
---

# Seu iPhone: uma maneira que serve

[English](iphone.md)

Não temos um app próprio na App Store. Adicione nosso perfil ao app gratuito sing-box ou use a VPN do aparelho. Não nos responsabilizamos pelos servidores de terceiros.

[sing-box · Perfil com opções](iphone-auto-switch.pt.md) · [Sem aplicações nem App Store](iphone-built-in-vpn.pt.md) · [Adicionar o Proxy Workbench à Tela de Início](iphone-home-screen.pt.md)

<div class="caution iphone-intro-caution" role="note"><p><strong>Sobre servidores grátis:</strong> desconhecidos os mantêm e veem quais sites você abre. Não abra seu banco nem digite senhas por servidores grátis.</p></div>

<div class="iphone-stage" data-cable-home data-progress-tpl="Pergunta {done} de {total}" data-done-label="Seu caminho está pronto" data-next-tpl="Testar {way}" data-announce-tpl="Caminho recomendado: {way}" data-reset-announce="Respostas limpas. Comece pela primeira pergunta." markdown="1">
<section class="iphone-picker plate" aria-label="Escolha uma maneira para o seu iPhone" hidden markdown="0">
    <div class="iphone-bar">
      <div class="iphone-progress">
        <span class="iphone-dots" aria-hidden="true">
          <i class="lamp"></i>
          <i class="lamp"></i>
          <i class="lamp"></i>
        </span>
        <span class="iphone-progress-text">Pergunta 1 de 2</span>
      </div>
      <button type="button" class="station iphone-reset" hidden>Recomeçar</button>
    </div>

    <fieldset class="iphone-q" data-question="pc">
      <legend><i class="lamp" aria-hidden="true"></i><span>Você tem um computador por perto?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Sim</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Não</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="key" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>Você tem sua própria chave ou servidor?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="yes" aria-pressed="false">Sim</button>
        <button type="button" class="station" data-value="no" aria-pressed="false">Não</button>
        <button type="button" class="station" data-value="idk" aria-pressed="false">Não sei o que é isso</button>
      </div>
    </fieldset>

    <fieldset class="iphone-q" data-question="open" hidden>
      <legend><i class="lamp" aria-hidden="true"></i><span>O que você quer abrir?</span></legend>
      <div class="iphone-keys well">
        <button type="button" class="station" data-value="browser" aria-pressed="false">Sites no navegador</button>
        <button type="button" class="station" data-value="apps" aria-pressed="false">Todos os aplicativos</button>
      </div>
    </fieldset>

    <p class="iphone-prompt">Toque em uma resposta acima para ver o próximo passo.</p>
    <i class="iphone-cable-out" data-cable="down 34" aria-hidden="true"></i>
</section>

<span class="site-hidden iphone-live" role="status" aria-live="polite"></span>

<div class="iphone-ways" markdown="1">
<section class="iphone-way" id="hiddify" data-short="Hiddify com nossa lista" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Melhor opção para você</span></p>

## Hiddify com nossa lista em um toque

Isso funciona para todos os aplicativos do iPhone ou iPad, sem precisar de computador. Você instala um app grátis da App Store e adiciona nossa lista aberta de servidores (verificada a cada 3 horas).

1. Instale o **Hiddify Proxy & VPN** pela [App Store](https://apps.apple.com/app/id6596777532), desenvolvedor Holistic Resilience. É grátis e exige iOS ou iPadOS 15.5 ou mais recente.
2. Abra o Hiddify. Na primeira vez, escolha o país onde você está agora em **Região** (Region), ou **Outro** (Other) se não estiver lá, e toque em **Começar** (Start).
3. No iPhone, toque no botão de um toque abaixo para adicionar nossa lista completa de servidores (ou abra a [página de servidores](https://proxyworkbench.com/servers.pt.html) e toque em **Hiddify** na linha de qualquer país, menos o seu). Permita abrir o Hiddify.

   <p class="actions"><a class="button" href="hiddify://import/https://raw.githubusercontent.com/DavidVoitenko/proxy-workbench/servers/fresh.txt">Adicionar nossa lista ao Hiddify</a></p>

4. O Hiddify pergunta **Adicionar perfil?** (Add profile?). Toque em **OK** e espere a lista ser adicionada.
5. Toque no botão redondo grande **Toque para conectar** (Tap to connect). O Hiddify escolhe o servidor mais rápido sozinho.
6. O iPhone pergunta sobre uma configuração de VPN: toque em **Permitir** e digite a senha do iPhone. Você faz isso só uma vez.
7. Espere aparecer **Conectado** (Connected) e abra o site ou app que precisa.

Se um site ainda não abrir, o Hiddify pode ter escolhido um servidor no seu próprio país: toque no cartão do servidor abaixo do botão grande e escolha um servidor em outro país.

Se o link de um toque não fizer nada, abra a [página de servidores](https://proxyworkbench.com/servers.pt.html), toque em **Copiar link** (ou segure e copie o link **espelho** ao lado), depois no Hiddify toque em **+** no canto superior direito e em **Área de transferência** (Clipboard). Para pegar uma lista atualizada depois, toque no botão com duas setas no cartão do perfil. Outras pessoas fazem o Hiddify, e este projeto não o controla.

<div class="caution" role="note"><p>Desconhecidos mantêm esses servidores grátis e veem quais sites você abre. Não digite senhas nem abra o banco por eles.</p></div>

Mais detalhes: [VPN grátis no iPhone sem computador](iphone-without-computer.pt.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Não funcionou?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Testar a próxima maneira</button>
    <button type="button" class="station iphone-prev" hidden>Maneira anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.pt.html" hidden>Abrir o guia de ajuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="karing" data-short="Karing" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Melhor opção para você</span></p>

## Karing (o segundo app quando o Hiddify não funciona)

Use o **Karing** se o Hiddify não aparecer na sua App Store, não conectar ou se você quiser a automação do app Atalhos do iPhone abaixo. O Karing é grátis (desenvolvedor Supernova Nebula LLC, iOS ou iPadOS 15.0 ou mais recente).

1. Instale o [Karing](https://apps.apple.com/app/id6472431552) pela App Store.
2. Abra a [página de servidores](https://proxyworkbench.com/servers.pt.html) no iPhone e toque em **Copiar link** na linha do país desejado (evite o seu próprio país). Se o GitHub não abrir, segure o dedo no link **espelho** ao lado e copie-o no lugar.
3. Abra o Karing e toque em **Aceitar e Continuar** (Accept & Continue). Escolha seu idioma e toque em **Seguinte** (Next) no canto superior direito. Em **País ou Região** (Country Or Region), escolha onde você está agora. Toque em **Seguinte** e depois em **Concluído** (Done) na última tela sem mudar mais nada. O menu para adicionar a lista abre sozinho.
4. Toque em **Importar da Área de Transferência** (Import From Clipboard) e permita colar se o iPhone pedir.
5. Na tela **Adicionar Link de Perfil** (Add Profile Link), o endereço já está preenchido. Se **Observação** (Remark) estiver em branco, digite qualquer nome ali. Toque na marca de verificação no canto superior direito, espere aparecer **Adicionado com sucesso** (Added successfully) e toque em **Ok**.
6. Toque na seta no canto superior esquerdo para voltar à tela principal e depois no botão redondo com o escudo vermelho embaixo. Quando o iPhone perguntar sobre uma configuração de VPN, toque em **Permitir** e digite sua senha.
7. Quando o escudo ficar verde, abra o site ou app que precisa.

Para desligar a VPN, toque no mesmo escudo. O Karing atualiza a lista sozinho a cada 12 horas. Para atualizar à mão, abra **Meus Perfis** (My Profiles) e toque na nuvem com uma seta. Confira o nome do desenvolvedor na App Store (Supernova Nebula LLC) para não instalar uma cópia paga parecida.

<div class="caution" role="note"><p>Desconhecidos mantêm esses servidores grátis e veem quais sites você abre. Não digite senhas nem abra o banco por eles.</p></div>

Mais detalhes: [VPN grátis no iPhone sem computador](iphone-without-computer.pt.md#se-o-hiddify-não-estiver-na-sua-app-store).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Não funcionou?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Testar a próxima maneira</button>
    <button type="button" class="station iphone-prev" hidden>Maneira anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.pt.html" hidden>Abrir o guia de ajuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="own-key" data-short="sua própria chave" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Melhor opção para você</span></p>

## Sua própria chave ou servidor

Se você já tem um link de servidor (`vless://`, `vmess://`, `ss://`, `trojan://`, `hysteria2://`, `tuic://`, `anytls://`, `wireguard://`) ou uma assinatura `https://`, adicione direto no iPhone. Funciona sem computador e continua funcionando fora de casa.

1. Copie a linha inteira, da primeira letra à última.
2. Instale o **Hiddify Proxy & VPN** pela [App Store](https://apps.apple.com/app/id6596777532) (desenvolvedor Holistic Resilience). Se não estiver na sua App Store, instale o [Karing](https://apps.apple.com/app/id6472431552) (desenvolvedor Supernova Nebula LLC).
3. No Hiddify, toque em **+** no canto superior direito e em **Área de transferência** (Clipboard), permitindo colar se pedido. No Karing, abra **Meus Perfis** (My Profiles) ou o menu de adicionar, toque em **Importar da Área de Transferência** (Import From Clipboard), digite um nome em **Observação** (Remark) se estiver vazio e toque na marca de verificação no canto superior direito.
4. Toque no botão grande de conectar (no Karing, o escudo redondo). Quando o iPhone perguntar sobre uma configuração de VPN, toque em **Permitir** e digite sua senha.
5. Abra o site ou app que precisa.

**Tem um proxy pago com usuário e senha, ou prefere que o computador prepare o código QR?** Abra o Proxy Workbench no computador, escolha **Internet**, pressione **Tenho meu próprio proxy**, cole a linha e pressione **Verificar e conectar**. Depois pressione **Todos os métodos e ajustes**, **Conectar um celular, uma TV, um console ou um roteador**, **iPhone e Apple TV** e **Com o meu servidor**. Escaneie o código com a câmera do iPhone e siga a página.

Mantenha seu link privado: qualquer pessoa que o tenha pode usar o seu servidor. A empresa de hospedagem ou o vendedor do proxy vê para onde o tráfego vai. Guias: [Conectar seu próprio servidor](i-have-a-key.pt.md) · [Conectar pelo meu próprio proxy](own-proxy.pt.md) · [Configurar seu próprio servidor](own-server.pt.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Não funcionou?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Testar a próxima maneira</button>
    <button type="button" class="station iphone-prev" hidden>Maneira anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.pt.html" hidden>Abrir o guia de ajuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="wifi" data-short="computador no mesmo Wi-Fi" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Melhor opção para você</span></p>

## Pelo computador no mesmo Wi-Fi (um código QR)

Você não precisa de nenhum app no iPhone. O computador fica ligado e compartilha a conexão VPN com o Safari e a maioria dos apps pelo Wi-Fi de casa. Ainda não tem o Proxy Workbench? [Baixe para o seu computador](https://proxyworkbench.com/download.pt.html).

1. No computador, abra o Proxy Workbench, escolha **Internet**, pressione **Conectar** e espere aparecer **Você está conectado**.
2. Pressione **Todos os métodos e ajustes**, depois **Conectar um celular, uma TV, um console ou um roteador**, **iPhone e Apple TV** e **Sem aplicativos, por este Wi-Fi**. Aparece um código QR.
3. Aponte a câmera do iPhone para o código e abra a página. Nessa página, toque em **Copiar o endereço**.
4. No iPhone, abra **Ajustes → Wi-Fi** e toque no “i” ao lado da sua rede.
5. Bem embaixo, abra **Configurar Proxy**, escolha **Automático**, cole o endereço em **URL** e toque em **Salvar**.
6. Volte à página no celular e toque em **Verificar**.

**É bom saber:** chamadas, jogos, e-mail e alguns mensageiros passam direto sem usar o computador (o Telegram tem o próprio botão na mesma página). Até 8 aparelhos podem se conectar ao mesmo tempo. Se o computador desligar ou perder a conexão por cerca de um minuto e meio, o iPhone volta em silêncio para a internet direta. **Quando terminar, volte Configurar Proxy para Desativado** para os sites não travarem com o computador desligado.

<div class="caution" role="note"><p>Se o computador usar servidores grátis, desconhecidos os mantêm e veem quais sites você abre. Não digite senhas nem abra o banco por eles.</p></div>

Mais detalhes: [Conectar um iPhone: três maneiras](phone-iphone.pt.md#2-sem-aplicativos-usando-este-wi-fi).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Não funcionou?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Testar a próxima maneira</button>
    <button type="button" class="station iphone-prev" hidden>Maneira anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.pt.html" hidden>Abrir o guia de ajuda</a>
  </div>
</div>
</section>

<section class="iphone-way" id="home-gateway" data-short="o gateway doméstico" markdown="1">
<i class="iphone-cable-in" data-cable="down 34" aria-hidden="true"></i>
<p class="iphone-way-badge"><i class="lamp is-on" aria-hidden="true"></i><span>Melhor opção para você</span></p>

## O gateway doméstico (todos os apps, nenhum app no iPhone)

Isto é para um computador Linux que fica ligado em casa e conectado ao roteador por cabo Ethernet (um NAS, Raspberry Pi ou mini computador com Docker; veja os [requisitos](home-gateway.pt.md#vai-servir-para-mim)). Wi-Fi no computador Linux não funciona, e o Docker no Windows e no Mac não consegue dar ao contêiner um endereço próprio na rede doméstica. Nada é instalado no iPhone, e o tráfego IPv4 de todo app passa pelo gateway enquanto você estiver no Wi-Fi de casa (desative o IPv6 no roteador para nada escapar por fora).

1. Baixe [compose.gateway.yml](../../compose.gateway.yml) para uma pasta na sua máquina Linux.
2. Crie um arquivo `.env` ao lado com os valores do `ip route` (coloque os valores entre aspas simples):

   ```sh
   PW_NET_CARD='eth0'
   PW_NET_SUBNET='192.168.1.0/24'
   PW_NET_ROUTER='192.168.1.1'
   PW_NET_ADDRESS='192.168.1.250'
   PW_VPN_STRANGERS='yes'
   ```

   Tem sua própria chave ou assinatura? Coloque em `PW_VPN_KEY='...'` e remova `PW_VPN_STRANGERS`.
3. Inicie o contêiner: `docker compose -f compose.gateway.yml up -d`.
4. Espere até que `docker compose -f compose.gateway.yml ps` mostre `healthy`.
5. Mostre os números exatos para o seu iPhone:

   ```sh
   docker compose -f compose.gateway.yml exec vpn python -m proxy_workbench.vpn.container steps
   ```

   Se o seu roteador distribuir IPv6, desative o IPv6 antes nas configurações do roteador, senão parte do tráfego passa fora da VPN.

6. No iPhone, abra **Ajustes → Wi-Fi** e toque no “i” ao lado da rede de casa. Abra **Configurar IP**, escolha **Manual**, digite **Endereço IP**, **Máscara de Sub-rede** e **Roteador** da saída acima e toque em **Salvar**. Depois abra **Configurar DNS**, escolha **Manual**, apague as entradas antigas de DNS, adicione o endereço **DNS** da saída e toque em **Salvar**.

Quando sair de casa ou quiser a internet normal de volta, volte **Configurar IP** e **Configurar DNS** para **Automático**. Se nenhum servidor VPN responder, o tráfego IPv4 para em vez de sair direto (com o IPv6 desligado no roteador, nada sai direto).

<div class="caution" role="note"><p>Com <code>PW_VPN_STRANGERS='yes'</code>, desconhecidos mantêm os servidores e veem quais sites você abre (bancos, serviços de pagamento, contas de vendedor e serviços públicos da nossa lista vão direto, a menos que a ocultação de endereço esteja ligada). Não digite senhas nem abra o banco por servidores grátis.</p></div>

Mais detalhes: [VPN para a casa inteira: console, TV, iPhone](home-gateway.pt.md).

<div class="iphone-fallback" hidden>
  <p class="iphone-fallback-label">Não funcionou?</p>
  <div class="iphone-fallback-actions">
    <button type="button" class="station iphone-next">Testar a próxima maneira</button>
    <button type="button" class="station iphone-prev" hidden>Maneira anterior</button>
    <a class="iphone-alt-link" href="it-does-not-work.pt.html" hidden>Abrir o guia de ajuda</a>
  </div>
</div>
</section>
</div>
</div>

<section class="iphone-auto" id="turn-on-by-itself" markdown="1">

## Ligar sozinho

Você pode deixar o iPhone iniciar a VPN quando abrir um app escolhido usando o app **Atalhos** da Apple e o **Karing**. Conecte manualmente dentro do Karing pelo menos uma vez antes para o iOS salvar a configuração de VPN.

1. Abra o app **Atalhos** no iPhone e vá para a aba **Automação** embaixo.
2. Toque em **+** para criar uma nova automação e escolha **App**.
3. Escolha o app desejado, deixe **É Aberto** marcado, selecione **Executar Imediatamente** e toque em **Seguinte**.
4. Toque em **Nova Automação em Branco**, busque **Karing**, adicione a ação de ligar VPN e mude o botão **ON** para ligado.
5. Toque em **OK**. Agora abrir esse app pede ao Karing para conectar. Para desligar a VPN ao sair do app, crie uma segunda automação com **É Fechado** e o mesmo botão desligado.

**Manter conectado o tempo todo (Conectar sob Demanda):** o Karing também aceita o recurso **Conectar sob Demanda** (Connect On Demand) do iOS. Abra **Ajustes → VPN**, toque no “i” ao lado de **Karing** e ative **Conectar sob Demanda** (ou **Always keep connected** dentro do Karing).

**Sobre o Hiddify:** o Hiddify não oferece uma ação no Atalhos do iOS para iniciar a VPN quando um app abre, porque o túnel do iOS começa dentro do próprio app (nos ajustes há apenas **Always-on VPN** para reconectar após uma queda). Se quiser que a VPN inicie ao abrir um app específico, use o **Karing**. Note que em algumas versões do iOS o botão do Karing no Atalhos pode não atualizar o estado: se isso acontecer, ligue o escudo dentro do Karing.

</section>

Mais guias para iPhone: [todos os cinco apps grátis](iphone-apps.pt.md) · [iPhone mais antigo (iOS 12–14)](iphone-old.pt.md) · [início automático no Wi-Fi ou por app](iphone-auto-vpn.pt.md) · [pular a VPN para um app](iphone-exclude-app.pt.md) · [parou após atualizar o iOS](iphone-after-update.pt.md) · [DNS criptografado e proxy no Wi-Fi](iphone-dns-proxy.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
