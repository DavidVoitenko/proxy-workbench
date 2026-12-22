# Seleção manual de saídas pessoais

*Português (Brasil) · [Original em inglês](vpn-personal.md). Em caso de divergência, prevalece a versão em inglês.*

`vpn_personal.PersonalPool` conecta um [espaço pessoal](personal.md) aberto ao [modelo de saídas privadas](vpn-foundation.md). Ele funciona apenas com verificações pessoais salvas. Não importa resultados públicos, não testa endpoints, não inicia processos e não altera configurações do sistema.

## Da importação a uma configuração privada

1. Abra **Fontes → Adicionar meus proxies**. Cole linhas de quatro campos `ip:port:user:pass`, URLs de proxy, uma mensagem do provedor com campos rotulados ou um documento JSON compatível. Consulte o [importador pessoal](personal-import.md) para ver os cabeçalhos de tabela e os formatos Proxy-Cheap e Proxy-Seller. Uma linha de quatro campos usa HTTP por padrão. Em uma URL, codifique um `@` literal na senha como `%40`. Em um campo JSON ou em uma mensagem com campos rotulados, `%40` continua sendo três caracteres.
2. Revise as contagens e as linhas rejeitadas. Escolha o armazenamento e confirme a importação. Dois logins no mesmo host e porta são contas separadas. Escolha-os pelo ID de acesso e pela revisão. A lista **Meus proxies** exibe os endereços. O seletor da VPN e o relatório de formato omitem hosts, nomes de usuário e senhas.
3. Em **Meus proxies**, verifique as contas selecionadas em um alvo que você tenha permissão para usar. Esta etapa faz requisições de rede. A importação, por si só, não dá acesso ao pool da VPN.
4. Na [prévia da VPN](vpn-preview.ru.md), selecione as contas aptas e confirme que elas são suas. Verifique a configuração com o núcleo de versão fixada ou consulte a [compatibilidade da exportação para dispositivos](vpn-devices.md). A configuração e o provedor privado incluem credenciais. As exportações para dispositivos omitem as credenciais por padrão e exigem uma confirmação separada para incluí-las. Proteja os arquivos que contêm senhas. Exportar um perfil não ativa o túnel no computador.

Para JSON simples, forneça um array de registros ou coloque o array em `proxies`, como única chave de nível superior. Cada registro exige `protocol`, `host` e `port`. Forneça `username` e `password` juntos para autenticação ou omita ambos. Os protocolos compatíveis são `http`, `https`, `socks5` e `socks5h`. Campos extras, credenciais parciais e senhas conflitantes para o mesmo acesso fazem com que o documento inteiro seja rejeitado. Estes exemplos fictícios ilustram o formato de entrada.

```json
{
  "proxies": [
    {"protocol":"http","host":"edge.invalid","port":8080,"username":"demo-one","password":"example-1"},
    {"protocol":"socks5h","host":"relay.invalid","port":1080,"username":"demo-two","password":"example-2"}
  ]
}
```

## Revisar as saídas originais de uma assinatura

