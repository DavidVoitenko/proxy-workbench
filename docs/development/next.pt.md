# Roteiro

[English](next.md#en) · [Русский](next.md#ru) · [Українська](next.uk.md) · [Deutsch](next.de.md) · [Español](next.es.md) · [Français](next.fr.md) · [Italiano](next.it.md) · [Polski](next.pl.md) · [Português](next.pt.md) · [Türkçe](next.tr.md) · [日本語](next.ja.md) · [简体中文](next.zh-CN.md)

## O que vem pela frente

O objetivo: **um botão para abrir a internet em todos os aparelhos da casa.** Já temos computadores e celulares Android. Os próximos passos:

| O quê | Por quê | Primeiro passo |
| --- | --- | --- |
| **O celular acompanha o computador** | Um celular basta, sem precisar de computador | Encontrar proxies grátis, sites que precisam abrir, Telegram sem servidor e celulares com processador de 32 bits. |
| **TV** | Abrir vídeos e aplicativos que não estão disponíveis no seu país | Workbench VPN para Android TV e Google TV, com controle pelo controle remoto. Nas outras TVs, usar um roteador ou computador. |
| **PlayStation, Xbox, Nintendo Switch** | Não dá para instalar uma VPN no console | Um computador ou celular compartilha uma rede já protegida. Também vamos testar os jogos: latência, chat de voz e tipo de NAT. |
| **Roteador** | Configurar uma vez para a casa toda funcionar | Um pacote para OpenWrt com o mesmo botão e, depois, para outros roteadores. |
| **Aplicativo próprio para iPhone e Apple TV** | Não precisar procurar aplicativos de outras empresas | Precisamos de uma conta paga de desenvolvedor da Apple. |
| **Extensão para navegador** | Para computadores em que não dá para instalar programas | Chrome, Firefox e Edge, com um botão e uma lista de sites. |
| **Modo de jogo** | Menos latência e voz funcionando | Escolher o servidor pela latência e perda de pacotes, usar UDP e fazer um teste antes de iniciar o jogo. |
| **Lista verificada a cada hora** | Encontrar o primeiro proxy que funciona em segundos | Um servidor do projeto verifica listas públicas e entrega ao aplicativo um resultado assinado. O tráfego de outras pessoas não passa por ele. |
| **Mapa do que funciona em cada lugar** | Saber de antemão o que funciona com a sua operadora | Relatos voluntários sem endereços ou nomes e um resumo por país. |
| **Servidor para a família** | Um servidor para pessoas próximas, sem configuração para elas | Convite por link, limites e um endereço novo se o antigo for bloqueado. |
| **Lojas de aplicativos** | Instalar em uma etapa | F-Droid, Google Play, Microsoft Store e Homebrew. |
| **Auditoria independente de segurança** | Poder confiar com base em uma avaliação | Auditoria externa da VPN e do aplicativo para Android, com relatório público. |

São planos, não promessas: ainda não há datas, e a ordem pode mudar. [Sugira algo ou escolha uma tarefa](https://github.com/DavidVoitenko/proxy-workbench/issues).

## O que estamos terminando agora

[Painel interativo em russo](https://davidvoitenko.github.io/proxy-workbench/roadmap.html) · [Precisa de verificação](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=review) · [Em andamento](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?state=partial) · [VPN](https://davidvoitenko.github.io/proxy-workbench/roadmap.html?list=tunnel)

[Русский](next.md#ru) · [Funções atuais](../program/manual.en.md) · [Download](https://github.com/DavidVoitenko/proxy-workbench#download)

| Área | Próximos passos |
| --- | --- |
| Internet aberta | Testar formas de contornar bloqueios e o assistente para redes que só permitem alguns sites onde há bloqueios reais; reunir relatos sobre as operadoras. |
| Celulares e modems | Testar o aplicativo para Android, o envio de chaves para um iPhone e a troca de endereço do modem em aparelhos reais. |
| Windows, Mac e Linux | Testar o proxy do sistema, o DNS criptografado e o túnel do sistema em vários computadores, inclusive depois de suspender o aparelho ou trocar de rede. |
| Instalação e atualização | Assinar os aplicativos para Windows e Mac e publicar os pacotes no WinGet e no PyPI. |
| Proxies privados e nuvens | Conferir a troca de endereço e o cálculo de custos em contas reais de provedores. |
| Código | Organizar os módulos em pastas sem mudar o comportamento. |

Ainda não há datas de lançamento. Algumas funções já podem ser testadas em certos sistemas. As condições e os resultados dos testes estão na [tabela de requisitos](implementation.ru.md). Ela também identifica separadamente os pedidos adiados e os limites do produto. Ainda não há lançamento previsto para eles.

<details markdown="1">
<summary>Todas as sugestões e os resultados dos testes</summary>

- [Funções principais e instalação](roadmap.ru.md)
- [Integrações, importação e trabalho com provedores](roadmap-2.ru.md)
- [Redes, VPN e dispositivos móveis](vpn-roadmap.ru.md)

</details>
