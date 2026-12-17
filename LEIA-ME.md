# Automação de Requisitante — Auditor

Aplicativo Windows em Python/Tkinter com PyAutoGUI e reconhecimento por imagem. A versão executável consulta as publicações do GitHub enquanto fica aberta e oferece a atualização quando encontra uma versão mais nova.

## Instalação simples

### Usando o pacote de uma publicação do GitHub

1. Baixe e extraia `AutomacaoRequisitanteAuditor_vX.Y.Z.zip`.
2. Execute `INSTALAR.bat`.
3. Use o atalho **Automação de Requisitante** criado na área de trabalho.

O instalador copia o aplicativo para `%LOCALAPPDATA%\Programs\AutomacaoRequisitanteAuditor`, sem pedir permissão de administrador.

### Gerando e instalando localmente

No Windows com Python 3.12 instalado, execute `GERAR_EXE.bat`. Depois execute `INSTALAR.bat`. O executável será criado em `dist` e instalado na pasta local do usuário. Se não houver executável, o instalador informa que é necessário gerar ou baixar um pacote de release primeiro.

## Publicar uma versão

1. Faça as alterações em um clone do repositório (`git clone https://github.com/JoseLuiz095/Automacao-Requisitante.git`). Uma pasta extraída de ZIP não possui o histórico necessário para publicar.
2. Incremente `APP_VERSION` em `automacao_requisitante.py` (por exemplo, de `1.0.9` para `1.0.10`).
3. Execute `PUBLICAR_GITHUB.bat` e informe a mensagem do commit e a versão da publicação. O GitHub Actions compila o `.exe` e cria uma publicação com o executável e um ZIP instalável.

Na primeira execução, o Git pode solicitar autenticação. O repositório está configurado no BAT como `https://github.com/JoseLuiz095/Automacao-Requisitante.git`.

## Atualizações

O app consulta a publicação mais recente na abertura e a cada 10 minutos. Quando existe versão posterior, mostra **Atualizar aplicativo**. No executável instalado, esse botão baixa o `.exe`, confere o tamanho publicado, fecha o aplicativo, tenta substituir o arquivo com novas tentativas e reabre o programa. O histórico de cadastros fica em `%LOCALAPPDATA%\AutomacaoRequisitanteAuditor` e não é removido durante uma atualização.

## Fluxo no Auditor

1. Abre **Sistemas → Produtos → Diversos** e seleciona cada filial do intervalo inclusivo.
2. Abre a aba **Requisitante**. Se a pesquisa inicial informar que não há registros, fecha a mensagem e continua.
3. Clica no **+**, preenche os campos e confirma a linha automaticamente pelo **V** vermelho.
4. Diferencia o V vermelho habilitado do V cinza desabilitado comparando os dois ícones em cores.
5. Se o V concluir a linha, fecha o formulário específico da filial; se a linha continuar pendente e não houver avisos, confirma o salvamento automaticamente antes de seguir.

Se o código já estiver cadastrado — ao preencher, confirmar ou salvar a linha — a inclusão daquela filial é descartada e a automação segue para a próxima. Validações e avisos durante a tentativa são tratados por filial. O lote fecha a mensagem, responde Não à solicitação de salvamento da tentativa descartada e confirma o fechamento do formulário antes de avançar. Se não conseguir recuperar o estado do Auditor com segurança, o lote é interrompido e informa a etapa. A tela de configuração se adapta a áreas menores com rolagem; durante o lote, os campos ficam bloqueados e o histórico registra o resultado por filial. O mapeamento visual do Auditor continua exigindo resolução de 1920 × 1080. Não use mouse ou teclado durante os trechos automatizados.

## Correções da versão 1.0.4

A automação não solicita revisão individual antes de salvar cada filial. A detecção do botão **V** compara os ícones vermelho e cinza para validar o estado após o clique. A validação de duplicidade reconhece mensagens indicando que já existe outro registro e permite continuar o lote na filial seguinte. Alertas desconhecidos continuam interrompendo o lote e mostram o motivo. O script de publicação verifica se a pasta tem histórico compatível com a `main` remota antes de tentar enviar. O workflow de release usa a versão do Python configurada em `actions/setup-python` para compilar o executável.

## Correção de publicação e atualização da versão 1.0.6

A tela ganhou cabeçalho visual, rolagem e redimensionamento. O andamento mostra filiais concluídas e o status da filial atual; os campos ficam bloqueados durante a automação e a conclusão apresenta quantidades gravadas e duplicadas. O histórico pode ser exportado para CSV. Se o V permanecer ativo, o programa tenta confirmar automaticamente a gravação pendente antes de avançar. O atualizador valida o tamanho do executável e repete tentativas de substituição. O publicador confere tags locais e remotas e exige que a versão da tag seja igual a `APP_VERSION`, evitando releases com código de uma versão anterior.

## Correção de bloqueio do atualizador — versão 1.0.7

O atualizador aguarda o encerramento de todas as instâncias do executável, incluindo processos auxiliares, antes de substituir o arquivo instalado. A cópia espera 1,2 segundo após o encerramento e tenta novamente por até 20 segundos. Se outra janela continuar aberta, a mensagem informa os PIDs e orienta fechar o aplicativo. Para atualizar pela primeira vez a partir de uma versão anterior a 1.0.7, feche todas as janelas do programa e execute `INSTALAR.bat` do pacote da versão 1.0.7; depois disso, o botão de atualização usa o fluxo corrigido.

