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
2. Incremente `APP_VERSION` em `automacao_requisitante.py` (por exemplo, de `1.0.4` para `1.0.5`).
3. Execute `PUBLICAR_GITHUB.bat` e informe a mensagem do commit e a versão da publicação. O GitHub Actions compila o `.exe` e cria uma publicação com o executável e um ZIP instalável.

Na primeira execução, o Git pode solicitar autenticação. O repositório está configurado no BAT como `https://github.com/JoseLuiz095/Automacao-Requisitante.git`.

## Atualizações

O app consulta a publicação mais recente na abertura e a cada 10 minutos. Quando existe versão posterior, mostra **Atualizar aplicativo**. No executável instalado, esse botão baixa o `.exe`, fecha o aplicativo, substitui a versão instalada e reabre o programa. O histórico de cadastros fica em `%LOCALAPPDATA%\AutomacaoRequisitanteAuditor` e não é removido durante uma atualização.

## Fluxo no Auditor

1. Abre **Sistemas → Produtos → Diversos** e seleciona cada filial do intervalo inclusivo.
2. Abre a aba **Requisitante**. Se a pesquisa inicial informar que não há registros, fecha a mensagem e continua.
3. Clica no **+**, preenche os campos e confirma a linha automaticamente pelo **V** vermelho.
4. Diferencia o V vermelho habilitado do V cinza desabilitado comparando os dois ícones em cores.
5. Fecha o formulário, trata a confirmação conhecida do Auditor e abre a próxima filial sem solicitar aprovação individual.

Se o código já estiver cadastrado — seja ao preencher o código ou ao salvar a linha — a inclusão daquela filial é descartada e a automação segue para a próxima filial. Validações ou janelas não reconhecidas interrompem o lote e exibem o motivo para evitar avançar com dados incertos. O mapeamento visual foi feito para resolução de 1920 × 1080. Não use mouse ou teclado durante os trechos automatizados.

## Correções da versão 1.0.4

A automação não solicita revisão individual antes de salvar cada filial. A detecção do botão **V** compara os ícones vermelho e cinza para validar o estado após o clique. A validação de duplicidade reconhece mensagens indicando que já existe outro registro e permite continuar o lote na filial seguinte. Alertas desconhecidos continuam interrompendo o lote e mostram o motivo. O script de publicação verifica se a pasta tem histórico compatível com a `main` remota antes de tentar enviar. O workflow de release usa a versão do Python configurada em `actions/setup-python` para compilar o executável.

## Requisitos de publicação

- Git for Windows para enviar commits e tags.
- Permissão de gravação no repositório GitHub.
- GitHub Actions habilitado para compilar e publicar os releases a partir das tags `v*`.
- Python 3.12 no Windows somente para gerar o executável localmente; quem instala pelo ZIP de release não precisa de Python.
