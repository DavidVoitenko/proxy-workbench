---
layout: guide
lang: pt
title: "Compartilhar a VPN do celular com outro celular ou computador"
description: "Envie a VPN do Android para um segundo celular, por cabo USB ou como proxy, e veja três maneiras que funcionam com iPhone."
entrance: open
order: 2.25
---

# Compartilhar a VPN do celular com outro celular ou computador

[English](share-from-phone.md)

Você já tem uma VPN rodando no celular e quer compartilhá-la com um segundo celular ou um computador, ou tentou compartilhar de um iPhone e não funcionou.

## Do Android para um segundo celular

1. No primeiro celular Android, conecte o Workbench VPN por um servidor. O modo direto sem servidor não permite compartilhar.
2. Ligue o ponto de acesso do celular ou conecte os dois celulares na mesma rede Wi-Fi (não use Wi-Fi de convidados).
3. Abra **Mais → Compartilhar VPN** e toque em **Ativar**. Aparecem um código QR, **Endereço** e **Porta** (normalmente `8899`).
4. No segundo celular, escaneie o código QR:
   - Android com Workbench VPN: toque em **Conectar por este celular**. Todos os apps passam pelo primeiro celular, incluindo chamadas e jogos por UDP quando o servidor oferece suporte a UDP.
   - iPhone: abra a página de configuração, copie o endereço `/proxy.pac`, depois abra Ajustes → Wi-Fi → i → Configurar Proxy → Automático e cole em URL (ou digite **Endereço** e **Porta** manualmente).
   - Android sem o app: abra as configurações dessa rede Wi-Fi, escolha proxy manual e digite **Endereço** e **Porta**.
5. Tente abrir um site no segundo celular. Toque em **Sim, permitir** no primeiro celular Android e recarregue a página no segundo.

Com proxy manual ou `/proxy.pac`, os apps que ignoram o proxy podem mostrar o seu endereço. Restaure os ajustes de proxy anteriores quando terminar.

## Do Android para um computador por USB ou Wi-Fi

O [ponto de acesso e o vínculo USB padrão do Android](https://support.google.com/android/answer/9059108) ignoram os apps de VPN ([VpnService](https://developer.android.com/reference/android/net/VpnService)). Use **Compartilhar VPN** no lugar:

1. Conecte o Workbench VPN por um servidor no celular Android.
2. Para cabo USB (Windows, Linux ou macOS quando Ethernet USB for aceito), conecte um cabo de dados e ative o vínculo USB nas configurações de rede do Android antes. Sem fio, ligue o ponto de acesso ou use o mesmo Wi-Fi.
3. Abra **Mais → Compartilhar VPN** e toque em **Ativar**. O app mostra o **Endereço** local, a **Porta** (normalmente `8899`) e o link `/proxy.pac`.
4. No computador, configure essa URL `/proxy.pac` ou o proxy HTTP/HTTPS manual com **Endereço** e **Porta** (usuário e senha em branco): Windows (Configurações → Rede e Internet → Proxy), macOS (Ajustes do Sistema → Rede → Detalhes… → Proxies), configurações de rede do Linux ou em um único programa.
5. Abra qualquer site no computador e toque em **Sim, permitir** no celular Android.

Só os apps que usam o proxy mandam tráfego TCP pelo celular. Jogos que usam UDP e apps que ignoram o proxy podem mostrar o seu endereço. Restaure o ajuste de proxy anterior ao terminar. Se o compartilhamento parar, o celular tenta retomá-lo assim que a VPN voltar. Um novo endereço de ponto de acesso pode exigir uma nova aprovação.

## Três maneiras se você tem um iPhone

O [Acesso Pessoal](https://support.apple.com/en-us/111785) do iOS compartilha os dados móveis direto e não passa apps de VPN de terceiros para outros aparelhos. Em vez disso, use uma destas três maneiras:

1. Ligue o Acesso Pessoal no iPhone só para internet e rode o [Proxy Workbench no computador](connect.pt.md) ou o [Workbench VPN no Android](phone-android.pt.md).
2. Rode o [Proxy Workbench em um computador](phone-iphone.pt.md) no mesmo Wi-Fi e compartilhe a VPN para o iPhone e outros aparelhos (ou use um [gateway doméstico no Linux](home-gateway.pt.md)).
3. Configure uma conexão com o [seu próprio servidor](i-have-a-key.pt.md) em um [roteador](home-router.pt.md) e teste a conexão em cada aparelho.

## Se não funcionou

- O celular Android não pede permissão. Ligue o vínculo USB ou o ponto de acesso antes de tocar em **Ativar**, e evite redes Wi-Fi de convidados que isolam os aparelhos.
- Sem internet depois de parar. Restaure os ajustes de proxy anteriores no segundo celular ou no computador.
- Nota de privacidade. Não digite senhas nem acesse o banco pelos servidores grátis de desconhecidos ([É seguro?](is-it-safe.pt.md)).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