## Automação com recuperação por filial — versão 1.0.8

- Identifica a janela Diversos (Estoque) aberta para cada tentativa pelo identificador Win32 (HWND); não fecha pelo X de posição fixa. As outras janelas existentes são preservadas.
- Verifica mensagens durante abertura da filial, seleção da aba, inclusão, preenchimento, confirmação pelo V e fechamento/salvamento.
- Reconhece duplicidade pelo texto disponível ou pela frase visual da mensagem. Se a mensagem for desenhada pelo Auditor e não puder ser classificada, descarta a tentativa como outro alerta, sem marcar o cadastro como gravado.
- Trata OK, Não, Cancelar e Fechar conforme o tipo de mensagem. Na confirmação após um alerta, utiliza Não para a tabela atual, sem selecionar Não p/ todos. Se necessário, tenta cancelar uma inclusão ativa pelo X vermelho da barra ao lado do V.
- Aceita fechamento sem diálogo adicional se o V já foi confirmado. Se a linha ainda estiver pendente e o Auditor solicitar salvamento sem alerta, responde Sim para esta tabela. Uma gravação cujo resultado não pôde ser verificado fica como indeterminada.
- Histórico e exportação CSV distinguem gravados, duplicados, ignorados, indeterminados e interrompidos. Capturas dos avisos não classificados ficam localmente na subpasta `diagnosticos` do diretório de histórico.
- Se o programa perder foco, o Auditor for encerrado, não for possível identificar a janela correta ou o formulário não fechar após as tentativas limitadas, o lote para. Nunca avança a outra filial com uma tentativa anterior ainda aberta.

Antes de iniciar, deixe exatamente uma instância principal do Auditor aberta, sem mensagens nem edição pendente, e mantenha o monitor em 1920 × 1080. O novo fluxo exige confirmação somente no início do lote. Para publicar, inclua os três novos arquivos PNG de `assets` e o Python atualizado no mesmo commit, usando a tag `v1.0.8`.

## Gestão operacional — versão 1.0.9

### Escolha das filiais

- **Uma filial:** selecione apenas a unidade que receberá a operação.
- **Intervalo:** selecione a primeira e a última, ambas incluídas, na ordem original do Auditor.
- **Lista personalizada:** escolha unidades específicas, adicione todas ou remova as que não deseja processar. Use Subir/Descer para definir a sequência. Não há repetição da mesma filial.

### Retomar um lote

O aplicativo grava o identificador do lote, a operação, o código, os parâmetros, a fila e o resultado de cada filial em `%LOCALAPPDATA%\AutomacaoRequisitanteAuditor\lote_atual.json`. O avanço ocorre apenas depois de fechar com segurança a janela da tentativa. Em caso de interrupção, o cartão **Continuar trabalho** informa a próxima filial. Feche avisos e finalize ou descarte qualquer alteração pendente no Auditor antes de clicar em **Retomar lote**. As filiais com resultado registrado não são reprocessadas; a filial em andamento é consultada novamente.

Durante a execução, **Ctrl + Shift + F9** solicita pausa entre filiais, sem interromper uma gravação ativa. Se o atalho estiver ocupado por outro programa, a pausa por atalho pode não funcionar, mas os pontos de retomada continuam salvos. Caso inicie outro lote, o programa pede confirmação para arquivar o anterior. O histórico mostra a operação, o resultado e o identificador do lote e pode ser exportado.

### Inativar requisitante

1. Selecione **Inativar requisitante**, informe o código e selecione as filiais.
2. O aplicativo abre a aba Requisitante em modo de consulta, pesquisa pelos registros disponíveis usando os botões Primeiro/Próximo e compara o código lido nos campos do Auditor.
3. Somente quando encontrar o código exato e a situação Ativo, aciona **F4 — Edita registro**. Altera somente a situação para Inativo, valida os campos e confirma pelo V. Se aparecer uma confirmação de gravação válida da tabela Requisitante, responde Sim; avisos durante a tentativa seguem o fluxo de descarte (Não).
4. Registra separadamente os casos já inativos, não encontrados, ignorados e de gravação não confirmada. Não exclui registros e não cria outro requisitante nesta operação.

A pesquisa direta pelo filtro do Auditor ainda não foi mapeada; a consulta atual navega pelos registros e possui limite de 240 segundos ou 2.000 registros por filial. Se não conseguir concluir a pesquisa, registra a filial como ignorada, não como inexistente. Caso os controles não permitam ler o código/situação de forma confiável, não edita nenhum registro. A operação depende do ambiente visual do Auditor (1920 × 1080), assim como o cadastro. Valide primeiro em uma filial de teste com um código ativo e outro já inativo/ausente. A versão foi revisada sem acesso a uma instância Windows do Auditor para homologar a inativação.

### Atualização para 1.0.9

Publique o código, todos os PNG novos de `assets` e os arquivos atualizados no clone existente. Use a tag inédita `v1.0.9`; aguarde o workflow gerar o executável. Depois, atualize pelo botão do aplicativo instalado.

## Requisitos de publicação

- Git for Windows para enviar commits e tags.
- Permissão de gravação no repositório GitHub.
- GitHub Actions habilitado para compilar e publicar os releases a partir das tags `v*`.
- Python 3.12 no Windows somente para gerar o executável localmente; quem instala pelo ZIP de release não precisa de Python.