**Versão 3.2.0.** Abra **Fontes → Configurar VPN** e escolha **Atualizar**. Em cada assinatura ativa, veja quando expira a verificação apta mais antiga ou o número de saídas indisponíveis. O dispositivo pode solicitar uma lista menor, mas todas as entradas originais ainda precisam estar aptas quando o servidor verifica a concessão. O [temporizador de atualização do cliente Android](vpn-subscription.md#refresh-a-remote-profile-in-sing-box-for-android) não executa verificações no Desktop. Estender a validade da assinatura não estende a validade de uma medição.

1. Escolha **Revisar saídas originais** ao lado do ID do dispositivo. O Workbench lê novamente a concessão atual, confere os IDs, o armazenamento e as revisões em **Meus proxies** e pré-seleciona apenas essas entradas. Ele não faz nenhuma requisição a um proxy nem a um serviço externo.
2. Revise o alvo e selecione **Verificar selecionados**. A verificação manual comum usa o alvo e o limite de tráfego que você escolheu. Inicie-a somente em um serviço que você controla. Se uma revisão tiver mudado, a solicitação é cancelada.
3. Atualize **Configurar VPN** depois da verificação e confira o novo prazo de validade. Se uma entrada foi removida, bloqueada, substituída ou está em uso, corrija esse problema antes de revisar novamente. O aplicativo não coloca outra entrada no lugar. Uma concessão revogada precisa ser emitida novamente.

A resposta autenticada `status` de `POST /api/personal/vpn-preview` inclui `exit_checks` para as concessões atendidas. `unavailable` conta as revisões de acesso originais ausentes da lista de aptas. Quando é zero, `earliest_expiry` é o prazo de verificação que vence primeiro, em segundos Unix. Caso contrário, o prazo é nulo. O limite de idade atual é de 15 minutos. Este é um retrato do momento. As verificações de validade, cota, credenciais, política e conexão continuam valendo para cada entrega. Verificar uma entrada novamente nunca renova uma concessão nem comprova que um dispositivo importou o arquivo atualizado.

## Acompanhar a validade das verificações

Abra **Fontes → Configurar VPN → Acompanhar a validade das verificações** ao lado de um dispositivo ativo. O Desktop relê o estado local enquanto essa seção está aberta e visível. Fechá-la, trocar de aba ou fechar o Desktop encerra essa visualização. Abri-la ou fechá-la não envia verificações de proxy e não altera nenhum temporizador, aprovação ou validade do dispositivo. Reabra-a depois de uma alteração para ter uma visão atualizada.

A lista segue a ordem original da concessão. Cada linha identifica uma saída pelo sufixo do ID e pela revisão, mostra a validade da verificação atual e, em seguida, lista os temporizadores pessoais correspondentes por ID, intervalo e próxima tentativa. Um temporizador já aprovado pode cobrir apenas parte deste dispositivo ou incluir outras entradas. Cada saída conta uma vez quando pelo menos um temporizador pode tentar verificá-la **antes** tanto do vencimento dessa verificação quanto do fim da concessão do dispositivo. Não contam um temporizador pausado ou ocupado, uma rede não aprovada, um perfil alterado, um membro ignorado em uma nova tentativa parcial nem uma tentativa já em andamento. Aplicam-se os atrasos do serviço, o intervalo de espera do perfil e a espera atual do agendador. Uma verificação ausente ou não apta não tem janela restante.

**Os temporizadores comuns começam em 15 minutos. Uma verificação bem-sucedida precisa ter menos de 15 minutos.** Um novo temporizador comum não consegue evitar a primeira lacuna. Por exemplo, uma verificação feita às 10:00 expira às 10:15. Um temporizador criado às 10:01 só vence pela primeira vez às 10:16 ou mais tarde. Uma verificação manual bem-sucedida às 10:06 pode mover o prazo dessa saída para as 10:21. O horário previsto apenas estima um início. Outras tarefas, a economia de energia, os limites de tráfego ou uma verificação que falhe ainda podem interromper as atualizações. Revise todas as saídas originais antes de um download planejado.

### Configurar ou restaurar um agendamento correspondente

1. Enquanto todas as verificações originais estiverem aptas, selecione **Revisar agendamentos em Meus proxies**. O aplicativo abre **Agendamentos** para esse dispositivo. Para verificações indisponíveis, use primeiro **Revisar saídas originais**. As entradas guardadas no armazenamento do sistema sempre exigem verificações manuais.
2. Revise os temporizadores existentes. Para adicionar um, use um perfil salvo no mesmo armazenamento ou escolha **Salvar perfil de verificação** para informar um alvo que você controla e salvar suas regras. Defina um intervalo pelo menos tão longo quanto o intervalo de espera do perfil e escolha **Criar o agendamento**. Confira o alvo, o dispositivo, o intervalo e as revisões originais antes de confirmar. Esta ação sempre usa o grupo original completo desse armazenamento. Mudar as caixas de seleção da tabela não o altera. Se houver entradas de sessão e de arquivo misturadas, revise cada armazenamento separadamente.
3. Depois de reiniciar o Desktop, desbloqueie o mesmo arquivo criptografado, verifique as entradas e emita um novo link de dispositivo. O link antigo não pode ser recuperado. Na revisão do novo dispositivo, escolha **Retomar** em um plano salvo correspondente. Somente um plano verificado cujos membros sejam exatamente os do arquivo pode ser retomado aqui. Revise a espera, as entradas pendentes e qualquer nova aprovação de rede necessária. Cancelar mantém o temporizador desligado. Os temporizadores de sessão desaparecem ao sair.
4. Use **Eliminar** para parar um temporizador exato. Gerencie planos mais amplos e seleções desatualizadas em **Meus proxies → Agendamentos**, na visualização comum. Esses são [agendamentos pessoais](personal-schedule.md) independentes. Quando um link de dispositivo é revogado ou expira, os temporizadores comuns continuam em execução. Parar um temporizador nunca estende o acesso do dispositivo nem elimina uma espera do serviço.

Você pode manter **Acompanhar a validade das verificações** aberto enquanto altera agendamentos. O Desktop espera brevemente por uma leitura local simultânea antes de verificar sua solicitação. Ele envia uma alteração confirmada apenas uma vez. Se o Desktop continuar ocupado, reabra **Agendamentos** para ver quais alterações entraram em vigor antes de confirmar outra ação. Se uma entrada original mudou, revise as entradas novamente.

O endpoint do proprietário no Desktop usa `exit-schedules` para a observação local, `exit-schedule-review` para os planos correspondentes e `exit-schedule-start` para uma única criação ou retomada confirmada. Ele confere novamente a concessão ativa, a revisão de entrega, as identidades de acesso originais, o armazenamento e as regras do perfil antes de aceitar um temporizador. Ele nunca usa uma URL de dispositivo para autorizar uma verificação.

Somente em inglês: [nova verificação durante a validade de um link](vpn-personal.md#recheck-only-during-this-links-lifetime) · [integração com Python](vpn-personal.md#integration) · [aptidão e invalidação](vpn-personal.md#eligibility-and-invalidation) · [o que as verificações comprovam](vpn-personal.md#what-the-checks-establish)
