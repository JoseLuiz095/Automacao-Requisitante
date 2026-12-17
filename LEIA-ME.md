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
2. Incremente `APP_VERSION` em `automacao_requisitante.py` (por exemplo, de `1.0.7` para `1.0.8`).
3. Execute `PUBLICAR_GITHUB.bat` e informe a mensagem do commit e a versão da publicação. O GitHub Actions compila o `.exe` e cria uma publicação com o executável e um ZIP instalável.

Na primeira execução, o Git pode solicitar autenticação. O repositório está configurado no BAT como `https://github.com/JoseLuiz095/Automacao-Requisitante.git`.

## Atualizações

O app consulta a publicação mais recente na abertura e a cada 10 minutos. Quando existe versão posterior, mostra **Atualizar aplicativo**. No executável instalado, esse botão baixa o `.exe`, confere o tamanho publicado, fecha o aplicativo, tenta substituir o arquivo com novas tentativas e reabre o programa. O histórico de cadastros fica em `%LOCALAPPDATA%\AutomacaoRequisitanteAuditor` e não é removido durante uma atualização.

## Fluxo no Auditor

1. Abre **Sistemas → Produtos → Diversos** e seleciona cada filial do intervalo inclusivo.
2. Abre a aba **Requisitante**. Se a pesquisa inicial informar que não há registros, fecha a mensagem e continua.
3. Clica no **+**, preenche os campos e confirma a linha automaticamente pelo **V** vermelho.
4. Diferencia o V vermelho habilitado do V cinza desabilitado comparando os dois ícones em cores.
5. Se o V concluir a linha, fecha o formulário e trata a confirmação geral do Auditor; se a linha continuar pendente, confirma o salvamento automaticamente antes de seguir.

Se o código já estiver cadastrado — ao preencher, confirmar ou salvar a linha — a inclusão daquela filial é descartada e a automação segue para a próxima. Validações ou janelas não reconhecidas interrompem o lote e mostram filial, etapa e motivo. A tela de configuração se adapta a áreas menores com rolagem; durante o lote, os campos ficam bloqueados e o histórico registra o resultado por filial. O mapeamento visual do Auditor continua exigindo resolução de 1920 × 1080. Não use mouse ou teclado durante os trechos automatizados.

## Correções da versão 1.0.4

A automação não solicita revisão individual antes de salvar cada filial. A detecção do botão **V** compara os ícones vermelho e cinza para validar o estado após o clique. A validação de duplicidade reconhece mensagens indicando que já existe outro registro e permite continuar o lote na filial seguinte. Alertas desconhecidos continuam interrompendo o lote e mostram o motivo. O script de publicação verifica se a pasta tem histórico compatível com a `main` remota antes de tentar enviar. O workflow de release usa a versão do Python configurada em `actions/setup-python` para compilar o executável.

## Correção de publicação e atualização da versão 1.0.6

A tela ganhou cabeçalho visual, rolagem e redimensionamento. O andamento mostra filiais concluídas e o status da filial atual; os campos ficam bloqueados durante a automação e a conclusão apresenta quantidades gravadas e duplicadas. O histórico pode ser exportado para CSV. Se o V permanecer ativo, o programa tenta confirmar automaticamente a gravação pendente antes de avançar. O atualizador valida o tamanho do executável e repete tentativas de substituição. O publicador confere tags locais e remotas e exige que a versão da tag seja igual a `APP_VERSION`, evitando releases com código de uma versão anterior.

## Correção de bloqueio do atualizador — versão 1.0.7

O atualizador aguarda o encerramento de todas as instâncias do executável, incluindo processos auxiliares, antes de substituir o arquivo instalado. A cópia espera 1,2 segundo após o encerramento e tenta novamente por até 20 segundos. Se outra janela continuar aberta, a mensagem informa os PIDs e orienta fechar o aplicativo. Para atualizar pela primeira vez a partir de uma versão anterior a 1.0.7, feche todas as janelas do programa e execute `INSTALAR.bat` do pacote da versão 1.0.7; depois disso, o botão de atualização usa o fluxo corrigido.

## Requisitos de publicação

- Git for Windows para enviar commits e tags.
- Permissão de gravação no repositório GitHub.
- GitHub Actions habilitado para compilar e publicar os releases a partir das tags `v*`.
- Python 3.12 no Windows somente para gerar o executável localmente; quem instala pelo ZIP de release não precisa de Python.
