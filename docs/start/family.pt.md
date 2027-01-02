---
layout: guide
lang: pt
title: "Família e amigos"
description: "Um único link para celular, tablet e computador. Aceite o link apenas de pessoas de confiança."
entrance: open
order: 15.5
---

# Família e amigos: link, ajuda e servidores encontrados

[English](family.md)

O painel **Família e amigos** reúne ferramentas para ajudar pessoas de confiança. No computador, abra **Internet**, escolha **Todos os métodos e ajustes** e pressione **Família e amigos**. No Android, abra **Mais** → **Ajuda** → **Família e amigos**.

Nada passa por um servidor do projeto. Os links carregam os dados do servidor dentro deles, e você sempre vê o que vai mudar antes de adicionar qualquer coisa.

## Adicionar um link de alguém de confiança

1. Cole o link no campo de entrada ou pressione **Abrir arquivo com o link** para escolher um arquivo `.txt`.
2. Pressione **Ver o que vai mudar**. O app verifica o link, ignora servidores já salvos e não altera seus ajustes de proteção.
3. Confira o endereço e pressione **Adicionar à minha lista**. A VPN não se conecta nem liga sozinha.
4. Mudou de ideia? Desconecte a VPN se estiver ligada e pressione **Desfazer inclusão** em até 10 minutos. O servidor adicionado é removido de **Meus servidores**.

No celular ou tablet Android a ordem é a mesma. Escaneie o código ou cole o link, confira o que foi encontrado e pressione **Adicionar e conectar**. Para desfazer, desconecte a VPN, abra **Família e amigos** e pressione **Desfazer inclusão**. Isso funciona por 10 minutos enquanto o sistema mantiver o app aberto. Os servidores adicionados depois continuam lá.

No Android, siga [o guia para Android](phone-android.pt.md). No iPhone, siga [o guia para iPhone](phone-iphone.pt.md). Se não houver internet para baixar o app, veja [como passar o app sem internet](without-internet.pt.md).

## Compartilhar um servidor ou enviar outro para substituí-lo

Abra **Compartilhar um servidor ou enviar outro para substituí-lo** dentro de **Família e amigos**:

