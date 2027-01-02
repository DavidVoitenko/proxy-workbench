---
layout: guide
lang: pt
title: "É seguro?"
description: "Quem vê os sites que você acessa, o que é seguro fazer pelo servidor de um desconhecido e o que fazer se você já digitou uma senha."
entrance: open
order: 4
---

# É seguro?

[English](is-it-safe.md)

Um servidor de desconhecidos serve para acessar sites e ver vídeos. Não use para senhas, banco, trabalho ou documentos.

Desconhecidos operam os servidores e proxies gratuitos. Não sabemos quem são e não podemos garantir que sejam confiáveis. O aplicativo pega os endereços em listas públicas na internet. Ninguém sabe por que alguém deixa um servidor aberto para todos: até um proxy pode ficar aberto por engano.

## Quem vê o quê

<!-- who-sees -->

| Método | Quem vê os sites que você acessa | Serve para | Não serve para |
| --- | --- | --- | --- |
| **Servidor grátis** | O dono do servidor, que é um desconhecido. Ele também vê seu endereço. | Sites e vídeos sem fazer login | Senhas, banco, trabalho, documentos e torrents |
| **Proxy grátis** | O dono do proxy, que é um desconhecido, e também vê seu endereço. Seu provedor também: a conexão com o proxy geralmente não é criptografada. | Páginas públicas e para ver como um site aparece em outro país | Senhas, banco, trabalho, documentos e torrents |
| **Proxy ou VPN pago** | O vendedor, que também vê seu endereço e geralmente sabe quem pagou. Se o proxy não for criptografado, seu provedor também. | O que você confiaria ao vendedor | Banco e documentos, a menos que você confie no vendedor |
| [**Seu próprio servidor**](own-server.pt.md) | A empresa de hospedagem vê para onde vai o tráfego do servidor e geralmente sabe quem paga. Não há desconhecidos. | Contas, e-mail e tarefas do dia a dia. Um banco pode recusar o endereço de um servidor. | Compartilhar com desconhecidos: tudo o que fizerem vai parecer que foi você |
| **Sem servidor** | Seu provedor, como sempre. | Tudo o que você faz na internet normalmente, inclusive acessar o banco | Esconder seu endereço: os sites veem esse endereço |

Uma chave que alguém publica para todos em um grupo ou canal também é um servidor gratuito: um desconhecido opera esse servidor. O aplicativo não consegue diferenciar essa chave da sua e a trata como se fosse sua.

Uma chave WARP gratuita é diferente: nesse caso, a Cloudflare, uma empresa, ocupa o lugar do dono e também vê seu endereço.

Por que não usar torrents: todos que compartilham o mesmo arquivo veem o endereço do servidor, e o dono recebe as reclamações. Um programa de torrent também pode ignorar a conexão e mostrar seu próprio endereço.

## O que protege você

- **Criptografia dos sites: `https://`.** Com ela, o dono do servidor vê o nome do site, mas não o que você lê e digita. Uma página que o navegador marca como “Não segura” pode ser lida e alterada. Se o navegador avisar sobre o certificado, feche a página.
- **Verificação de certificados.** Antes de conectar, o aplicativo abre um site verdadeiro pelo servidor e verifica o certificado. Ele não usa um servidor que troca o certificado.
- **Páginas sem criptografia.** O aplicativo não deixa passar páginas comuns `http://` pelos servidores e proxies gratuitos que encontra: o dono poderia ler e alterar essas páginas. No celular, você pode permitir isso até se desconectar: **Mais → Para quem entende do assunto → O que está protegido agora**. Páginas assim abrem quando você usa uma chave que adicionou.
- **Dois servidores.** A conexão pode passar por dois servidores, um depois do outro. O primeiro vê seu endereço, mas não os sites; o segundo vê os sites, mas não seu endereço. A conexão fica mais lenta. Isso não ajuda se os dois servidores forem da mesma pessoa ou se o segundo for um proxy sem criptografia. Também há a opção **Selada**, no computador em **Todos os métodos e ajustes → Proteção: normal, selada ou dupla** e no Android em **Mais → Proteção**: um servidor com o Cloudflare WARP atrás dele, para que o dono do servidor não veja os sites que você acessa e a Cloudflare não veja seu endereço. [Saiba mais](../vpn/double-protection.md)

## O que o aplicativo não consegue fazer

