---
layout: guide
lang: pt
title: "Uma VPN segura só sua: o que comprar e onde"
description: "Qual servidor escolher, quanto custa, como pagar e o que fazer depois. Preços e links dos vendedores, com data."
entrance: expert
order: 29
---

# Uma VPN segura só sua: o que comprar e onde

[English](buy-own-vpn.md)

<!-- {% comment %} O site mostra aqui a própria nota sobre a versão. -->
> **Você precisa de uma versão posterior à 3.3.3.** O número fica no rodapé da página do aplicativo. Se a [lista de versões](https://github.com/DavidVoitenko/proxy-workbench/releases) não tiver uma mais recente, esses botões ainda não estão no aplicativo.
<!-- {% endcomment %} -->

Você aluga um servidor pequeno, e o Proxy Workbench o transforma em uma VPN só sua. O aluguel custa cerca de 2 a 7 dólares ou euros por mês; o aplicativo é gratuito. Você não precisa usar o terminal no computador. Talvez precise colar um ou dois comandos prontos no console do servidor, no site da empresa de hospedagem.

**O botão que você precisa: Uma VPN segura só sua**. Ele fica na página **Ferramentas** e em **Internet → Todos os métodos e ajustes**.

## Você precisa de uma?

| | Servidores gratuitos | Seu próprio servidor | VPN paga pronta |
| --- | --- | --- | --- |
| Preço | 0 | cerca de US$ 2–7 ou € 2–7 por mês | consulte o vendedor |
| Configuração | um botão | um pedido em uma empresa de hospedagem e três etapas no aplicativo | geralmente o aplicativo e uma conta da empresa |
| Quem vê os sites que você acessa | o dono do servidor, um desconhecido | a empresa de hospedagem vê a quais endereços o servidor se conecta | a empresa; você só sabe o que ela registra pelo que ela própria diz |
| Quem mais usa o endereço | qualquer pessoa | só você e quem recebeu uma chave sua | outros clientes |
| Quantos países | muitos, mas nem sempre | um por servidor | geralmente muitos |
| O que pode acontecer | o servidor pode desaparecer a qualquer momento | o endereço pode ser bloqueado e você vai precisar de outro | os sites reconhecem o endereço compartilhado e o recusam |

Ainda está em dúvida? Comece pelo botão gratuito **Conectar**. Não use servidores gratuitos para senhas, banco ou trabalho: para isso, você precisa do seu próprio servidor ou de uma empresa em que confie.

Seu próprio servidor não torna você invisível. A empresa de hospedagem sabe quem paga. Um site em que você entra na sua conta sabe quem você é. O endereço é sempre o mesmo e só seu, então os sites podem reconhecer você por ele.

## O que comprar

Isso se chama VPS ou “servidor virtual”. No pedido, escolha:

- **Memória:** 1 GB basta; 512 MB também dá. Não há motivo para pagar por mais.
- **Sistema:** Ubuntu ou Debian sem extras. Não escolha uma imagem com programas prontos (WordPress, LEMP, Plesk): o servidor web dela ocupa a porta de que a VPN precisa. No Amazon Lightsail, escolha a guia **OS Only**.
- **Endereço:** um IPv4 próprio. Às vezes, os planos mais baratos só têm IPv6 e não servem.
- **Tráfego:** 500 GB por mês geralmente bastam para uma pessoa. Vídeos em alta definição consomem alguns gigabytes por hora. Alguns vendedores somam o tráfego que o servidor recebe e envia; nesse caso, metade de 1 TB fica disponível para você. Confira o que acontece quando passa do limite: alguns reduzem a velocidade, outros cobram mais. No Amazon Lightsail, cada gigabyte extra custa a partir de US$ 0,09, e 100 GB custam mais que o próprio servidor.
- **Prazo:** por hora ou um mês. Não pague um ano de uma vez.
- **Chave SSH:** cole a linha do aplicativo. O botão **Criar uma chave para o servidor** cria essa linha.

Você não precisa de painel de controle, backups, licenças nem de um segundo endereço.

## Qual país escolher

- **Quanto mais perto, mais rápido.** Em geral, um país vizinho é melhor que outro continente.
- **Os sites que você usa precisam abrir lá.** Serviços de IA e vídeo não funcionam em todos os países.
- **Quer esconder de que país você é?** Escolha um servidor em outro país.
- **As leis variam.** Confira o que é permitido onde você mora e onde fica o servidor. Você é responsável pelo que fizerem usando seu servidor.

Alguns sites, às vezes até um banco, reconhecem os endereços de centros de dados e os recusam, mesmo que o servidor seja só seu. Por isso, primeiro alugue um servidor por hora ou por mês e abra os sites de que precisa.

## Como pagar e o que podem pedir

- A maioria dos vendedores aceita cartões e PayPal. Nem todos aceitam criptomoedas.
- Um cartão do seu banco pode ser recusado em compras no exterior. Antes de informar os dados, confira no site do vendedor quais formas de pagamento ele aceita.
- Às vezes, cartões virtuais e pré-pagos são recusados.
- Para novos clientes, pode ser necessário confirmar um número de telefone ou apresentar um documento. Informe seus dados verdadeiros: um pedido com dados de outra pessoa ou inventados pode ser cancelado.
- Desative a VPN e o proxy durante o pedido. Alguns vendedores pedem isso.

## Como testar gastando pouco

1. Escolha o pagamento por hora. Um servidor para uma noite custa alguns centavos.
2. Configure-o e abra os sites de que precisa.
3. Não serviu? **Exclua** o servidor no site da empresa de hospedagem. Um servidor desligado ainda custa dinheiro.

Não dá para pagar por hora? Confira se devolvem o dinheiro e alugue por um mês.

## Vendedores de servidores

**Não ganhamos dinheiro com isso e não recomendamos nenhum vendedor em particular.** Os links são diretos e não nos dão nada. Os vendedores aparecem em ordem alfabética.

A tabela mostra vendedores conhecidos que, no dia da verificação, cumpriam todos estes critérios:

- o preço aparece no próprio site e pode ser consultado sem uma conta;
- há um plano de até US$ 7 ou € 7 por mês, antes dos impostos, com pelo menos 512 MB de memória, Ubuntu ou Debian e um IPv4 próprio;
- esse é o preço de um mês, sem compromisso de um ano;
- o site informa as formas de pagamento.

Não aparecer na tabela não quer dizer que o vendedor seja ruim. Consultamos os sites, mas não compramos nada desses vendedores.

<!-- sellers: day -->

Consultamos os preços e as regras nos sites dos vendedores em 23 de dezembro de 2026. Eles podem ter mudado desde então: confira o site do vendedor antes de pagar.

<!-- /sellers: day -->

<!-- sellers: servers -->

| Vendedor | Menor plano que serve | Onde | Como pagar | O que pedem | Como testar |
| --- | --- | --- | --- | --- | --- |
| [Akamai Cloud (Linode)](https://www.akamai.com/cloud/pricing/cpu), EUA [2](https://techdocs.akamai.com/cloud-computing/docs/understanding-how-billing-works) [3](https://techdocs.akamai.com/cloud-computing/docs/manage-payment-methods) [4](https://techdocs.akamai.com/cloud-computing/docs/getting-started) [5](https://techdocs.akamai.com/cloud-computing/docs/how-to-choose-a-data-center) [6](https://techdocs.akamai.com/cloud-computing/docs/create-a-compute-instance) | Nanode 1 GB: 1 GB de memória e 1 TB de tráfego. **US$ 5** por mês, US$ 0,0075 por hora | EUA, Canadá, 7 países da Europa, Índia, Indonésia, Japão, Singapura, Austrália e Brasil | Cartões, PayPal, Google Pay | Número de telefone: enviam um código por SMS | Por hora. Devolvem o saldo da conta se você pedir: tudo se encerrar a conta nos primeiros 7 dias; depois, descontam US$ 5 |
| [Amazon Lightsail](https://aws.amazon.com/lightsail/pricing/), EUA [2](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-frequently-asked-questions-faq-billing-and-account-management.html) [3](https://docs.aws.amazon.com/accounts/latest/reference/manage-acct-creating.html) [4](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-regions-and-availability-zones-in-amazon-lightsail.html) [5](https://docs.aws.amazon.com/lightsail/latest/userguide/amazon-lightsail-ssh-using-terminal.html) [6](https://docs.aws.amazon.com/lightsail/latest/userguide/understanding-firewall-and-port-mappings-in-amazon-lightsail.html) | Linux, 512 MB: 512 MB de memória e 1 TB de tráfego, somando entrada e saída. **US$ 5** por mês, US$ 0,0067 por hora. O plano de US$ 3,50 não tem IPv4 e não serve | EUA, Canadá, 6 países da Europa, 8 lugares na Ásia e na Austrália e Brasil | A maioria dos cartões de crédito | Número de telefone com código, endereço e forma de pagamento | Por hora. A AWS promete até US$ 200 em créditos para novos clientes |
| [Contabo](https://contabo.com/en/vps/cloud-vps-10/), Alemanha [2](https://contabo.com/blog/kb/103000269311-which-currencies-are-accepted-by-contabo/) [3](https://contabo.com/blog/kb/103000280031-can-i-cancel-or-revoke-my-new-contabo-product/) [4](https://help.contabo.com/en/support/solutions/articles/103000271271-how-do-i-connect-to-my-contabo-server-for-the-first-time-) | Cloud VPS Core 4: 8 GB de memória e tráfego sem limite fixo, com “uso justo”. **€ 6,40** por mês. Mais € 2 uma vez ao pagar um mês; o imposto depende do seu país | Europa, América, Ásia e Austrália | Cartões, PayPal. Em euros, também transferência bancária e Skrill. Não aceita criptomoedas | Não encontramos essa informação nas páginas consultadas | Pessoa física pode desistir nos primeiros 14 dias |
| [DigitalOcean](https://www.digitalocean.com/pricing/droplets), EUA [2](https://docs.digitalocean.com/platform/billing/manage-payment-methods/) [3](https://docs.digitalocean.com/support/can-i-have-a-refund/) [4](https://docs.digitalocean.com/platform/regional-availability/) [5](https://docs.digitalocean.com/products/droplets/how-to/connect-with-ssh/) | Basic Droplet 512 MiB: 512 MB de memória e 500 GB de tráfego. **US$ 4** por mês, US$ 0,00595 por hora | EUA, Canadá, Países Baixos, Alemanha, Reino Unido, Índia, Singapura e Austrália | Cartões, PayPal, Google Pay, Apple Pay, Alipay; stablecoins não estão disponíveis para todos. Não aceita cartões virtuais nem pré-pagos | Uma forma de pagamento. PayPal: pagamento de verificação de US$ 5 | Por segundo. Sem reembolso |
| [Hetzner](https://www.hetzner.com/cloud/regular-performance/), Alemanha [2](https://www.hetzner.com/cloud/) [3](https://docs.hetzner.com/accounts-panel/accounts/payment-faq/) [4](https://docs.hetzner.com/general/security-and-identify/fraud-prevention-faq/) [5](https://docs.hetzner.com/cloud/billing/faq/) [6](https://docs.hetzner.com/cloud/servers/getting-started/connecting-to-the-server/) [7](https://docs.hetzner.com/cloud/servers/faq/) | CPX02: 1 GB de memória e 20 TB de tráfego; em Singapura, 500 GB. **€ 5,49** por mês, € 0,0088 por hora. Com IPv4 e sem IVA na Finlândia. Na Alemanha, € 6,49; em Singapura, € 7,99. Naquele dia, os planos da linha Cost-Optimized apareciam como “indisponíveis” | Alemanha, Finlândia e Singapura; nos EUA custa mais | Cartões, PayPal, débito SEPA e transferência bancária. Não aceita Apple Pay nem criptomoedas | Pode pedir passaporte ou documento de identidade, ou pagamento adiantado no seu próprio cartão. Pede que você se cadastre sem VPN | Por hora |
| [IONOS](https://www.ionos.com/servers/vps-usa), Alemanha [2](https://www.ionos.com/servers/vps) | VPS S+: 2 GB de memória, tráfego sem limite. **US$ 6** por mês no site dos EUA; pode haver imposto | EUA, Reino Unido, Alemanha e Espanha | Visa, Mastercard, American Express, Discover e PayPal (site dos EUA) | Não encontramos essa informação nas páginas consultadas | Devolução do dinheiro em até 30 dias. Você pode cancelar a qualquer momento |
| [Kamatera](https://www.kamatera.com/pricing/), EUA e Israel [2](https://www.kamatera.com/faq/answer/which-payment-methods-do-you-accept/) [3](https://www.kamatera.com/faq/answer/do-you-accept-paypal/) [4](https://www.kamatera.com/faq/answer/how-many-ip-addresses-can-i-add-to-my-server/) [5](https://www.kamatera.com/tos/) | Basic 1 GB: 1 GB de memória e 5 TB de tráfego. **US$ 4** por mês | EUA, Canadá, 7 países da Europa, Israel, Hong Kong, Japão, Singapura e Austrália | Cartões no nome do titular. PayPal após o primeiro pagamento com cartão | Um cartão com verificação bancária (3-D Secure). Sem isso, um depósito de US$ 10 | Um servidor gratuito por 30 dias, com até 1 TB de tráfego; precisa de cartão. Exclua o servidor antes do fim do teste, ou a cobrança começa automaticamente. Não devolvem o mês atual |
| [LunaNode](https://www.lunanode.com/pricing), Canadá [2](https://www.lunanode.com/locations) [3](https://www.lunanode.com/terms) [4](https://dynamic.lunanode.com/info) [5](https://wiki.lunanode.com/index.php/Frequently_asked_questions) | m.1s: 1 GB de memória e 1 TB de tráfego. **US$ 3,50** por mês, US$ 0,00486 por hora | Canadá (Toronto) | Cartões, PayPal e Bitcoin | Pede para se cadastrar sem VPN ou proxy. Pode usar uma VPN própria, mas não uma pública | Por hora, pago adiantado. O saldo restante é devolvido se você pedir |
| [OVHcloud](https://www.ovhcloud.com/en-ie/vps/), França [2](https://us.ovhcloud.com/vps/) [3](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/manage-payment-methods) [4](https://docs.ovhcloud.com/en/guides/account-and-service-management/managing-billing-payments-and-services/ovh-orders) [5](https://docs.ovhcloud.com/en/guides/bare-metal-cloud/virtual-private-servers/starting-with-a-vps) [6](https://api.ovh.com/1.0/order/catalog/public/vps?ovhSubsidiary=IE) | VPS-1: 4 GB de memória, tráfego sem limite; na Ásia, 500 GB. **€ 4,49** por mês, pagando mês a mês e sem IVA, para a Irlanda. Os € 3,81 no site são para quem se compromete por 12 meses (o link 6 mostra a tabela pública de preços). Naquele dia, esse plano estava sem estoque | Europa, EUA, Índia, Singapura e Austrália | Cartões e PayPal | Pode analisar o pedido manualmente e pedir documentos | Pessoa física pode desistir nos primeiros 14 dias; os dias usados são cobrados |
| [Vultr](https://www.vultr.com/pricing/), EUA [2](https://api.vultr.com/v2/plans?type=vc2) [3](https://docs.vultr.com/support/platform/billing/what-payment-methods-do-you-accept) [4](https://docs.vultr.com/support/platform/billing/what-is-vultrs-refund-policy) [5](https://docs.vultr.com/platform/create-an-account) [6](https://docs.vultr.com/how-to-access-your-vultr-vps) | Cloud Compute 1 GB: 1 GB de memória e 1 TB de tráfego. **US$ 5** por mês, US$ 0,007 por hora. O plano de 512 MB com IPv4 custa US$ 3,50, mas só perto de Nova York. O plano de US$ 2,50 não tem IPv4. Os valores vêm da lista pública de planos (link 2): a página de preços não abriu para nós | 31 cidades em seis continentes | Cartões, PayPal, Alipay, UnionPay e criptomoedas pelo BitPay | Endereço de e-mail e forma de pagamento | Por hora. Sem reembolso |
| [Webdock](https://webdock.io/en/pricing), Dinamarca [2](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/working-default-admin-sudo-user) [3](https://webdock.io/en/docs/webdock-control-panel/getting-started/managing-shell-users) [4](https://webdock.io/en/docs/webdock-control-panel/shell-users-and-sudo/how-to-get-shell-access) | VPS Essential: 2 GB de memória e 1 TB de tráfego de saída. **€ 2,15** por mês | Dinamarca | Cartões e PayPal | Não encontramos essa informação nas páginas consultadas | O prazo mínimo é um mês. Sem reembolso |

<!-- /sellers: servers -->

Os números ao lado do nome levam às outras páginas em que consultamos as informações.

**Nome de usuário.** O aplicativo pede esse dado. Os sites dos vendedores informam:

<!-- sellers: logins -->

- Amazon Lightsail: `ubuntu` ou `admin` (Debian)
- Contabo: `root`
- DigitalOcean: `root`
- Hetzner: `root`. O console no site pede uma senha; **Rescue → Reset Root Password** gera uma
- LunaNode: `ubuntu` ou `debian`
- OVHcloud: `ubuntu` ou `debian`
- Vultr: `root`
- Webdock: em um servidor vazio, crie o usuário no painel (**Shell Users**), dê a ele a chave e ative **Passwordless Sudo**. `admin` só está disponível em imagens com servidor web, que não servem

<!-- /sellers: logins -->

Para os outros, consulte o e-mail sobre o servidor. Na maioria dos casos, o nome é `root`.

## Sinais de um vendedor ruim

- O preço é muito abaixo dos outros da tabela ou é “para sempre, com um único pagamento”.
- O site não informa o nome da empresa, o endereço nem as regras de reembolso.
- Só aceitam criptomoedas ou transferência para uma pessoa física.
- Prometem “anonimato total”, “tudo é permitido” ou “nunca será bloqueado”.
- Vendem uma chave pronta ou um “servidor VPN configurado” em vez de um servidor vazio: o vendedor mantém o acesso.
- Pedem a senha do seu e-mail ou o arquivo da sua chave. Uma empresa de hospedagem séria só precisa da linha que começa com `ssh-ed25519`.

## Depois da compra: três etapas

1. **Compre.** No aplicativo, abra **Todos os métodos e ajustes → Uma VPN segura só sua** e pressione **Criar uma chave para o servidor**. Cole a linha no campo “SSH key” do pedido. O servidor já está criado ou o campo não existe? Copie o comando e cole-o no console do servidor, no site da empresa de hospedagem.
2. **Cole o endereço.** Ele é parecido com `203.0.113.5` e aparece no painel de hospedagem ou no e-mail. Confira o nome de usuário.
3. **Configure.** O aplicativo mostra o que vai mudar no servidor e a impressão digital dele. Compare-a com a que aparece no site de hospedagem. Não encontrou? Ao lado há um comando para mostrá-la no console do servidor. São iguais? Pressione **Configurar o servidor** e depois **Conectar**.

No celular: depois da configuração, pressione **Mostrar o código ao celular** e aponte a câmera para o código. Saiba mais: [Android](phone-android.pt.md), [iPhone](phone-iphone.pt.md).

## Se não funcionou

- **“O servidor não permitiu o acesso do aplicativo.”** Confira o nome de usuário e a chave. Pressione **Criar uma chave para o servidor** de novo: a chave continua a mesma. Cole o comando no console do servidor. O nome no aplicativo deve ser o mesmo que você usou para entrar no console.
- **O console pede uma senha.** Ela fica no painel de hospedagem ou no e-mail sobre o servidor; muitas vezes você pode redefini-la lá. O console não aceita colar o texto? Digite o comando.
- **“O servidor está configurado, mas não responde daqui.”** O site de hospedagem tem o próprio firewall. Abra nele as portas indicadas pelo aplicativo. No início, o Amazon Lightsail só libera as portas 22 e 80 para Ubuntu e Debian.
- **“Este servidor não serve. Use um servidor virtual comum com Debian ou Ubuntu.”** ou **“Outro programa no servidor já está usando uma porta necessária para a VPN”** Instale novamente o Ubuntu ou Debian sem extras pelo painel de hospedagem. Tudo o que estava no servidor será apagado.
- **Um site de que você precisa recusa a conexão.** Tente outro país ou vendedor. Para serviços de IA, há [uma verificação específica](ai-services.pt.md).
- **Você não precisa mais do servidor.** Exclua-o no site de hospedagem, ou continuará pagando.

Outras dúvidas: [Configure seu próprio servidor](own-server.pt.md).

## Mantenha-o seguro

- **Atualize o sistema uma vez por mês.** O aplicativo não faz isso. No console do servidor, digite `sudo -i`, depois `apt update && apt upgrade`, e reinicie o servidor no painel de hospedagem.
- **Proteja sua conta na empresa de hospedagem.** Quem entrar nela terá acesso ao servidor. Escolha uma senha que você não usa em nenhum outro lugar e ative a verificação em duas etapas.
- **Não dê a ninguém o arquivo da chave nem a senha do servidor.** Para um amigo, basta um código ou link do aplicativo. Você será responsável pelo que seu amigo fizer usando seu servidor.

## Se você precisa de um proxy, não de uma VPN

Um proxy muda o endereço de um programa ou perfil do navegador. Ele não criptografa tudo o que o computador faz. O vendedor vê quais sites você acessa por ele. Compre proxies com nome de usuário e senha: sem isso, qualquer pessoa que descubra o endereço pode usá-lo.

| Tipo | O que é | Para que serve | Preço razoável |
| --- | --- | --- | --- |
| Centro de dados | o endereço de um servidor | rápido e barato: conferir preços, usar scripts e acessar sites sem proteção rigorosa | cerca de US$ 0,50–2,50 por mês por um endereço só seu; cerca de US$ 3 por cem compartilhados |
| Residencial | o endereço de uma conexão doméstica | sites que recusam endereços de centros de dados | cerca de US$ 1–8 por gigabyte |
| Móvel | o endereço de uma rede móvel | sites com as regras mais rígidas; para os outros, geralmente não vale a pena | a partir de US$ 2 por gigabyte ou cerca de US$ 10 por dia por um endereço |

Proxies compartilhados custam menos, mas um site pode tê-los bloqueado por causa de outras pessoas. Os residenciais são cobrados por gigabyte: assistir a vídeos por eles sai caro. Pergunte ao vendedor de onde vêm os endereços residenciais e se os donos concordaram com o uso.

### Vendedores de proxies

A escolha segue os mesmos critérios: preço no próprio site, sem precisar de conta; um primeiro pedido pequeno, sem telefonema nem contrato; e formas de pagamento informadas no site. Não incluímos vendedores que dizem atender apenas empresas. **Não ganhamos dinheiro com isso e não recomendamos nenhum vendedor em particular.**

<!-- sellers: proxies -->

| Vendedor | Centro de dados | Residencial | Móvel | Como pagar | O que pedem | Como testar |
| --- | --- | --- | --- | --- | --- | --- |
| [DataImpulse](https://dataimpulse.com/) [2](https://dataimpulse.com/residential-proxies/) [3](https://docs.dataimpulse.com/billing/payment-methods) | US$ 0,50 por GB | US$ 1 por GB | US$ 2 por GB | Cartões, Google Pay, Apple Pay, Alipay; criptomoedas após verificação de identidade | Um documento se pagar com criptomoeda | Primeiro pedido de US$ 5; os seguintes, a partir de US$ 50. O vendedor promete reembolso em 7 dias no primeiro pedido; criptomoedas não são devolvidas |
| [Decodo](https://decodo.com/proxies/residential-proxies/pricing) [2](https://decodo.com/proxies/datacenter-proxies/pricing) [3](https://decodo.com/proxies/mobile/pricing) | 100 compartilhados por US$ 3,50 ao mês | US$ 4 por GB | US$ 8 por GB; naquele dia, US$ 4 com desconto | Cartões, PayPal, Google Pay, Apple Pay, Alipay e criptomoedas (não para todos os tipos) | Não encontramos essa informação nas páginas consultadas | 3 dias e 100 MB gratuitos, mas depois o plano começa a ser cobrado automaticamente. Reembolso em até 14 dias se usar no máximo 20% |
| [IPRoyal](https://iproyal.com/pricing/residential-proxies/) [2](https://iproyal.com/pricing/datacenter-proxies/) [3](https://iproyal.com/pricing/mobile-proxies/) [4](https://help.iproyal.com/en/articles/7222680-what-payment-methods-do-you-offer) [5](https://help.iproyal.com/en/articles/7215815-what-is-your-refund-policy-for-residential-proxies) | 5 endereços próprios por US$ 9 durante 30 dias | US$ 7,35 por GB | US$ 10,11 por dia ou US$ 130 por 30 dias por um endereço | Cartões, PayPal, Google Pay, Apple Pay, Alipay e criptomoedas | Com PayPal: comprovação da sua identidade | Residenciais: reembolso em 24 horas se não funcionarem e o uso for de até 100 MB. Criptomoedas não são devolvidas |
| [Oxylabs](https://oxylabs.io/pricing/residential-proxy-pool) [2](https://oxylabs.io/pricing/datacenter-proxies) [3](https://oxylabs.io/products/residential-proxy-pool) [4](https://developers.oxylabs.io/help-center/billing-and-payments/what-forms-of-payment-do-you-accept) [5](https://oxylabs.io/products/mobile-proxies/pricing) [6](https://oxylabs.io/kyc-and-safety) | US$ 1 por endereço ao mês | US$ 5 por GB | US$ 7,50 por GB | Cartões, PayPal, Google Pay e Apple Pay. Não aceita criptomoedas | Todos preenchem um formulário: nome da empresa, contatos e finalidade. O vendedor diz que recusa pelo menos um quarto dos pedidos | Plano mínimo de US$ 15 ao mês, sem reembolso. Teste gratuito só se pedir |
| [Proxy-Seller](https://proxy-seller.com/) [2](https://proxy-seller.com/price/) [3](https://proxy-seller.com/return/) | a partir de US$ 0,49 por endereço; o pedido informa por quanto tempo | US$ 3,50 por GB | a partir de US$ 10 por endereço; o pedido informa por quanto tempo | Cartões, PayPal e criptomoedas | Não encontramos essa informação nas páginas consultadas | Reembolso ou outro proxy em 24 horas se não funcionar |
| [Rayobyte](https://rayobyte.com/pricing/) [2](https://portal.rayobyte.com/en/support/solutions/articles/64000256657-what-payment-methods-do-you-accept-) [3](https://portal.rayobyte.com/en/support/solutions/articles/64000256660-does-rayobyte-process-refunds-) | US$ 2,50 por mês por endereço nos EUA, a partir de 5 endereços | US$ 3,50 por GB | a partir de US$ 250 ao mês | Cartões e PayPal. Não aceita criptomoedas | Não encontramos essa informação nas páginas consultadas | Teste gratuito sem cartão. Centro de dados: reembolso em até 2 dias |
| [Webshare](https://www.webshare.io/pricing) | 100 compartilhados por US$ 2,99 ao mês | US$ 3,50 por GB | não informado | Cartões; Google Pay e Apple Pay no celular | Não encontramos essa informação nas páginas consultadas | 10 compartilhados e 1 GB por mês gratuitos, sem cartão. Reembolso em até 2 dias se houver pouco tráfego |

<!-- /sellers: proxies -->

Não inventamos os valores: “não informado” quer dizer que as páginas consultadas não mostram esse preço. Pode haver cobrança de imposto.

### Antes de fazer um pedido grande

1. Compre o menor pacote: um endereço, um gigabyte ou um dia.
2. No computador, pressione **Tenho meu próprio proxy**; no Android, abra **Mais → Meu servidor ou proxy**. Cole os dados do vendedor e pressione **Verificar e conectar**.
3. Na página [Velocidade e reputação](../vpn/speed-and-cleanliness.md), confira o país, a velocidade e as listas que identificam o endereço.
4. Abra o site de que precisa. Funcionou por um ou dois dias? Então compre mais.

Não funcionou? Escreva para o vendedor na mesma hora: muitas vezes você só tem um ou dois dias para pedir reembolso.

Algo não funcionou? Pergunte a uma IA ou escreva para o projeto no [Telegram](https://t.me/david1799) ou no [GitHub](https://github.com/DavidVoitenko/proxy-workbench/discussions).