- Para um servidor pessoal que você pode compartilhar, escolha-o na lista e pressione **Criar um link e um código QR**. Você pode usar **Copiar link** ou **Salvar arquivo**. Só são aceitos servidores criptografados em protocolos compatíveis com endereços públicos.
- Para um servidor doméstico compartilhado com chaves e limites separados, primeiro pressione **Compartilhar minha internet** (veja [como compartilhar sua internet](help-relatives.pt.md)). Volte para **Família e amigos**, escolha um convidado na lista e veja ou altere os limites dele em **Alterar os limites deste convidado**. Quando o endereço da sua casa mudar, envie para todos [uma mensagem com o novo endereço](#passar-todos-para-um-novo-endereço-com-uma-só-mensagem). Não é preciso mandar novos convites.
- Errou os limites? **Voltar aos limites anteriores** funciona por 10 minutos e restaura o prazo anterior. O tráfego do convidado continua contabilizado.

O link, o código QR e o arquivo contêm a chave. Envie-os apenas em particular.

## Passar todos para um novo endereço com uma só mensagem

O endereço ou a porta de casa pode mudar, e então os convites antigos param de funcionar. Você não precisa distribuir convites novos.

1. Quem compartilha abre **Compartilhar um servidor ou enviar outro para substituí-lo** e pressiona **Criar uma mensagem com o novo endereço**. O compartilhamento precisa estar ligado nesse momento.
2. O app mostra quantos convidados podem usar a mensagem e quantos precisam de um novo convite. Você pode enviar o texto, o código QR ou o arquivo em um grupo.
3. Cada convidado cola a mensagem inteira em **Família e amigos** e pressiona **Ver o que vai mudar**. No Android ela pode ser colada ou escaneada. O app mostra o novo endereço.
4. Depois de **Mudar o endereço**, o servidor mantém o lugar na lista, o nome, o acesso e os limites. Se a VPN estiver ligada, ela passa a usar o novo endereço. **Voltar ao endereço anterior** funciona por 10 minutos.

A mensagem é assinada com a chave do servidor, então ninguém pode colocar outro endereço nela. Ela não contém chaves. Só os convidados que ainda têm acesso conseguem ler o endereço. Quem você removeu não consegue abrir uma nova mensagem. Uma mensagem antiga não volta um endereço antigo.

Um novo convite ainda é necessário se você trocou o site de cobertura ou começou com chaves novas. Envie um novo link para convidados que usam outros apps, por exemplo no iPhone: só o Proxy Workbench e nosso app Android entendem essa mensagem. Se a sua casa tem um nome permanente em vez de um endereço, nada precisa mudar.

## Ver os convidados no celular ou tablet

1. No computador, abra **Compartilhar um servidor ou enviar outro para substituí-lo** e pressione **Mostrar os convidados no celular ou tablet**.
2. Conecte o celular ou tablet ao mesmo Wi-Fi de casa e escaneie o código com a câmera. Qualquer aparelho com navegador serve, incluindo iPhone e iPad. O navegador vai avisar sobre o certificado deste computador. Isso é esperado.
3. A página mostra o nome, o tráfego de hoje, o prazo e os limites de cada convidado. Você pode alterar os limites e voltar aos anteriores.

A página abre para um único aparelho e por 15 minutos. Ela não tem chaves, links nem sites visitados. Para fechá-la antes, pressione **Concluir** no celular ou **Desativar** no computador.

## Pedir ajuda

1. Pressione **Pedir ajuda**. O app monta um relatório curto só com contagens e uma categoria fechada. Não há endereços, nomes nem chaves de servidores.
2. Leia o texto e envie você mesmo usando **Copiar relatório** ou **Salvar arquivo**.
3. Quando a pessoa que ajuda enviar um novo link ou arquivo `.txt`, cole ou abra no mesmo painel, confira as mudanças e confirme cada etapa.

## Compartilhar servidores encontrados pelo Wi-Fi de casa

Dois aparelhos seus no mesmo Wi-Fi de casa podem passar um para o outro servidores públicos que funcionaram hoje. Isso funciona entre dois computadores, um computador e um celular Android ou dois celulares. Abra **Família e amigos** e procure **Compartilhar servidores encontrados pelo Wi-Fi de casa**.

1. Os dois aparelhos precisam permitir servidores públicos. Servidores pessoais nunca são enviados. A transferência vai direto pelo Wi-Fi, fora da VPN, e fica indisponível quando ajustes rígidos de proteção estão ligados.
2. No aparelho que tem servidores públicos funcionando, pressione **Compartilhar uma vez**. O acesso fica aberto por 5 minutos para até 8 servidores públicos aprovados em um teste nas últimas 24 horas.
3. Passe o código para o outro aparelho. Um celular escaneia com a câmera. Para um computador, mande o código do celular para você mesmo em qualquer chat e cole. Depois pressione **Receber uma vez e ver a lista**. Cada código funciona uma vez, e a transferência é criptografada.
4. Confira a prévia e pressione **Adicionar à minha lista** se quiser guardar os servidores. Para parar antes, pressione **Desativar** no computador ou **Parar de compartilhar** no celular Android.

Veja o que diferentes donos de servidor podem ver em [como é seguro](is-it-safe.pt.md).

## Se não funcionou

- O link foi recusado. Só é aceito um link criptografado completo de até 2048 caracteres com endereço público. Listas, proxies em texto simples e endereços locais são recusados.
- Compartilhar pelo Wi-Fi de casa está indisponível. Confira se os dois aparelhos estão no mesmo Wi-Fi de casa, permitem servidores públicos e não usam modos rígidos de proteção.
- O código de pareamento parou de funcionar. Os códigos expiram em 5 minutos ou após um uso. Feche a oferta ou pressione **Desativar** e depois pressione **Compartilhar uma vez** de novo.
- A mensagem com o novo endereço não funciona. Cole a mensagem inteira. Se seu acesso terminou ou o dono trocou as chaves, peça um novo convite.
- Não dá para desfazer uma inclusão. Desconecte a VPN primeiro. Desfazer também é ignorado se o servidor foi desativado, substituído ou selecionado depois.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