- Descobrir quem opera um servidor gratuito e o que essa pessoa registra. A verificação mostra se o servidor funciona, não se é confiável.
- Verificar todos os sites. Um servidor pode falsificar um site que não foi verificado; nesse caso, só o navegador avisa você.
- Cuidar de um proxy que você copiou para outro programa. Essas verificações não funcionam lá.
- Esconder você de um site em que entrou na sua conta.
- Proteger você de vírus em arquivos ou de sites falsos.
- Esconder do seu provedor que você usa uma VPN.

## Se você já digitou alguma coisa usando o servidor de um desconhecido

1. Desconecte. Faça o restante usando sua internet normal. Se o site não abrir, use seu próprio servidor ou uma VPN em que confie.
2. Troque a senha nesse site e em todos os outros em que você usa a mesma senha.
3. Ative a verificação em duas etapas: uma senha e um código.
4. Nas configurações da conta, encerre a sessão nos outros aparelhos.
5. Se você usou um cartão, ligue para o banco pelo número impresso nele.

Se o endereço do site estava correto e o navegador não marcou a página como “Não segura” nem mostrou um aviso, provavelmente ninguém viu a senha. Mesmo assim, é melhor trocá-la.

## O que depende de você

- **A lei.** As leis sobre VPNs e proxies variam de um país para outro. Informe-se sobre as leis locais: você é responsável pelo uso do aplicativo ([VPN é legal onde você mora?](is-vpn-legal.pt.md)).
- **No trabalho.** O uso comercial e interno é permitido pelas nossas licenças; pergunte antes ao administrador de TI ([Posso usar no trabalho?](use-at-work.pt.md)).
- **Sem conta ou anúncios.** O aplicativo não exige cadastro, anúncios nem documentos ([VPN sem cadastro, anúncios ou documento](no-account-no-ads.pt.md)).
- **Servidores de outras pessoas.** Não faça ataques, não envie spam, não tente invadir sistemas nem faça downloads enormes por eles. Outras pessoas também os usam.
- **Sem garantia.** O aplicativo é gratuito e não tem garantia, conforme suas licenças: [para computador](https://github.com/DavidVoitenko/proxy-workbench/blob/main/LICENSE) e [para Android](https://github.com/DavidVoitenko/proxy-workbench/blob/main/native/android-vpn/LICENSE). Esta página não é uma orientação jurídica. [Termos de uso](../terms.md)

## Onde encontrar isso no aplicativo

- **No computador:** **Internet → Todos os métodos e ajustes → É seguro?** O mesmo link fica na pergunta antes dos servidores gratuitos e abaixo da lista de proxies.
- **No celular Android:** **Mais → Ajuda → Quão seguro é?**

## Se ter uma VPN no celular coloca você em risco

No Android, abra **Mais → Um aplicativo que não chama atenção**:

- **Outro ícone e nome.** Escolha Calculadora, Notas, Clima ou Relógio para a tela inicial e Android TV. As notificações ficam neutras e ocultas na tela de bloqueio. O botão nas configurações rápidas e o widget da tela inicial também ficam neutros, ou você pode removê-los. O Android ainda mostra o nome real nas configurações do Android, o ícone VPN na barra de status durante a conexão e a notificação exigida pelo sistema.
- **Bloqueio do aplicativo.** Exija a impressão digital, o rosto, o PIN ou o padrão de desbloqueio do celular ao abrir o aplicativo, imediatamente ou após 1 ou 5 minutos em segundo plano. As páginas nunca aparecem na lista de aplicativos recentes. A conexão, o botão nas configurações rápidas e os botões da notificação continuam funcionando para você nunca ficar sem poder desligar a conexão.
- **Apagar tudo.** Após uma confirmação, apaga do celular todas as conexões, configurações, listas e registros salvos e fecha o aplicativo como após a instalação.

Não sabe do que precisa? [Proxy, VPN, Tor ou DNS](vpn-proxy-tor-dns.pt.md). Quer se livrar de uma VPN? [Desative ou remova](turn-off-vpn.pt.md) e [cancele o pagamento](cancel-vpn-subscription.pt.md).

Prefere não usar servidores de desconhecidos? Use [um proxy ou uma VPN de alguém em quem confia](i-have-a-key.pt.md) ou configure [seu próprio servidor](own-server.pt.md). A página [Privacidade](../privacy.md) informa quais endereços o aplicativo consulta.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
