---
layout: guide
lang: pt
title: "Extensão de navegador com um botão"
description: "Carregue a extensão no Chrome, Edge, Brave, Opera ou Firefox para encaminhar somente este navegador por proxies grátis verificados, pelo seu proxy ou pelo gateway local."
entrance: open
order: 12
---

# Extensão de navegador com um botão

[English](extension.md)

A extensão serve para um computador onde não é possível instalar nada. Ela muda o endereço usado somente por este navegador e não precisa de permissões de administrador.

**O botão de que você precisa: Conectar**

## Baixe o arquivo compactado

- Para Chrome, Edge, Brave e Opera: [proxy-workbench-extension-chrome.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-chrome.zip)
- Para Firefox 109 ou mais recente, incluindo o Firefox 115 ESR, baixe [proxy-workbench-extension-firefox.zip](https://proxyworkbench.com/assets/extension/proxy-workbench-extension-firefox.zip).

As lojas dos navegadores ainda não têm a extensão, então carregue-a manualmente. Você não precisa de Python nem de outro programa. Se o download não começar, pegue os mesmos arquivos [no GitHub](https://github.com/DavidVoitenko/proxy-workbench/tree/main/docs/assets/extension).

## Instalar no Chrome, Edge, Brave e Opera

1. Descompacte o arquivo compactado em uma pasta que ficará no lugar, por exemplo, nos seus documentos. O navegador lê a extensão dali, então não exclua nem mova a pasta.
2. Abra a página de extensões: `chrome://extensions`, `edge://extensions`, `brave://extensions` ou `opera://extensions`.
3. Ative o **Modo do desenvolvedor**.
4. Clique em **Carregar sem compactação** e escolha a pasta que contém `manifest.json`.
5. Fixe o Proxy Workbench na barra de ferramentas.

Uma nova versão não chega sozinha. Baixe o arquivo compactado novamente, substitua os arquivos na mesma pasta e clique na seta redonda no cartão da extensão.

### Outros navegadores para computador

| Navegador | O que você precisa |
| --- | --- |
| Edge | Arquivo do Chrome, modo do desenvolvedor em `edge://extensions`. |
| Opera | Arquivo do Chrome, `opera://extensions`. Confira o acesso aos sites de que precisa. Ferramentas integradas de VPN ou proxy podem bloquear o controle do proxy. |
| Brave | Arquivo do Chrome, `brave://extensions`. Confira qual extensão controla o proxy. |
| Yandex Browser | Teste o arquivo do Chrome em `browser://extensions` se o carregamento por pasta estiver disponível. |
| Vivaldi | Arquivo do Chrome, `vivaldi://extensions`. |
| Safari | Nenhum dos arquivos serve. O Safari precisa de uma versão separada, com outra forma de controlar a rede e assinada pela Apple. |

Versões baseadas no Chrome precisam de Manifest V3 e permissão para controlar o proxy. O login com senha precisa do Chrome 108 ou de um navegador compatível com `webRequestAuthProvider`. Mantenha as proteções do navegador e do administrador ativas se elas impedirem isso.

## Instalar no Firefox

O mesmo arquivo compactado funciona no Firefox 115 ESR em Windows 7, 8 e 8.1 e em Macs mais antigos. O Firefox concede acesso a todos os sites na instalação para que a extensão possa encaminhar as solicitações. Você não precisa liberar o acesso site por site. O proxy fica desligado até você clicar em **Conectar**.

1. Descompacte o arquivo compactado em uma pasta.
2. Abra `about:debugging#/runtime/this-firefox`.
3. Clique em **Carregar extensão temporária** e escolha o arquivo `manifest.json` nessa pasta.

O Firefox mantém uma extensão carregada dessa forma somente até você fechar o navegador. Depois de cada inicialização, carregue `manifest.json` novamente. Isso continuará assim até a extensão chegar à loja.

Para atualizar, desconecte, substitua os arquivos na mesma pasta e clique em **Recarregar** no cartão da extensão em `about:debugging#/runtime/this-firefox`. Mantenha o mesmo perfil do navegador e deixe a extensão instalada para preservar suas configurações e listas de sites.

## Como usar

1. Clique no ícone da extensão e escolha uma origem:
   - **Grátis verificados**: proxies HTTP e SOCKS5 verificados a cada três horas pelo GitHub Actions deste projeto, com espelhos de reserva se o endereço principal falhar.
   - **Meu proxy**: host, porta e, se quiser, nome de usuário e senha. Para um proxy com login, clique em **Permitir login no proxy**.
   - **Gateway local**: Proxy Workbench em execução neste computador (`127.0.0.1:8899` por padrão).
2. Para proxies grátis, escolha **País** (inicialmente, **O mais rápido**) e clique em **Conectar**.
3. Antes de usar um proxy grátis pela primeira vez, a extensão mostra um aviso. Leia e clique em **Entendi, conectar**.
4. A extensão verifica os candidatos em ordem, até 12 endereços, com limite de 6 s para cada um, e mostra o andamento: **Verificando proxy 3 de 12**.
5. Quando o selo mostrar **ON**, abra o site. Ao terminar, clique em **Desconectar**.

## Quais sites passam pelo proxy

**Todos os sites** é o padrão. Localhost, endereços privados e entradas em **Ignorar proxy** vão direto. As regras de domínio incluem subdomínios.

**Ao escolher um site, lista ou aba, o resto do tráfego vai direto, sem a proteção deste proxy.** Imagens e vídeos podem usar outros domínios. A verificação de conexão continua usando o proxy. No Chrome, isso inclui todas as solicitações HTTPS para `www.gstatic.com`, pois o navegador oculta o caminho da página.

1. Abra uma página da web comum e clique no ícone da extensão. Selecione **Só este site** para encaminhar o domínio exibido em todas as abas. No Chrome, `activeTab` permite que a extensão leia o endereço da página atual quando você abre a janela dela.
2. No Firefox, **Só esta guia** acompanha a navegação nessa aba. Outras abas e solicitações sem ID de aba vão direto.
3. Confira sua escolha, clique em **Conectar** e recarregue a página. Clique de novo na seleção antes de conectar para cancelá-la. **Desconectar** restaura os ajustes anteriores do navegador. Fechar a aba selecionada também desconecta o proxy.
4. Para uma lista salva, abra **Configurações → Só sites da lista**. Escolha **Vídeo**, **IA**, **Redes sociais** ou serviços individuais. Adicione seus próprios domínios, um por linha, e clique em **Salvar**. As mudanças valem na próxima conexão. Para voltar ao normal, escolha **Todos os sites** e revise as exceções.

## Escolher um país para um site ou aba

Em **Grátis verificados**, clique em **Atualizar lista**. O menu **País** mostra códigos de duas letras ao lado dos nomes. O país reflete a última verificação da lista. A saída pode ter mudado desde então.

1. Abra **Configurações → País por site**. Digite um domínio, um espaço e um código de país. Use uma linha por domínio, até 20 domínios.
2. Clique em **Salvar**. As regras valem na próxima conexão. Elas incluem subdomínios. Um subdomínio mais específico tem prioridade. **Ignorar proxy** tem prioridade sobre ambos.
3. Em **Só sites da lista**, domínios com país também usam o proxy. **Só este site** e **Só esta guia** usam o país principal escolhido. Para remover uma regra, apague a linha dela e salve.
4. O Chrome e o Edge aplicam uma regra de domínio em todas as abas. No Firefox, conecte no modo **Todos os sites**, abra uma aba e clique no ícone da extensão. Escolha **País para esta aba** e recarregue a página. Você pode usar países diferentes para o mesmo site em duas abas.

No Firefox, o selo mostra o código do país escolhido para a aba. As solicitações com o ID dessa aba usam o país dela antes de qualquer regra de site. As exceções continuam valendo. Solicitações sem ID de aba seguem as regras gerais. Escolha **Usar as configurações do site e do navegador** para desfazer a mudança. Fechar a aba ou desconectar também limpa a escolha. Você pode configurar até 20 abas ao mesmo tempo.

O navegador recebe até quatro endereços no mesmo país para um site ou aba. Se eles falharem, a página pode parar de carregar. A extensão não oferece caminho direto nem outro país para essa regra. Se uma nova escolha de aba não tiver endereços, a extensão informa o problema e mantém a escolha anterior.

## Usar o gateway do computador

Se o gateway HTTP já estiver rodando no Proxy Workbench, escolha **Gateway local**, confira o endereço e a porta com o app para computador e clique em **Conectar** na extensão. A extensão não procura nem inicia o app. Altere o país de saída nos ajustes do gateway. Clique em **Desconectar** para voltar às configurações do navegador.

## Como migrar regras do SwitchyOmega ou ZeroOmega

1. Na extensão antiga, escolha “Import/Export -> Make backup”. Guarde esse arquivo em local privado.
2. No Proxy Workbench, escolha **Configurações → Importar regras** e selecione um arquivo `.bak` (JSON schema 2) ou uma lista AutoProxy em UTF-8 ou Base64. Os limites são 1 MiB, 256 perfis e 4096 regras incluindo a lista atual.
3. Confira o modo proposto, os domínios do proxy e as exceções. Entradas ignoradas mostram o número da linha ou do perfil e regra, como `#2/3`. Domínios simples, incluindo `*.example.org`, `||example.org^` e exceções como `@@||example.org^`, são aceitos. Domínios de perfis diferentes passam todos pelo mesmo proxy selecionado. Caminhos, padrões complexos, servidores, senhas, assinaturas e scripts ficam de fora da importação.
4. Clique em **Adicionar à lista**, revise os campos e clique em **Salvar**. Adicionar domínios de proxy seleciona **Só sites da lista**. As entradas existentes continuam lá. **Cancelar** na prévia deixa tudo como está. Depois de salvar, apague as linhas adicionadas e restaure o modo antigo para desfazer a mudança.

## Usar um proxy do Workbench no Omega

Faça primeiro um backup do Omega. No app para computador, confira o endereço e a porta do seu gateway HTTP em execução. No SwitchyOmega ou ZeroOmega, crie um perfil “Proxy”, informe HTTP, `127.0.0.1` e essa porta, aplique as mudanças e selecione o perfil. Só uma extensão deve controlar o proxy.

Para o ZeroOmega, você pode [baixar um perfil de gateway](../gateway/omega-profile.md#download-from-desktop) em “Gateway → Ferramentas do desenvolvedor → ZeroOmega”. Escolha manter os ajustes atuais, revise as mudanças e carregue o novo arquivo em “Import/Export -> Restore from file”. Restaurar substitui os ajustes. Para voltar atrás, restaure o backup original e selecione o perfil anterior.

## Senhas de proxy no Chrome

Em **Meu proxy**, escolha HTTP e informe o endereço, a porta, o usuário e a senha. Clique em **Permitir login no proxy**. O acesso a todos os sites permite que o navegador informe pedidos de login de proxy para qualquer destino. A extensão responde apenas ao endereço e à porta do proxy selecionado, uma vez por solicitação. Confira seus dados se for recusado. O Chrome não suporta esse método de login para SOCKS5.

O perfil do navegador salva esses dados. Para manter a senha no app para computador, use **Gateway local** com uma porta local privada que não precise de senha. Mantenha essa porta fechada para outros dispositivos.

## O que os sites veem

Abra **O que os sites veem** para ver o fuso horário e os idiomas do navegador. A extensão não os altera. **Verificar IP e WebRTC** consulta `api64.ipify.org`. O serviço vê o IP da solicitação da página da extensão. No modo de site, lista ou aba, essa solicitação pode ir direto, então a página escolhida pode mostrar outro endereço.

A verificação de WebRTC procura endereços locais sem um servidor externo. O navegador pode mostrar um nome `.local` ou ocultar os endereços. Um resultado vazio não garante proteção. **Limitar WebRTC durante a conexão** controla o ajuste do navegador para todas as abas. Desmarque a caixa para remover a restrição da extensão.

O Firefox também oferece **Desativar o WebRTC durante a conexão. As chamadas podem cair.** Isso afeta todas as abas, incluindo exceções. A opção começa desmarcada. Desmarque-a ou desconecte para restaurar a configuração anterior. Chrome e Edge permitem que a extensão limite o tráfego WebRTC via UDP.

Se o seu navegador não tiver controle de WebRTC, a extensão substitui essa caixa por uma explicação curta.

## O que você precisa saber

- **Só este navegador.** A extensão não muda a rede do computador inteiro e não é uma VPN do sistema. Os outros programas acessam a internet diretamente.
- **Servidores de outras pessoas.** Os proxies grátis pertencem a outras pessoas. O dono vê quais sites você acessa. Não digite senhas nem acesse seu banco por eles.
- **Somente HTTPS.** Só endereços `https://` e `wss://` passam por um proxy grátis. Páginas simples `http://` nos sites selecionados são bloqueadas.
- **WebRTC.** Com a caixa marcada, a extensão define `webRTCIPHandlingPolicy` como `disable_non_proxied_udp`, se o navegador permitir. Se uma política do navegador bloquear essa configuração, o WebRTC ainda pode mostrar seu endereço real.
- **Países na lista.** Os países vêm de `proxies/countries.json` ou de rótulos individuais dos endereços. Só os totais por país não bastam para identificar um proxy no país escolhido.
- **Armazenamento local.** As configurações e regras ficam no navegador. Listas e verificações usam serviços externos.

## Se não funcionou

- **O modo do desenvolvedor não pode ser ativado.** Quem administra este computador proibiu isso, e não é possível carregar a extensão nele.
- **Nenhum proxy funcionando foi encontrado.** A extensão tentou até 12 endereços e desativou o proxy. Tente outro país, clique em **Atualizar lista** ou tente de novo mais tarde.
- **Não foi possível carregar a lista de proxies do GitHub ou dos espelhos.** Esta rede bloqueia o GitHub e os espelhos. Use **Meu proxy** ou **Gateway local**.
- **Um proxy parou de funcionar durante o uso.** A extensão procura um proxy grátis substituto. O selo mostra `...` durante a busca, `ON` quando conectado e `X` se a conexão inicial falhar. Se nenhum substituto funcionar, `STOP` indica que o tráfego do proxy principal está pausado. A extensão tenta de novo a cada minuto. Regras de país e exceções continuam valendo. Clique em **Desconectar** para voltar às configurações do navegador. Seu próprio proxy e o gateway local nunca recorrem a um servidor de outra pessoa.
- **Seu banco ou um site local não abre.** Adicione o domínio a **Ignorar proxy** e clique em **Salvar**.
- **Seu proxy com senha não conecta.** Confira o nome de usuário e a senha e clique em **Permitir login no proxy**.
- **Você precisa de uma VPN para o computador inteiro.** Use o app Proxy Workbench para computador: [Abra sites bloqueados com um botão](connect.pt.md).

## Crie você mesmo

Os arquivos compactados são gerados a partir da pasta [extensions/browser](https://github.com/DavidVoitenko/proxy-workbench/tree/main/extensions/browser). Se quiser criá-los você mesmo, pegue o código-fonte e execute este comando com Python 3.11 ou mais recente. Se o arquivo não tiver os novos botões, compile a partir do código-fonte atual:

```sh
python3 packaging/build_extension.py --target all --out dist/extension --unpack
```

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
