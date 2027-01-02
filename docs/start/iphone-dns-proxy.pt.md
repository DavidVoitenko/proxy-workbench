---
layout: guide
lang: pt
title: "DNS criptografado em um arquivo e proxy de uma linha no Wi-Fi"
description: "O que o Proxy Workbench já oferece para o iPhone sem app: um perfil de DNS criptografado e um proxy automático de uma linha no Wi-Fi."
entrance: open
order: 14.6
---

# DNS criptografado em um arquivo e proxy de uma linha no Wi-Fi

[English](iphone-dns-proxy.md)

As duas opções já existem no Proxy Workbench e funcionam por meio de um computador no mesmo Wi-Fi: o perfil de DNS criptografado funciona pelo terminal, e o proxy de uma linha no Wi-Fi fica direto no app para computador. Nenhuma das duas substitui uma VPN completa fora do Wi-Fi de casa.

## DNS criptografado em um arquivo (iOS 14 ou mais recente)

Um perfil `.mobileconfig` criptografa as consultas de DNS usando Cloudflare (`cloudflare`), Google (`google`), Quad9 (`quad9`) ou AdGuard (`adguard`). Isso não é uma VPN: apenas oculta consultas de DNS de bloqueios simples e não muda seu endereço IP ([Proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.pt.md)).

1. No terminal do computador, execute:

   ```sh
   proxy-workbench unblock share --dns cloudflare
   ```

   Você pode trocar `cloudflare` por `google`, `quad9` ou `adguard`.
2. Aponte a câmera do iPhone no mesmo Wi-Fi para o código QR e abra a página no **Safari** (outros navegadores não instalam o perfil). O aviso sobre o certificado do computador é esperado: continue só se o endereço conferir.
3. Toque em **Baixar o ajuste** e em **Permitir**.
4. Em até 8 minutos, abra **Ajustes → Perfil Baixado** e toque em **Instalar** ([Apple](https://support.apple.com/102400)).

Para remover o perfil depois, abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo** e toque em **Remover Perfil** ([Apple](https://support.apple.com/guide/personal-safety/ips327569a75/web)). Ainda não há botão no app para computador nem download direto do `.mobileconfig` no site: por enquanto funciona só pelo terminal. Mais detalhes: [Conectar celulares pelo computador](../phone/phones-from-the-computer.md#encrypt-dns-requests-on-my-iphone) (em inglês).

## Proxy de uma linha no Wi-Fi

Isso envia o Safari e a maioria dos apps do iPhone pela conexão do Proxy Workbench no computador, sem instalar nenhum app no iPhone ([Apple](https://support.apple.com/guide/iphone/iphd1cf4268/ios)).

1. No computador, abra **Internet**, clique em **Conectar** e espere aparecer **Você está conectado**.
2. Clique em **Todos os métodos e ajustes → Conectar um celular, uma TV, um console ou um roteador → iPhone → Sem aplicativos, por este Wi‑Fi**. (Terminal: `proxy-workbench unblock share --wifi`.)
3. Leia o código QR no iPhone e toque em **Copiar o endereço**.
4. No iPhone, abra **Ajustes → Wi-Fi**, toque no “i” ao lado da sua rede, abra **Configurar Proxy** na parte inferior, escolha **Automático**, cole o endereço em **URL** e toque em **Salvar**.
5. Volte para a página no celular e toque em **Verificar**.

**Limites:** funciona só enquanto o computador está ligado no mesmo Wi-Fi (não há proxy remoto de uma linha sem um computador por perto). Chamadas, jogos, e-mail e alguns mensageiros não passam pelo computador. Quando terminar, mude **Configurar Proxy** de volta para **Desativado**, senão os sites não carregam quando o computador estiver desligado. Mais detalhes: [Conectar um iPhone: três maneiras](phone-iphone.pt.md#2-sem-aplicativos-usando-este-wi-fi).

Se o computador usa servidores grátis, eles são mantidos por desconhecidos, que veem quais sites você acessa. Não digite senhas nem acesse seu banco por eles.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
