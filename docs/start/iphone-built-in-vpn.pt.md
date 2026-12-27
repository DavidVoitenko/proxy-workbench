---
layout: guide
lang: pt
title: "VPN nativa do iPhone: o que ela faz e o que não faz"
description: "Por que os Ajustes do iPhone aceitam seu próprio servidor IKEv2, mas não VLESS, WireGuard nem listas abertas."
entrance: open
order: 14.9
---

# VPN nativa do iPhone: o que ela faz e o que não faz

[English](iphone-built-in-vpn.md)

Você quer uma VPN no seu iPhone usando apenas a seção nativa **Ajustes → VPN** da Apple ou um perfil `.mobileconfig`, sem instalar nenhum aplicativo da App Store.

## VPN Gate

Pessoas que não conhece gerem estes servidores. Podem ver e registar os endereços dos sites. O L2TP/IPsec usa encriptação antiga e uma chave partilhada conhecida por todos.

[Sem aplicações nem App Store](https://proxyworkbench.com/iphone.pt.html#builtin) · Ver última verificação

Veja a data. A lista não se atualiza sozinha. Descarregue o perfil no Safari, abra-o e toque em Permitir. Nas Definições, abra Perfil descarregado. Não tem assinatura. Antes de instalar, confirme que só contém ligações VPN Gate, sem certificados nem gestão do dispositivo.

Em Geral → VPN e gestão de dispositivos → VPN, escolha um servidor e ative a VPN. Se a ligação cair, os dados podem passar fora da VPN. Escolha outro servidor manualmente. Para apagar todas as entradas, abra Proxy Workbench · VPN Gate e toque em Remover perfil.

Em [VPN Gate](https://www.vpngate.net/en/), escolha um servidor L2TP/IPsec e leia as condições do operador. Na lista de VPN, adicione uma configuração L2TP, introduza o endereço do servidor e os [dados de acesso](https://www.vpngate.net/en/howto_l2tp.aspx). Escolha se quer enviar todo o tráfego pela VPN e guarde as alterações.

## IKEv2

[Servidor IKEv2 próprio para dispositivos Apple](iphone-own-server.pt.md)

**Celular e outros dispositivos → iPhone e Apple TV → VPN integrada**

Para seu próprio servidor, recomendamos a VPN integrada. Depois da configuração, você não precisará mais deste computador. Use apenas um perfil do seu servidor. Confira o endereço e os certificados antes de instalar. Escolha um perfil IKEv2 em formato XML de até 256 KB.

**Mostrar código QR** · Um único download na rede de casa em até 5 minutos. Não mostre o código a outras pessoas. Abra o link do código no Safari na mesma rede. Se aparecer um aviso, compare o endereço e a impressão digital do certificado. Permita o download. Em até 8 minutos, acesse Ajustes → Perfil Baixado → Instalar.

**Cancelar download** · [sing-box](iphone-auto-switch.pt.md)

- **O que ela faz:** conecta ao **seu próprio servidor IKEv2** (por exemplo, strongSwan) adicionado manualmente ou por um perfil `.mobileconfig`, com criptografia moderna (como AES-256-GCM e SHA2-256), nome de usuário e senha (EAP), certificado ou segredo compartilhado, MOBIKE e regras sob demanda. O iPhone também aceita um perfil `.mobileconfig` para DNS criptografado (`proxy-workbench unblock share --dns`), embora o DNS sozinho não seja uma VPN.
- **O que ela não faz:** o cliente nativo da Apple não suporta `VLESS`, `VMess`, `Trojan`, `Shadowsocks`, `Hysteria 2`, `TUIC` nem `WireGuard`.

1. Se você já tem o seu próprio servidor IKEv2, abra **Ajustes → Geral → VPN e Gerenciamento de Dispositivo → VPN → Adicionar Configuração de VPN**, escolha **IKEv2**, preencha Servidor, ID Remoto, ID Local e seu login ou certificado, e ative a conexão.
2. Se o seu servidor IKEv2 fornece um arquivo `.mobileconfig`, abra-o no **Safari** (outros navegadores apenas salvam o arquivo), toque em **Permitir** e, em até 8 minutos, abra **Ajustes → Perfil Baixado → Instalar** ([Apple](https://support.apple.com/102400)).
3. Para usar nossa lista aberta de servidores ou uma chave VLESS, Trojan, Shadowsocks ou WireGuard no iPhone sem computador, instale um aplicativo gratuito da App Store: veja [Seu iPhone: uma maneira que serve](iphone.pt.md) e [Cinco aplicativos grátis para iPhone](iphone-apps.pt.md).
4. Se não puder instalar aplicativos e tiver um computador no mesmo Wi-Fi, use o proxy de uma linha no Wi-Fi ou o perfil de DNS criptografado: veja [DNS criptografado e proxy no Wi-Fi](iphone-dns-proxy.pt.md).

## Se não funcionou

- **O IKEv2 nativo fica em Conectando ou cai.** A rede pode bloquear IKEv2 (UDP 500/4500) ou o servidor usa cifras antigas removidas em versões mais novas do iOS. Mude para um protocolo disfarçado no [Hiddify ou Karing](iphone.pt.md).
- **O `.mobileconfig` baixado sumiu.** Instale-o em até 8 minutos em **Ajustes → Perfil Baixado**. Remova perfis antigos em **Ajustes → Geral → VPN e Gerenciamento de Dispositivo**.
- **Não sabe qual opção serve para o seu iPhone.** Responda a três perguntas rápidas em [Seu iPhone: uma maneira que serve](iphone.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
