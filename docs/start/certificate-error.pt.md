---
layout: guide
lang: pt
title: "Erro de certificado: interceptação ou rede normal?"
description: "O que conferir quando o navegador avisa sobre um certificado, para diferenciar fraude de relógio errado, Wi-Fi ou rede do trabalho."
entrance: both
order: 2.5
---

# Erro de certificado: interceptação ou rede normal?

[English](certificate-error.md)

Seu navegador avisa sobre o certificado de um site ou diz que a conexão não é particular, e você precisa saber se é seguro continuar.

1. Pare e não clique para avançar. Nunca digite senhas, dados de cartão nem códigos em uma página com aviso de certificado.
2. Confira a data e a hora do aparelho. Relógio ou fuso horário errados fazem certificados válidos parecerem vencidos ou ainda inválidos ([ajuda do Chrome](https://support.google.com/chrome/answer/6098869), [ajuda do Firefox](https://support.mozilla.org/kb/troubleshoot-security-error-codes-secure-websites)). Ative o ajuste automático de hora e recarregue a página.
3. Confira Wi-Fi público e servidores de desconhecidos. Em hotel ou café, conclua primeiro a página de login da rede. Se houver um servidor gratuito ou proxy ativo, desconecte ou troque de servidor. Leia sobre [verificações de certificado](../vpn/certificate-errors.md) e como o aplicativo lida com servidores públicos ([Proteção contra servidores de desconhecidos](../vpn/strangers-servers.md)).
4. Confira rede do trabalho ou antivírus que analisa HTTPS. Abra os detalhes do aviso para ver o emissor do certificado e pergunte ao administrador de TI. Para testar seu próprio serviço HTTPS interno no Proxy Workbench, aprove apenas o certificado raiz verificado por SHA-256 do administrador para esse único site ([CA corporativa para um serviço](../gateway/personal-ca.md), [CA corporativa](../gateway/corporate-ca.md)).
5. Espere um aviso local durante a transferência por Wi-Fi sem internet. Ao receber o aplicativo com [Passar o aplicativo sem internet](without-internet.pt.md), o navegador avisa porque a página vem do aparelho da outra pessoa. Use apenas um código QR mostrado por alguém de confiança. Confira o endereço na tela dessa pessoa antes de digitar o número.
6. Veja se só um site falha em redes diferentes. Se outros sites HTTPS abrem normalmente, o dono do site pode estar com o certificado vencido ou mal configurado.

## Se não funcionou ou você já continuou

Desconecte de servidores de desconhecidos e volte à sua conexão normal ou ao [seu próprio servidor](own-server.pt.md). Se você digitou uma senha ou número de cartão depois de um aviso, siga os passos de recuperação em [É seguro?](is-it-safe.pt.md).

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
