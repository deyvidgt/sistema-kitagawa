# Changelog — Sistema Kitagawa

## 2026.10.36 (2026-11-26)
### Melhorado
- **🔄 Auditoria e Refinamentos**: Validação completa da suíte de testes, otimização de consultas e aprimoramento de conformidade com o Streamlit 1.65 em todos os módulos e utilitários.

### Novo
- **📖 Ajuda com imagens de cada aba**: os artigos das telas com abas (Ocorrências, Atestados, EPI, Cursos NR, Pagamentos, IA Avançada e mais 48) mostram agora um print de **cada aba**, no ponto do texto que fala dela, com a legenda da aba. Todos os prints foram refeitos na aparência nova, só com a área da tela (sem a barra lateral)
- **📖 Ajuda — 6 artigos novos**: 🔔 Alertas (todos os tipos de alerta, gravidade e para onde leva o botão *Resolver*), 📅 Vencimentos, ☑️ Validação de Cadastro, ✍️ Assinaturas gov.br, 🧾 DCTFWeb e 🕓 AFD / AEJ. Agora toda tela do menu tem artigo de ajuda
### Melhorado
- **🔍 Busca rápida (Ctrl+B)**: acha todas as 100 telas do menu pelo assunto (antes ~60 tinham palavras-chave — DCTFWeb, AFD, CNAB, Validação de Cadastro… só eram achadas pelo nome exato), com ícone em todas; aceita **mais de uma palavra** ("hora extra", "vale transporte", "13 salário", "contrato experiência" não achavam nada) e ignora espaço sobrando no fim
### Corrigido
- **💰 Pagamentos e Trabalhistas** não abre mais com erro (`Unknown format code 'd'`) quando algum funcionário está sem data de demissão no cadastro — a tela inteira caía, em todas as abas. Admissão vazia nas abas **Rescisão**, **13º Salário** e **Férias Proporcionais** agora mostra *Data de admissão inválida* em vez de quebrar
- Ordem de Serviço e CNH: o campo de anexo mostrava `{ano}` literal no caminho da pasta; EPI e Cursos NR: o subtítulo mostrava os asteriscos de `**NR-6**`
- **📖 Ajuda → ➡️ Ir para**: QR Ponto, Histórico Salarial e Comparativo de Folha levavam à tela antiga (Registrar Ponto, Funcionários, Pagamentos) em vez da tela própria do menu
- **📖 Ajuda**: textos que tinham ficado para trás — Escala (botão **🖼️ Gerar PNG do Mural**), Ficha do Funcionário (**🔎 Ver no Drive**; não existe mais "Criar pasta"), Insumos (quadro de avisos do dia), Cursos NR (corrigir/inativar pela lista, não pelo ID) e onde fica o QR Ponto
- Busca rápida: nome, função e equipe do funcionário nos resultados agora são escapados (um nome com `<` ou `&` não bagunça mais o cartão); "Arquivo Digital" saiu dos resultados (a tela é a 🗂️ Ficha do Funcionário)

## 2026.10.34 (2026-10-22)
### Novo
- **🌾 Lavoura → 🍃 Foliar**: mostra, por fazenda, quando foi a última aplicação de foliar, quando vence a próxima e quantos dias faltam (ou de atraso), com cartões **Vencidas / Vencem em breve / Em dia / Sem registro**. Conta a **aplicação aérea** com finalidade *Fertilizante foliar* e a **saída para a fazenda** de produto da classe *Fertilizante / Foliar* (aplicação com bomba) — nada a lançar em dobro. Prazos ajustáveis pelo administrador (padrão: próxima em 60 dias, aviso faltando 15). Substitui a planilha *FOLIAR PRONTA* (Insumos 1.16.0)

## 2026.10.33 (2026-10-21)
### Novo
- **🖨️ Registrar Ponto → Importação em Massa por Planilha → Modelo em PDF**: a folha de ponto de papel (Nome, Mês, Ano, Propriedade, dias 1 a 31 com ENTRADA, INTER, INTER, SAIDA, SERVIÇO REALIZADO e ASSINATURA), colorida, em uma página A4 para imprimir e preencher à mão

## 2026.10.32 (2026-10-21)
### Corrigido
- Nomes, funções, equipes, EPIs e mensagens de alerta com `<`, `>` ou `&` (ex.: "Silva & Filhos") aparecem certinhos nos cartões da ficha 360°, alertas, ponto por QR, aniversariantes, férias, custo por equipe e PCMSO — antes podiam sumir ou bagunçar o cartão
### Interno
- Quando a trilha de auditoria não consegue registrar uma alteração (aprovações, EPI, férias, ocorrências, vales, pensão, histórico salarial, cadastro, CNH, desligamento, recrutamento), o motivo agora fica no log em vez de sumir calado

## 2026.10.31 (2026-10-21)
### Interno
- Arquivos grandes divididos sem mudar nada na tela: as telas de Aprovações saíram para `aprovacao_ui.py`; o assistente de RH separou as respostas por regra (`chatbot_rh_regras.py`) e as ferramentas de consulta (`chatbot_rh_ferramentas.py`). Os nomes antigos continuam funcionando

## 2026.10.30 (2026-10-21)
### Interno
- O CSS das telas (menu lateral, busca, tela inicial, login, ficha 360°, cadastro, escala, período operacional e as abas maiores de Atestados, Banco de Horas, 13º, EPI, Ocorrências e WhatsApp) foi centralizado em `utils/ui_estilo.py` — **sem mudança visual**: cada tela injeta o mesmo texto de antes, no mesmo ponto

## 2026.10.28 (2026-10-21)
### Melhorado
- **📱 Portal do Colaborador bem mais rápido**: cada clique fazia 35 idas ao banco (no sistema na nuvem, cada uma passa pela internet); agora faz 4. As informações do Portal ficam guardadas por 1 minuto enquanto a pessoa navega e são recarregadas na hora depois de um pedido ou envio — o "Li e estou ciente" e as respostas do RH continuam aparecendo na hora

## 2026.10.27 (2026-10-21)
### Novo
- **🩺 Saúde do Sistema → ☁️ Testar recursos da nuvem**: roda, no próprio servidor, os testes do que só a nuvem mostra — banco (tempo por consulta), memória, leitura de PDF, busca na internet (fotos e bulas), backup no Google Drive e o leitor de folha de ponto — com ✅/❌, detalhe e tempo de cada um
### Melhorado
- Instalação mais leve na nuvem: saiu uma biblioteca de áudio (torchaudio) que nada no sistema usava

## 2026.10.26 (2026-10-21)
### Novo
- **🌱 Insumos → 📦 Estoque — link da bula**: nova coluna **📄 Bula** na tabela. O sistema procura sozinho na internet a bula de cada defensivo, biológico, adjuvante e regulador (preferindo o PDF oficial da Adapar e o do fabricante). Na ficha do produto dá para confirmar, escolher outra opção, colar o link certo ou tirar

## 2026.10.25 (2026-10-21)
### Novo
- **📅 Portal — Meu dia**: no topo, o dia de hoje (trabalho/folga e horário), as batidas de hoje, aviso quando ontem ficou faltando entrada ou saída (com o atalho para pedir ajuste), documentos para assinar e o que está vencendo (exame, curso NR, troca de EPI)
- **✍️ Portal — assinar pelo celular**: os documentos enviados para assinatura gov.br aparecem em *Para assinar*; o colaborador baixa, assina no gov.br e devolve o PDF assinado pelo portal — o sistema confere a assinatura e o CPF e arquiva sozinho
- **💬 Avisar pelo WhatsApp**: depois de aprovar/recusar um pedido, botão com a mensagem pronta para o colaborador; ao publicar um comunicado, mensagem para o grupo ou para cada um
- **🔊 Ouvir**: comunicados e o *Meu dia* podem ser lidos em voz alta pelo próprio celular
- **🔎 Letras maiores no Portal**: modo fácil salvo para cada colaborador
- **📊 Holerite comparado**: o que mudou em relação ao mês anterior (horas extras, adicional, DSR, descontos)
- **💵 Adiantamento / vale pelo Portal**: aprovado, entra em Vales para desconto na folha

## 2026.10.24 (2026-10-21)
### Melhorado
- **Portal do Colaborador no celular**: as abas ganharam área de toque maior (44 px de altura) e a aba aberta fica destacada (fundo e negrito) — mais fácil acertar e saber onde está

## 2026.10.23 (2026-10-21)
### Novo
- **📶 Portal — mandar fotos com internet fraca**: folha de ponto, atestado e documento pessoal usam o **envio leve** — a foto é compactada no próprio celular (de 3–12 MB para algumas centenas de KB) e fica guardada no aparelho; sem internet aparece *📵 guardado no celular* e o envio sai sozinho quando a conexão voltar (ou na próxima vez que o portal abrir), sem duplicar
- **🩺 Atestado médico pelo Portal**: foto do atestado + primeiro dia e quantos dias (CID opcional). Em Aprovações o RH confere com a foto, corrige se precisar e, ao aprovar, o atestado entra em *🩺 Atestados* com a foto
- **🪪 Documento pessoal pelo Portal**: foto de RG, CPF, CNH, CTPS, comprovante de endereço, certificado de curso... Ao aprovar, vai para a pasta digital do funcionário (*📁 Arquivo Digital*)
### Melhorado
- **Portal do Colaborador**: as 10 abas ficam em duas linhas no celular (sem rolar de lado)

## 2026.10.22 (2026-10-21)
### Novo
- **📷 Folha de ponto pelo Portal**: em **📝 Solicitar → Folha de ponto** o colaborador tira foto da folha (ou envia o PDF), escolhe o mês e manda para o RH — depois entrega o papel
- **✅ Aprovações — conferir a folha**: o RH vê a folha, clica **🔎 Ler horários da folha** (leitura automática; se não der, digita) e confere numa tabela dia a dia **folha × ponto do sistema** (✅ igual, ⚠️ diferente, ➕ só na folha, ❓ só no sistema). Nos dias diferentes o RH escolhe o que vale; **Aprovar e lançar** grava no ponto e recalcula as horas
- **📄 Folhas de papel**: nova aba em Aprovações com quem mandou a foto e ainda não entregou o papel, com o botão **Folha recebida**

## 2026.10.21 (2026-10-21)
### Corrigido
- **⏱️ Registrar Ponto — importação por foto/PDF gravava no mês errado**: todos os dias lidos da folha iam para **janeiro de 2024**, qualquer que fosse a folha (e, sem mês no cabeçalho, o sistema assumia dezembro de 2025). Agora a tela pede o **Mês da folha** e os dias são gravados nele; dia que não existe no mês (31 de setembro, por exemplo) é ignorado. Quem já importou folhas por foto deve conferir em *Relatórios de Ponto* se há registros soltos em janeiro de 2024

## 2026.10.20 (2026-10-21)
### Novo
- **⏱️ Registrar Ponto — importar folha por PDF**: a **📷 Importação por Foto ou PDF (OCR)** aceita PDF além das fotos, e dá para misturar os dois no mesmo envio. Cada página do PDF (folha escaneada, por exemplo) é lida como uma folha, com o resultado por página

## 2026.10.19 (2026-10-21)
### Corrigido
- **📲 Portal do Colaborador — instalar no Android**: no sistema na nuvem o botão **Instalar** não abria a instalação do Chrome (caía sempre no "use os três pontinhos") e o *Instalar app* do menu instalava o sistema inteiro, que abria na tela de login. Agora instala o **Meu Portal**, que abre direto no portal da pessoa — pelo botão ou pelo menu
### Melhorado
- O convite **📲 Instale o Portal no celular** desceu para o fim da tela, depois das abas; avisos do RH e comunicados continuam no topo

## 2026.10.18 (2026-10-21)
### Melhorado
- **🔧 Estoque de Peças — importar planilha** pronta para a próxima versão da biblioteca de planilhas (pandas 3): com ela, a importação travava com erro quando quantidade, mínimo, máximo, custo ou quantidade por embalagem vinham como texto (ex.: *3,0*). Hoje o sistema usa a versão anterior e não muda nada no uso

## 2026.10.17 (2026-10-21)
### Corrigido
- **🔧 Estoque de Peças — fotos**: quando a busca de fotos na internet falhava (internet caída ou o site de busca limitando os acessos, comum na nuvem), a peça era marcada como *sem foto* e a busca automática nunca mais tentava — numa importação grande, dezenas de peças de uma vez. Agora a falha não marca nada: a busca automática espera 10 minutos e tenta de novo. Peça que a busca realmente não achou continua sem insistir (use **🖼️ Foto** na ficha)

## 2026.10.16 (2026-10-21)
### Melhorado
- **Visual padronizado (base da repaginada)**: letra **Inter** em todo o sistema; títulos de tela, números das métricas e cantos arredondados com o mesmo tamanho em todas as telas; avisos (✅ ⚠️ ❌) e cores dos gráficos com os mesmos verde, laranja, vermelho e azul dos cartões. Vale para os 8 temas
- **💾 Salvar tema como padrão** não apaga mais essas definições (antes regravava a configuração só com as 5 cores). No tema 🌙 Escuro, a cor do fundo secundário e do texto salvos passam a ser as mesmas da tela

## 2026.10.15 (2026-10-21)
### Corrigido
- **🔑 Reset de Emergência**: se a senha era trocada mas o usuário inativo não conseguia ser reativado, a tela mostrava só o sucesso e ele continuava sem entrar. Agora avisa *A senha mudou, mas o usuário continua inativo* para tentar de novo

### Melhorado
- **Menu mais rápido com a nuvem instável**: se a consulta do perfil de acesso falha (conexão com o banco caiu), o sistema usa o nível do usuário por 1 minuto antes de tentar de novo, em vez de tentar a rede ~90 vezes a cada tela
- Falhas que antes passavam em silêncio agora ficam registradas no log: secrets da nuvem ilegíveis (o sistema cairia no banco local sem avisar), CPF cifrado com uma chave desconhecida, reajuste salarial gravado sem o histórico e envio de webhook não registrado
- Portal do Colaborador reorganizado internamente (lógica separada das telas), sem mudança no uso

## 2026.10.14 (2026-10-20)
### Corrigido
- **"Reside na Propriedade" = *Própria*** em funcionários cadastrados antes do campo existir ou vindos da importação/recrutamento: era o valor padrão de uma migração antiga, que nenhuma tela oferece, e saía assim na ficha em PDF (o 📝 Editar mostrava *Não*). A migração 4.20 troca por **Não** (também o *Nao* sem acento) e as inserções novas sem o campo passam a gravar **Não**. Quem mora na propriedade precisa estar marcado como **Sim** no Editar


### Corrigido
- **Telas que não atualizavam depois de salvar**: ao gravar, o sistema limpa as consultas guardadas em cache que dependem da tabela — mas procurava as funções numa lista fixa de módulos sem `utils.dashboard_kpis_rh`, e a tela do Banco de Horas e a lista de Atestados nem estavam registradas. Agora procura em qualquer tela. Efeitos que somem: **🏦 Banco de Horas** com o saldo e os créditos antigos por até 2–5 min depois de um lançamento; **🩺 Atestados** sem o atestado recém-lançado na lista por até 2 min; **KPIs de RH** (absenteísmo) com dados velhos depois de lançar atestado, férias ou ocorrência
- **Funcionário recém-admitido ou demitido demorava até 5 min** para aparecer/sumir nas listas de seleção de 18 telas (Advertências, Afastamentos, CAT, Cursos NR, DDS, Desligamento, Folha Mensal, Onboarding, PPP, Vales…)
- **Diarista: adicional noturno a 20%** (regra urbana) no cálculo do pagamento; agora usa a regra da empresa (padrão rural lavoura: **25%**), como o resto do sistema
- **📝 Editar funcionário**: turno fora da lista virava *T.B* ao salvar; **grau de instrução** e **estado civil** em branco eram gravados como *Fundamental Incompleto* e *Solteiro(a)*. Agora o turno é mantido e os campos em branco ficam como **Não informado**
- Data do cadastro de curso NR e de documento do PCMSO, e a validade do Arquivo Digital, contavam o dia em UTC: depois das 21h ficavam com a data de amanhã

## 2026.10.12 (2026-10-20)
### Corrigido
- **🏖️ Férias "VENCIDAS" no cartão de Funcionários antes da hora**: o cartão marcava vencidas com 12 meses sem férias. Pela CLT, com 12 meses o funcionário **adquire** o direito (art. 130) e a empresa ainda tem **mais 12 meses para conceder** (art. 134); só depois disso as férias estão vencidas e são pagas em dobro (art. 137). O cartão agora mostra 🟢 **Em dia**, 🟡 **A conceder — prazo em N dias**, 🟠 **Conceder em N dias** (últimos 60 dias) ou ⛔ **VENCIDAS (N períodos)**. As partes de férias fracionadas contam uma vez e os períodos são quitados do mais antigo para o mais novo
- **🏖️ Férias — Alertas de Período Aquisitivo** marcava "VENCIDA (Risco de Dobra)" com 10 meses do período **que ainda estava correndo** (nem dava direito) e não via período antigo sem férias. Agora usa a mesma regra do cartão e mostra o **prazo para conceder**
- **🚨 Alertas / Início — férias**: quem tinha tirado férias **uma vez** nunca mais recebia alerta, mesmo com períodos vencidos depois. Agora cada período é conferido pela mesma regra

## 2026.10.11 (2026-10-20)
### Corrigido
- **📝 Editar funcionário trocava a escala para 12x36**: quando a escala gravada (ex.: `5X2`, `4X2`, `5X1`) não estava igual a uma opção da lista, o campo abria em *12x36* e o **Salvar** gravava essa escala sem aviso, mesmo mexendo só no telefone. Agora a escala atual aparece selecionada e só muda se você escolher outra
- **Escala "5x2 (Seg-Sex)"** escolhida no cadastro contava sábado e domingo como dia normal (H1) no cálculo do ponto; agora sábado é H2 e domingo H3, como no 5x2

## 2026.10.10 (2026-10-20)
### Adicionado
- **📣 Aviso prévio para assinar** (🚪 Desligamento, passo 1️⃣): aviso do empregador **indenizado** ou **trabalhado** e o **pedido de demissão** do funcionário (cumpre, pede dispensa ou não cumpre), já preenchidos com nome, CPF, função, admissão e as datas (o aviso conta do dia seguinte — Súmula 380 TST). No trabalhado, a redução da jornada: **rural, 1 dia de folga por semana** (Lei 5.889/73, art. 15), ou urbana (CLT art. 488); os dias a mais da Lei 12.506 saem como indenizados. Assinaturas do empregador e do funcionário (*ciente em*) e duas testemunhas para o caso de recusa. Botões **📄 Gerar**, **⬇️ Baixar** e **🖨️ Imprimir**
- **Aviso trabalhado na rescisão sem justa causa**: 30 dias cumpridos, com o acréscimo proporcional indenizado e projetado
- **Pedido de demissão**: aviso cumprido, dispensado pela empresa ou **não cumprido — desconto de 30 dias** (CLT art. 487, §2º)
- **Contratos a prazo**: término (experiência, determinado, safra — com a indenização de 1/12 por mês da Lei 5.889/73, art. 14, opcional), **rescisão antecipada pelo empregador** (art. 479: metade dos dias que faltavam + multa de 40%) e **pelo empregado** (art. 480: desconto até o mesmo limite)
- **Descontos na rescisão**: 1ª parcela do 13º já paga e vales/adiantamentos do mês (preenchidos com os vales lançados)
- **📜 Rescisões registradas** (Calculadora de Rescisão): guarda o cálculo, controla o **prazo de 10 dias** para pagar (CLT art. 477, §6º) e avisa a atrasada (multa de um salário, §8º); marca como paga e emite o TRCT de novo (migração 4.19: tabela `rescisoes`)

### Alterado
- O **Desligamento** abre a Calculadora de Rescisão já com o funcionário, a **data** e o **tipo** escolhidos lá
- **FGTS do mês** da rescisão calculado sobre saldo de salário, horas do banco, 13º e aviso indenizado (Súmula 305 TST) — antes era 8% do salário-base
- As horas do banco de horas pagas na rescisão entram na base do INSS e do IRRF (são horas extras)
- O TRCT mostra o prazo de pagamento, o término previsto do contrato e os descontos novos

### Corrigido
- **IRRF da rescisão cobrava imposto sobre o aviso prévio indenizado**, que é isento (Lei 7.713/88, art. 6º, V). Numa demissão sem justa causa com salário de R$ 5.000 e 8 anos de casa, descontava R$ 2.315,96 a mais do líquido
- **TRCT descrevia errado o aviso prévio**: na justa causa saía "Trabalhado – N dias" (não há aviso) e no pedido de demissão saíam os dias proporcionais (o funcionário deve só 30)

## 2026.10.9 (2026-10-20)
### Alterado
- **Ajuda de cada tela** explica onde corrigir, excluir ou anular um lançamento e os PDFs novos: Advertências, Agenda de Exames (guia de encaminhamento), Atestados, Avaliação 360° (resultado em PDF), Banco de Horas, CAT, CNH, Cursos NR, DDS (lista de presença), Ferramentas (termo de entrega), Gestão de Contratos, Histórico Salarial, Jornada 12x36 (desfazer escala salva), NR-31 (checklist em PDF), Onboarding, Ordem de Serviço, PDI, Recrutamento, Sucessão, Transporte Rural (lista de passageiros) e Monitoramento de Calor
- **🖨️ Imprimir** citado na Ajuda de Contrato PDF, EPI, Ocorrências, PPP, Adiantamentos e Vales, Relatórios de Ponto, Pagamentos e Trabalhistas e Funcionários

### Corrigido
- A Ajuda de **Atestados**, **Banco de Horas**, **Histórico Salarial** e **Cursos NR** ainda mandava excluir digitando o ID, numa tela que não existe mais

## 2026.10.8 (2026-10-20)
### Adicionado
- **🏖️ Venda de 10 dias de férias (abono pecuniário — CLT art. 143)**: campo *💰 Dias vendidos* no agendamento, limitado a 1/3 das férias. O abono e o 1/3 sobre ele entram no líquido **sem INSS (art. 144) nem IRRF**; aviso e recibo mostram os dias vendidos. **Termo de venda de férias** em PDF (o requerimento do funcionário, com o valor estimado) para assinar (migração 4.18: `ferias.abono_dias`)
- **👥 Férias coletivas (art. 139)**: lança o mesmo período para uma equipe inteira, preenchendo a escala; deixa de fora, com o motivo, quem já tem férias no período ou já teve 2 coletivas no ano; mínimo de 10 dias. **Comunicado de férias coletivas** em PDF com a ciência de cada funcionário, o empregador e **4 testemunhas** (migração 4.18: `ferias.coletiva`)
- **📄 TRCT para assinatura**: Termo de Rescisão do Contrato de Trabalho numa página, com empregador, trabalhador (CPF, PIS, CTPS), contrato, verbas, descontos, líquido e assinaturas. FGTS do mês e multa saem como nota (vão para a conta vinculada). A **Calculadora de Rescisão** e a aba Rescisão de **Pagamentos e Trabalhistas** geram o mesmo documento
- **🛡️ Estabilidade provisória**: novo tipo *Gestação confirmada (estabilidade)* em Afastamentos e quadro **Estabilidades em vigor** no Painel (gestante e maternidade/adoção: 5 meses após o parto/início; acidente B91: afastado e 12 meses após a alta). A Calculadora de Rescisão avisa quando o funcionário é estável na data da demissão — vermelho para sem justa causa/acordo, amarelo para justa causa e pedido de demissão (CLT art. 500)
- **🖨️ Imprimir** ao lado do download de todos os documentos que se assinam — abre a impressão do navegador sem salvar o arquivo: férias (aviso, recibo, termo de venda, comunicado das coletivas), TRCT, advertência, comunicado de afastamento, guia de ASO, CAT, contrato, lista do DDS, ficha de EPI, termo de ferramenta, avaliação, OS NR-01, ficha do funcionário, inspeção NR-31, ocorrências, onboarding, PDI, PPP, lista de passageiros, recibo de vale, registro de calor, espelho e carta de ponto, 13º e holerite
- **✏️ Editar e 🗑️ excluir** (com confirmação) nas telas que só lançavam: advertências, afastamentos, agenda de exames, atestados, avaliação, banco de horas, CAT, CNH, cursos NR, DDS, ferramentas, gestão de contratos, histórico salarial, jornada 12x36, NR-31, onboarding, ordem de serviço, PDI, recrutamento, sucessão, transporte rural e calor
- **PDFs novos**: lista de presença do DDS, checklist de inspeção NR-31, termo de entrega de ferramenta, guia de encaminhamento para ASO, lista de passageiros da viagem, registro de leituras de calor, checklist de onboarding, PDI e resultado da avaliação

### Alterado
- O termo de rescisão antigo de **Pagamentos e Trabalhistas** (que listava FGTS do mês e multa junto das verbas pagas, sem somar no líquido) foi trocado pelo TRCT

### Corrigido
- **Backup automático na nuvem parava sem aviso**: um erro dentro do laço do Turso (ex.: falha num import) fazia o app passar a fazer backup só do arquivo local — inútil na nuvem — e o backup diário no Drive deixava de acontecer. Agora o erro é registrado e tentado de novo na hora seguinte
- **Ajuda** atualizada: Férias, Calculadora de Rescisão, Pagamentos e Trabalhistas, Afastamentos e Primeiros Passos

## 2026.10.4 a 2026.10.7 (2026-10-13 a 2026-10-19)
### Alterado
- **Abas que não cabem quebram linha** (Configurações, Pagamentos, WhatsApp, e-Social...) em vez de esconder as últimas atrás da setinha; no celular continua a rolagem
- **Abastecimento**: os atalhos de período (7d, 30d, 1 ano, Tudo) viraram um único controle — no celular eram 5 botões empilhados
- **Funcionários**: paginação com botões de página e título "Gestão de Colaboradores"
- **Ocorrências ↔ Advertências** e **Configurações → Legais ↔ Tabelas Legais**: atalho de uma tela para a outra, explicando o que fica em cada uma
- **Groq sem chave** aparece em amarelo (é opcional), não mais como erro vermelho; **Gerenciar Backups** diz se o banco é a nuvem (Turso) ou o arquivo local
- **📦 Estoque de Peças com cartões coloridos**, como no Insumos: Início, Consultar (e a ficha da peça), Reposição, Histórico, Pedidos de Compra (lista, pedido aberto e histórico de preços), Relatórios (inclui a curva ABC nas cores do gráfico e o valor parado), Ordens de Serviço e Revisões. Vermelho/amarelo só quando há algo a resolver
- **🌱 Insumos Agrícolas com cartões coloridos**, no estilo da Lavoura: **Painel** (vermelho/laranja só quando há algo a resolver, com a explicação ao passar o mouse), **Estoque** (ok, abaixo do mínimo, negativos e zerados; saldo por local na ficha do produto), **Validades** (uma cor por situação), **Histórico** (total e cada tipo de lançamento) e **Relatórios**. Os gráficos mensais do Painel e dos Relatórios mostram os meses em português (*Mai/2026*, não *May/26*) e a tabela *Por mês* vem do mais recente para o mais antigo
- **🌾 Lavoura → 🛩️ Aplicações aéreas e 🚛 Chegadas a granel com novo resumo**, no estilo de Chuvas e Colheita: cartões, gráfico por mês (área por drone/avião; quantidade por produto) e **📋 Histórico mensal completo**. No granel, kg e t não se somam — aparecem lado a lado e o gráfico deixa escolher a unidade
- **🌾 Lavoura → 🚜 Colheita com novo resumo**, no mesmo estilo das Chuvas: cartões com toneladas colhidas, ATR médio, AR médio e mês com mais colheita; gráfico por mês (barras de toneladas + linha do ATR médio) e a tabela **📋 Histórico mensal completo** (toneladas, ATR, AR, dias de colheita e lançamentos). Os resumos por fazenda e por frente continuam
- **🌾 Lavoura → 🌧️ Chuvas com novo resumo**: cartões com mm no período, média mensal, mês mais chuvoso e leituras registradas; gráfico por mês (barras de mm + linha da média por leitura com chuva) e a tabela **📋 Histórico mensal completo** (total, média por leitura, *leituras c/ chuva* como "6 de 9" e total de leituras). Com várias fazendas, os mm são a média delas. Valores com uma casa e vírgula decimal, iguais no cartão, na tabela e no gráfico. Substitui as três métricas e o gráfico horizontal por fazenda
- **Busca rápida** (barra lateral): acha **todas as abas do menu**. Antes, 51 das 98 não apareciam, entre elas Estoque de Peças, Insumos, Abastecimento, Transporte Rural, Aprovações, Portal e Saúde do Sistema. Também ganhou palavras-chave como *diesel*, *placa*, *pneu*, *adubo* e *backup*
- **Frota única — a do ⛽ Abastecimento**: as listas de máquinas do **Estoque de Peças** (saída, O.S., pneus, consulta, compatibilidade) incluem os veículos do Abastecimento como *PLACA — MODELO*, menos os inativos. No **Transporte Rural**, *🚚 Puxar da frota do Abastecimento* preenche placa e modelo ao cadastrar um veículo
- **Abastecimento → Condutores ligados ao RH**: coluna *Situação no RH* (ativo, desligado ou terceiro), com nomes comparados sem acento. O condutor desligado no RH sai da lista do Novo lançamento, e o *Adicionar do RH* não oferece de novo quem já é condutor com outra grafia
- **🩺 Saúde do Sistema**: testa a conexão de **Peças, Insumos e Abastecimento**. O banco de cada módulo aparece como fora do ar, não configurado ou guardado em arquivo local na nuvem (perdido a cada reinício). Também avisa quando falta aplicar uma **migração** do banco. Na nuvem, deixa de cobrar o arquivo `.db` local (tamanho/WAL) e passa a ler as **Tabelas Legais** salvas no banco
- **Abastecimento sem a tela Log de Importações**: as importações agora aparecem na **Auditoria** do RH (*📥 Importações de planilhas — Abastecimento*); o registro continua sendo gravado e entra no backup
- **Sobre o Sistema** (Configurações) ganha **📦 Módulos de estoque**: versão de Insumos, Peças e Abastecimento e onde ficam os dados de cada um (substitui os "Sobre" que existiam dentro dos módulos)
- **Módulos sem página "Configurações"**: cada ajuste foi para a tela onde é usado. Insumos: regras dos avisos e do estoque mínimo dentro de 🔔 Avisos. Estoque de Peças (sai o grupo ⚙️ Sistema): regras em Reposição, almoxarifados como aba de Cadastrar Peça, nome da empresa em Pedidos de Compra, backup em Exportar. Abastecimento: o backup virou aba de 📥 Importar / Backup. Os "Sobre" (só a versão) saíram — a versão está no Changelog do RH

### Adicionado
- **🌾 Lavoura — corrigir e cadastrar sem sair da tela**: **✏️ Editar** em Chuvas, Colheita e Aplicações aéreas (antes só excluir e lançar de novo), com auditoria; a chuva não pode ir para um dia/fazenda que já tem leitura. **➕ Nova fazenda** ao lado do título e também em *Lançar chuva do dia* (a grade já mostra a nova), e **🗂️ Gerenciar fazendas** abre o Cadastros do Insumos para renomear, desativar ou juntar
- **🌾 Lavoura** (nova aba no menu **Operacional**, ao lado de 🌱 Insumos Agrícolas, no banco do Insumos; o perfil 🌱 Insumos também acessa): **🌧️ Chuvas** por fazenda (lança o dia de todas as fazendas numa grade, como na planilha; resumo em mm por mês e gráfico), **🚜 Colheita** (toneladas, ATR e AR por fazenda e frente, com médias ponderadas pelas toneladas), **🛩️ Aplicações aéreas** (drone ou avião, finalidade, área, produtos e prestador) e **🚛 Chegadas a granel** (adubo, calcário, gesso entregues direto na área: contam no consumo da fazenda, mas não mexem no saldo dos depósitos nem geram aviso de estoque). Exportação em Excel/PDF/Word, auditoria e backup incluídos; mesclar fazendas leva os registros junto (Insumos 1.14.0, estrutura 8: `chuvas`, `colheitas`, `aplicacoes_aereas`)
- **📥 Importar histórico da lavoura** (🌾 Lavoura, só administrador): lê da planilha do cliente as abas de chuvas, colheita, voos e chegadas da roça, com prévia e avisos antes de gravar. Entende datas digitadas de vários jeitos ('16,12,2024', '29/112024'), corrige o ano quando o título do bloco diz outro ("DEZEMBRO 2023" com datas em 2024), não aproveita blocos sem datas, converte toneladas para kg na chegada a granel e liga nomes de fazenda parecidos (ISRRAEL → ISRAEL), que viram apelidos para as próximas importações. Reimportar não duplica
- **Saúde do Sistema na Central de Alertas**: problemas graves aparecem sozinhos no Início como alerta *SISTEMA*, com check-up a cada 30 min e o clique levando à Saúde do Sistema. Entram banco do RH com problema, disco cheio, banco de módulo de estoque fora do ar e, na nuvem, backup do Drive atrasado
- **🗓️ Revisões por horas** (Estoque de Peças → Oficina): plano de manutenção preventiva por máquina (serviço a cada X horas). Mostra vencida, perto ou em dia pelo horímetro mais novo entre a O.S. e o Abastecimento. A **O.S. Preventiva** registra as revisões feitas, e as vencidas ou perto de vencer aparecem no Início do RH. Mecânicos também cadastram
- **⛽ → 🔧 Horímetro do Abastecimento na Mecânica**: para máquina da frota, a O.S. abre com a última leitura lançada no Abastecimento, e as horas rodadas dos pneus usam a leitura mais nova
- **💰 Custo por máquina** (Estoque de Peças → Indicadores): peças que saíram para a máquina + o lançado para a mesma placa no Abastecimento, por período
- **Desligamento → 📦 Nos módulos de estoque**: O.S. abertas em nome do funcionário (Peças), e se ele é condutor e os abastecimentos dos últimos 30 dias (Abastecimento)
- **Backup diário dos módulos de estoque** no Google Drive (`backups_modulos/`, 14 de cada), junto com o do RH. O último de cada módulo aparece em Gerenciar Backups → ☁️ Nuvem
- **⚖️ Pensão Alimentícia** (Folha & Cálculos): cadastro por funcionário conforme a sentença (% do bruto, % do líquido, % do salário mínimo ou valor fixo), processo e conta do beneficiário. A Folha Mensal e o Assistente de Folha descontam sozinhos e **deduzem a pensão da base do IRRF** (pensão sobre o líquido fecha a conta com o IRRF por repetição). Encerrar mantém o histórico; **comprovante anual em PDF** para o beneficiário (migração 4.16: `pensoes_alimenticias`)
- **🦺 Requisição de EPI pelo funcionário**: novo pedido no Portal (e em Aprovações) com EPI, tamanho, quantidade e motivo; ao aprovar, a entrega entra na ficha de EPI e baixa o estoque (sem estoque, fica pendente)
- **🧲 Recrutamento** (Funcionários): vagas, candidatos por etapa (inscrito → entrevista → aprovado/reprovado) e **contratação com um clique** — o aprovado vira funcionário com a função, equipe, salário e contrato da vaga, ganha o checklist de Onboarding e dispara o webhook de admissão. **Contratar os aprovados de uma vez** para a turma da safra (migração 4.15: `recrutamento_vagas`, `recrutamento_candidatos`)
- **🚪 Desligamento** (Funcionários): passo a passo com as devoluções pendentes (EPI, uniformes e ferramentas, com *Devolvido* que repõe o estoque), atalho para a Calculadora de Rescisão já no funcionário, baixa no cadastro (status Demitido, data e motivo), exame demissional na Agenda de Exames e botões para e-Social S-2299 e CAGED
- **💵 Adiantamentos e Vales** (Folha & Cálculos): lança vales e adiantamentos por competência, adiantamento quinzenal em lote (% do salário), recibo em PDF para assinar. A **Folha Mensal** e o **Assistente de Folha** descontam sozinhos os vales do mês (sem mudar a base de INSS/IRRF/FGTS); com a folha fechada o vale fica "descontado" e travado (migração 4.15: `vales`)
- **✉️ Envio por e-mail** (Configurações → 🔗 Integrações): SMTP com senha cifrada (ou Secrets `[email]`), e-mail de teste; campo **E-mail** no cadastro, na edição e na correção pelo Portal (migração 4.15: `funcionarios.email`). Botão **Enviar** no aviso/recibo de férias e no contrato
- **🔗 Webhooks pelas telas**: cadastro e histórico de envios em Configurações → 🔗 Integrações; eventos *funcionário cadastrado* (cadastro e Recrutamento), *funcionário desligado* e *solicitação aprovada* (antes só a batida de ponto pela API disparava, e o cadastro só existia pela API)
- **Férias**: botões por linha para **✏️ editar** (a escala acompanha), **📄 Aviso de férias** (CLT art. 135) e **Recibo de férias** (art. 145: férias + 1/3, INSS, IRRF e líquido) em PDF, e **🗑️ excluir com confirmação**
- **Contrato de Safra** (Lei 5.889/73) na tela Contrato PDF, com a safra/cultura e o término previsto
- **e-Social S-2220 (ASO)**: gera o XML dos exames realizados na Agenda de Exames
- **Ocorrências → 🤖 Classificar por IA**: sugere tipo, gravidade e ação a partir da descrição (Claude, Groq ou regras sem internet) e *Usar sugestão* preenche o formulário — o classificador existia mas não estava em nenhuma tela
- **Abastecimento ligado ao RH**: adicionar condutor escolhendo um funcionário do RH, situação da **CNH** de cada condutor e aviso no lançamento quando a CNH está vencida ou vencendo
- **Banco de Horas → Alertas de saldo crítico** com link de WhatsApp (seção existia sem tela)
- **Aviso automático de férias por WhatsApp** passa a rodar (1×/dia, se ligado no painel da aba Férias)

- **Insumos Agrícolas e Abastecimento mais limpos**: as telas internas viram abas (sem as bolinhas de opção; `segmented_control`, que só carrega a tela escolhida — `st.tabs` consultaria o banco de todas a cada clique). No Insumos, os avisos do topo (quadro do dia, faixa amarela e o aviso de ligar ao RH) viram um único bloco 🔔 Avisos retrátil, com o resumo no título. No Abastecimento, De/Até, atalhos e PDF/Excel ficam numa linha só (Dashboard, Custos, Frota e Histórico)

### Corrigido
- **📑 Tabelas Legais mostrava o INSS zerado e o Salvar estragava a tabela**: a tela lia campos que o arquivo não tem ("de"/"ate" em vez de "teto") e mostrava a alíquota em fração (0,1 em vez de 7,5%). Ao salvar, as faixas iam sem o teto e os cálculos voltavam em silêncio para a tabela embutida — o que se editava ali nunca valia. Agora mostra e grava o formato certo (INSS, IRRF, salário mínimo e FGTS)
- **🤖 Chatbot RH mostrava sempre "0 dias no ponto"**: lia uma tabela antiga que ninguém grava mais; agora lê os registros de ponto de verdade
- **Dados da empresa preenchidos sozinhos** em RAIS, EFD-Reinf, e-Social, DIRF, GFIP, CNAB, CAGED, PPP, Crachá, Fechamento e Relatório Executivo (vêm da ⚙️ Configuração Inicial). O CAGED vinha com um CNPJ fixo no código; agora só gera o TXT com um CNPJ de 14 dígitos
- **Confirmação antes de excluir** veículo (Abastecimento), peça "de vez" e almoxarifado (Estoque de Peças) e comunicado (Portal)
- **Números e datas no padrão brasileiro**: valores como `R$ 45,282.49`, `7.1%` e saldo `7.380000` agora aparecem `R$ 45.282,49`, `7,1%` e `+7,38 h` (métricas, cartões, tabelas, avisos e respostas do chatbot); campos de data em DD/MM/AAAA (antes 38 apareciam como AAAA/MM/DD); meses pelo nome em Escala, Jornada 12x36, CAGED, AFD, AEJ, DCTFWeb, GFIP, CNAB e Fechamento; Contrato PDF, Agenda de Exames, Gestão de Contratos e Arquivo Digital com calendário em vez de "AAAA-MM-DD" digitado; colunas com nome de banco (`salario_base`, `criado_em`, `placa`...) traduzidas
- **Textos em inglês**: "Choose options" virou "Escolha…" / "Todos" nos filtros; "None" sumiu da grade de Chuvas; o título do Changelog não mostra mais "##"
- **Emojis que viravam quadrado no Windows 10** (🪪 crachá, 🛞 pneus, 🛟 backup, 🩻, 🫀, 🪄) trocados por equivalentes que existem no sistema
- **👋 Boas-vindas** só ao entrar com a senha, não mais a cada F5; **título duplicado** na Central de Alertas removido
- **Perfil na barra lateral**: mostra o perfil do RBAC (Administrador, RH Operacional, Mecânico...) em vez de só Gestor/Operador
- **F5 em Arquivo Digital ou Configuração Inicial** (telas fora do menu) voltava ao Início; agora reabre a mesma tela
- **Tema escuro ilegível em vários pontos** (nunca tinha sido conferido): campos de data (caixa clara com números brancos, em mais de 30 telas), área de upload, menus internos de Lavoura e Insumos, botões de página/período e os cartões PGRTR · PCMSO · LTCAT. O botão escolhido nesses menus volta a aparecer destacado
- **Provisões**: os valores em R$ cortavam ("R$ 110.48…"); cartões em 2 linhas
- **Alerta de backup na nuvem**: olhava a pasta `backups/` do servidor, que na nuvem não recebe backups, e acusava backup ausente. Na nuvem, agora vale o backup do Turso no Drive (alerta *SISTEMA*)
- **🔒 API REST (modo servidor, porta 8001)**:
  - sem a variável `KITAGAWA_API_KEY` ela recusa as requisições (503); antes aceitava a chave pública `kitagawa-dev-key`, que estava no código, e expunha salários para a rede local;
  - `/funcionarios/ativos` e `POST /ponto` passaram a exigir a chave;
  - a página do QR escapa o nome;
  - a chave é comparada em tempo constante;
  - o horário de Brasília vale também quando a API sobe direto pelo uvicorn
- **📱 PWA**:
  - o service worker nunca registrava (caminho `/static/sw.js` errado); agora usa `./sw.js` e só guarda a "casca" do app (página, scripts, estilos, imagens e fontes), nunca dados;
  - ícone *maskable* próprio, com margem de segurança (antes era cópia do normal e o Android cortava o logo);
  - orientação livre;
  - o manifest injetado na nuvem passa a ter endereços absolutos para os ícones e o início
- **`health.health_para_alertas`** (saúde do sistema → alertas do RH): não gerava nada (comparava pelo nome errado do check e criava o alerta com parâmetros inexistentes). Ainda não é chamada por nenhuma tela
- **Recrutamento**: ao adicionar um candidato a seleção da vaga podia pular para outra (o rótulo com o número de candidatos era o valor do seletor) e a vaga recém-aberta não ficava selecionada
- **Aprovações aplicam o que aprovam**: férias aprovadas entram na tela Férias e na escala; abono vira *Dispensa* na escala; troca de escala troca Trabalho/Folga (e marca o substituto, agora escolhido da lista). Hora extra continua como autorização (o ponto já lança no banco de horas). Pedidos de férias/abono vindos do Portal apareciam como "None → None" para o gestor
- **Transporte Rural** liberado para os perfis RH Estratégico e RH Operacional (era o único item de Segurança do Trabalho fora deles) e agrupado com as outras telas de SST no menu
- **Assistente de Folha** no menu (Folha & Cálculos) e nas permissões — só abria pelo link da Ajuda
- **Alerta de banco de horas** consultava uma coluna que não existe (`saldo_horas`) e nunca mostrava ninguém
- **Envio de alertas de férias pela API do WhatsApp** importava um módulo inexistente e nunca enviava; no modo demonstração a API de WhatsApp fica desligada
- **Contrato PDF**: o campo Cargo vinha vazio (lia `cargo`; o cadastro grava `funcao`) e as linhas de assinatura quebravam em duas
- **Exclusões sem confirmação**: férias, modelo e histórico inteiro do WhatsApp, entrada de sucessão e inativação de curso NR (que também escondia erros e "inativava" ID inexistente) agora pedem a caixa de confirmação

### Removido
- Código sem uso: tela inicial antiga (`abas/home.py`), integração antiga com Google Forms (`utils/automacao_google.py`), `aba_analytics_ia` e `aba_visualizar_logs`, com os testes que só cobriam esse código
- **Portal do Colaborador protegido por PIN**: no 1º acesso o funcionário cria um PIN (confirmando os 4 últimos dígitos do CPF); 5 erros bloqueiam por 15 min; o aparelho pode ficar lembrado por 30 dias; *Sair* esquece o aparelho. No RH (aba Portal do Colaborador): situação do PIN, **Gerar link novo** (o link/QR antigo para de funcionar) e **Resetar PIN**. Links já distribuídos continuam valendo até gerar um novo (migração 4.13, `portal_acesso`)
- **Ajuste de ponto** pelo Portal e na aba Aprovações (esqueci de bater / horário errado): ao aprovar, os horários são gravados no ponto do dia e as horas recalculadas
- **Portal → Documentos**: informe de rendimentos por ano, demonstrativo do 13º, comprovante de cada período de férias e os documentos entregues pelo RH — sem precisar pedir
- **Portal → "Li e estou ciente"** em comunicados e no holerite de cada mês, com data e hora; o RH vê quem deu ciência e quem falta (`portal_ciencias`)
- **Portal → Saúde e Segurança**: próximos exames (ASO), cursos NR com vencimento e EPIs recebidos
- **Portal → Apontamento**: dia de hoje contornado, feriados marcados (🎉 + lista do mês) e download em **PDF** e **PNG**
- **Correção de dados pelo Portal** (e na aba Aprovações): escolhe um ou mais dados reais do cadastro (telefone, endereço, estado civil, escolaridade, RG, PIS, CTPS, título, dados bancários, dependentes), vê o valor atual e informa o correto; ao aprovar, o RH clica em *Aprovar e atualizar cadastro* e os valores são gravados no cadastro (com auditoria). Nome e CPF continuam só pelo cadastro
- **Espelho de ponto em PDF no Portal do Colaborador** (aba Espelho → *Baixar espelho em PDF*)
- **Portal do Colaborador instalável no celular**: convite *📲 Instalar* no topo do Portal. No Android/Chrome abre a instalação nativa (manifest próprio com o link pessoal como `start_url`, então o ícone abre direto no Portal); no iPhone mostra o passo a passo do Safari (*Compartilhar → Adicionar à Tela de Início*). Some quando o Portal já está aberto como app
- **Pedido de documento entregue em PDF** (Aprovações → Pendentes): ao aprovar, o sistema gera o documento já preenchido com o cadastro e a empresa — *Declaração de vínculo empregatício*, *Declaração de horário de trabalho* (com linha para assinatura do RH) e *Comprovante de rendimentos* (informe da DIRF do ano escolhido). Dá para conferir a prévia antes e, se preferir, anexar uma versão assinada; *Nada consta / Outros* exige anexo. O documento fica no banco (`solicitacoes_anexos`, migração 4.12) e o funcionário baixa no Portal do Colaborador; o RH baixa de novo pelo Histórico
- **Aviso de resposta no Portal do Colaborador**: pedidos aprovados ou negados aparecem no topo ("🔔 respostas novas do RH"), com a observação do gestor e o botão de baixar o documento; somem ao clicar em *Ok, entendi* (`visto_portal`)
- **Portal do Colaborador (RH) → enviar o link**: botões *📋 Copiar link*, *💬 Enviar pelo WhatsApp* e *🌐 WhatsApp Web* ao lado do QR. A mensagem já vai pronta com o link e a explicação do PIN, para o telefone do cadastro (sem telefone, o WhatsApp abre para escolher o contato)
- **Ajuda → Portal do Colaborador** atualizada: PIN, aparelho lembrado, instalar no celular, as 10 abas, respostas dos pedidos, segurança do link e ciência
- **QR Ponto → Portal do Colaborador**: depois de bater o ponto, a confirmação e a página "Meu Ponto" têm o botão *Abrir meu Portal do Colaborador*
- **Tela de login**: botão ☀️/🌙 para trocar entre login escuro e claro — o sistema abre no tema escolhido (só nessa sessão; o padrão de todos continua o de Configurações); aviso *Esqueceu a senha? Procure um administrador do sistema*
- **Bloqueio por IP**: 5 senhas erradas bloqueiam o endereço por **10 minutos** em todas as sessões (antes: 60 s só naquela aba, e recarregar a página zerava). Fica no log de acessos como `LOGIN_BLOQUEIO_IP`
- **⛽ Abastecimento** (`modulos/abastecimento`, categoria Estoque): o app separado de Gestão de Abastecimento virou aba do RH, **no mesmo banco Supabase de antes** (Secrets `[abastecimento]` ou `[supabase]`, `url`/`key`). Login, perfil e tema são os do RH (admin/gestor = administrador do módulo; novo perfil RH **⛽ Abastecimento** = operador); nada é gravado na tabela de usuários do abastecimento. Telas: Dashboard, Frota, Custos, Novo Registro, Registros, Importar Planilhas, Veículos, Condutores, Log de Importações, Histórico (admin) e Backup. No modo demonstração usa dados de exemplo. App original arquivado em `../_apps_antigos/abastecimento`

### Alterado
- **Changelog único**: os históricos de Estoque de Peças, Insumos e Abastecimento (apps separados) foram juntados no fim deste arquivo; as telas desses módulos apontam para o menu 📋 Changelog
- **Logo única** (`logo.png` na raiz): removidas as 4 cópias idênticas em `utils/` e nos módulos
- **Limpeza de arquivos repetidos**: removidos `utils/dashboard_dados.py` (cópia velha de `abas/dashboard_dados.py` — os testes do dashboard testavam ela, agora testam o arquivo real), `_gitignore`, `tests/tabelas_legais.json` (o teste de descontos passa a conferir o da raiz), `LICENSE.txt` vazio, `estrutura do programa.txt` (desatualizado desde 2026-07) e o atalho `KITAGAWA.lnk` do git; `gerar_excel_teste.py`/`gerar_pdfs_teste.py` foram para `tests/`; `modulos/mecanica/requirements-dev.txt` (quebrado) juntado ao `requirements-dev.txt` da raiz

### Menu lateral e Início
- **Menu lateral em 4 seções** (Pessoas & RH · Gestão & Estratégia · Operacional · Configurações), categorias em Title Case com ícones Material (traço fino, cor do tema) e seta ao lado do nome. A categoria *Gestão* saiu: CAGED foi para Obrigações Legais; Atestados, Ocorrências, Advertências, Afastamentos e WhatsApp para Funcionários
- **Menu reorganizado**: *Alertas* virou item fixo logo abaixo do Início (com o contador). Categorias novas **Acompanhamento** (Aprovações, Portal do Colaborador, WhatsApp, Atestados, Afastamentos, Advertências, Ocorrências) e **Inteligência Artificial** (IA Avançada, Chatbot RH, Burnout); *SST / Compliance* dividida em **Saúde Ocupacional** e **Segurança do Trabalho**. Funcionários recebe Contrato PDF, Validação de Cadastro, Gestão de Contratos e Histórico Salarial; Banco de Horas vai para Ponto & Escala; Provisões e Simulador de Reajuste para Folha; Heatmap de Absenteísmo para Relatórios; Período Operacional para Sistema; Obrigações Legais por frequência (mensais, anuais, Portaria 671, banco). *Importar Funcionários*, *Ponto App Móvel* e *Tabelas Legais* ficam sempre no fim da categoria, mesmo com ordem salva. Quem salvou uma ordem própria em Configurações vê a nova ordem depois de *Restaurar ordem original*
- **AFD e AEJ numa tela só**: o menu tem **AFD / AEJ (671/2021)**, com as abas *🕓 AFD — marcações de ponto* e *🗓️ AEJ — jornada apurada* (antes eram AFD Ponto e AEJ Jornada, separados). Os nomes antigos em favoritos, links e na ordem salva levam à tela nova
- **CNAB numa tela só**: o item do menu agora se chama **💳 CNAB**, com as abas *📤 Remessa — gerar arquivo* (antigo CNAB 240) e *📥 Retorno — resultado do banco* (antigo CNAB Retorno, que saiu do menu). Os nomes antigos em favoritos, links e na ordem salva do menu levam à tela nova, na mesma posição
- **Heatmap de Absenteísmo virou aba de Absenteísmo** (*🔥 Mapa de calor — dia × semana*), ao lado de Por Período e Por Atestados; saiu do menu. Favoritos, links salvos e sessões abertas com o nome antigo caem na tela nova (`ABAS_JUNTADAS` em `menu_config.py`)
- **Chatbot RH mais útil**: entende quem e quando na própria pergunta (gestor/admin): *"ponto cleonice julho 2026"* traz o ponto dia a dia da Cleonice naquele mês, mesmo com erro de digitação no mês ou com "07/2026"; nome que combina com mais de uma pessoa faz o bot perguntar qual. Passa a saber dos pedidos ao RH e a situação de cada um, exames, cursos NR, EPIs e alertas do funcionário; gestor/admin pergunta pela empresa (*"quem está com férias vencidas?"*, *"quantas aprovações estão pendentes?"*). Cada resposta traz um atalho para a tela do assunto (*Abrir Férias →*); os exemplos de perguntas passam pela IA (antes davam respostas fixas); respostas até ~400 palavras (antes eram cortadas em ~250). O Groq continua como motor principal
- **Uniformes** em Segurança do Trabalho, logo abaixo do EPI
- **Início mais limpo**: alertas urgentes agrupados por tipo (ex.: "5 casos de férias vencidas" num cartão só, com *Resolver*), mostrando até 6 problemas diferentes em vez de 6 cartões iguais; indicadores *Alertas urgentes* (mesma conta do contador do menu) e *Aprovações pendentes*; Período Operacional e Sazonalidade só aparecem quando têm o que mostrar; botões dos cartões na largura do cartão (o estilo alto dos atalhos valia para a página toda); Acesso Rápido atualizado para o menu novo (Portal do Colaborador, Agenda de Exames, Uniformes em Saúde e Segurança, KPIs de RH)
- **Alertas com atalho**: cada alerta (Central de Alertas e Início) tem *Resolver em … →*, que abre a tela certa (Férias, CNH, EPI, Cursos NR, Backups…); a tela mostra no topo qual alerta está sendo resolvido e o botão *← Alertas*. Experiência e aniversário abrem Funcionários já buscando a pessoa
- **Aprovações nos alertas**: cada pedido pendente aparece na Central de Alertas (alta prioridade a partir de 3 dias de espera), lido na hora; no Início, cartão *Aprovações* com os pedidos por tipo junto aos avisos de estoque
- **Animações**: ao abrir uma categoria do menu, os itens entram em cascata; as abas das telas também entram em cascata e o conteúdo surge suave ao trocar de aba (desligado se o sistema pedir menos movimento)
- **Alertas e aprovações** deixaram de ser blocos vermelho/azul no topo do menu: viram um contador cinza ao lado de *Alertas* e *Aprovações* (e da categoria, quando fechada)
- **Início em largura total**: sem a coluna da direita; alertas críticos e avisos de estoque numa grade única de 3 colunas; Período Operacional, Aniversários e Sazonalidade lado a lado; Acesso Rápido na largura toda

### Corrigido
- **Portal do Colaborador fora do ar na nuvem** ("no such column: visto_portal"): no Turso, as migrações 4.10 e 4.12 percorriam o resultado com `for` (o cursor da libsql não aceita), o erro era engolido e a versão gravada sem criar nada. A **migração 4.14** cria a coluna `visto_portal` e o índice `idx_hist_usuario` que faltaram; se falhar, não grava a versão e tenta de novo no próximo boot
- **Portal do Colaborador**: com um documento entregue pelo RH, o Portal quebrava (`StreamlitDuplicateElementKey`) — o mesmo botão de baixar aparecia nas abas Documentos e Solicitar com a mesma chave
- **AEJ / AFD na nuvem**: a lista de funcionários era lida com o mesmo `for` sobre o cursor e quebraria no Turso
- **Estoque de Peças na nuvem**: a conexão de leitura com o Turso ficava em cache para sempre e, depois de um tempo parada, dava erro (`ValueError` da libsql) ao abrir a tela; agora descarta a conexão vencida e tenta de novo
- **Portal do Colaborador (RH)**: a caixa "Link pessoal" continuava mostrando o link anterior ao trocar de funcionário (o QR estava certo)
- **Migração nova não rodava na nuvem depois de publicar**: a inicialização do banco ficava em cache por processo (`_boot_banco_uma_vez`) e o Streamlit Cloud nem sempre reinicia o processo ao publicar — a 4.12 (`solicitacoes_anexos`, `visto_portal`) só rodaria com *Reboot*. O cache agora depende da versão do schema
- **Solicitações**: depois de enviar, a observação (e os demais campos) continuava escrita — no Portal e na aba Aprovações
- **Aprovações**: o formulário de *Documento* não perguntava qual documento (o pedido aparecia como "Documento: —") e o de *Correção Cadastral* não perguntava campo e valor
- **Segurança — histórico de ponto pelo QR**: o link `?historico=` levava só o nome em base64; qualquer um montava o link de outro funcionário. Agora usa o token assinado do Portal (HMAC). QR Codes pessoais impressos antes desta versão precisam ser gerados de novo
- **Modo demonstração** não abria: o `dados_exemplo.py` dos insumos tinha ido para `tests/` (a cópia de demonstração não leva essa pasta); agora fica em `modulos/insumos/`
- **Login**: o texto digitado nos campos ficava invisível (branco sobre fundo claro na 1.65); com senha errada, usuário e senha agora voltam vazios
- **Tema 🌙 Escuro**: no Início, os nomes nos cartões de alerta e os aniversariantes ficavam invisíveis; o título do expander *⚙️ Ações do sistema* (e de qualquer expander) aberto e os avisos flutuantes ficavam brancos sobre fundo claro

## 2026.10.3 (2026-10-12)
### Alterado
- **Adicional noturno rural** (`calculos_pagamento.regra_noturno`): a regra virou configuração da empresa (Configurações → ⚖️ Legais → 🌙 Adicional Noturno). Padrão novo: **rural lavoura, 21h–5h, +25%** (Lei 5.889/73); opções rural pecuária (20h–4h, +25%) e urbana (22h–5h, +20%, o cálculo anterior). Vale para o valor nos relatórios de ponto, fechamento, Folha Mensal e Assistente de Folha; o Recálculo em Lote agora também reconta as horas noturnas
- **DSR sobre horas extras** (`calcular_dsr_mensal`): passa a ser **valor das extras do mês (com 50%/100%) ÷ dias úteis × domingos e feriados do mês**. Antes usava as horas extras × hora normal, sem o adicional, e dava valor menor
- **Ajustes gravados no banco** em vez de arquivo no servidor (no Streamlit Cloud o disco volta ao original a cada reinício): tabelas legais (`constantes_trabalhistas.salvar_tabelas_legais`), ordem do menu, favoritos e tema padrão. O arquivo continua como cópia e fallback. Tabelas salvas passam a valer **na hora** (antes só depois de reiniciar)

### Corrigido
- **Limpeza de funcionários/ponto na nuvem apagava os dados reais** com backup só do arquivo local: agora faz backup do Turso antes (e do Drive, se configurado) e **cancela** se ele falhar. Reset total e backup/exportar/restaurar de arquivo ficam ocultos na nuvem (Configurações), com aviso para a guia ☁️ Nuvem
- **Recuperação de Emergência** avisa na nuvem que trata só do arquivo local
- **Auditoria**: com a busca vazia, o log de acessos e o log do sistema sumiam
- **Saúde do Sistema na nuvem**: "Backup recente" olhava a pasta local e acusava falta de backup; agora confere o histórico de backups da nuvem
- **Ajuda**: as últimas 12 páginas reescritas (grupo Sistema, Primeiros Passos, Tutorial) e as páginas afetadas pelas mudanças acima

## 2026.10.2 (2026-10-07)
### Adicionado
- **Backup do banco na nuvem dentro do app** (`utils/backup_turso.py`, guia "☁️ Nuvem (dados reais)" em Gerenciar Backups): copia o Turso inteiro para um `.zip` sob demanda (download e/ou Google Drive). Antes o backup do app só copiava o arquivo local, que na nuvem não tem os dados reais
- **Backup automático diário no Google Drive** (`utils/backup_scheduler.py`): no modo Turso checa de hora em hora — e logo ao acordar da hibernação do Streamlit Cloud — se o backup do dia já está em `backups_turso/`; mantém os 14 mais recentes
- **Restaurar backup pelo app** (guia ☁️ Nuvem, só admin/gestor): arquivo do computador ou do Drive; confirmação com caixa + digitar RESTAURAR; salva automaticamente o estado atual antes; restaura tabela a tabela com reconexão e conferência de contagem se o stream do Turso cair
- **Testes** (`tests/test_backup_turso.py`, +11)

### Corrigido
- **App travando na nuvem enquanto tarefas de fundo rodavam**: o driver do Turso (`libsql`) segura o GIL do Python durante cada consulta, inclusive esperando a rede — qualquer thread de fundo consultando o banco congelava as telas de todos os usuários. Sincronização do ponto e backup automático agora rodam num processo separado (`utils/processo_isolado.py`, só com Turso); alertas re-aquecem a cada 30 min (eram 5); notificações de desktop não consultam mais o banco fora do Windows
- **Sincronização do app de ponto disparava a cada clique** (`app.py`): o controle "1× por hora" ficava no topo do `app.py`, que o Streamlit reexecuta a cada rerun — zerava sempre. Cada clique iniciava outra sincronização completa em paralelo (planilha + GAS + 90 dias de ponto + extras), deixando o app pesado. Agora vive em `st.cache_resource`
- **Batidas do app não chegavam ao ponto oficial na nuvem** (`registros_app.sincronizar_para_ponto_oficial`): os 90 dias eram gravados numa única transação longa; o Turso a derrubava ("stream idle for too long" → "stream not found") e todas as gravações falhavam. Agora grava em lotes de 20 com conexão nova, refaz o lote se cair, e no auto-sync grava só os dias que mudaram
- **Horas não calculadas para admissão gravada com barra** (`2023/12/28`): afetava BRUNO GOMES MACHADO e PAULO OTAVIO DA SILVA NEVES — as batidas do app entravam sem horas normais/extras. Aceita AAAA-MM-DD, AAAA/MM/DD e DD/MM/AAAA
- **Tabelas de usuários recriadas a cada clique** (`auth_ui.exigir_login`): 3 idas ao Turso por clique em qualquer aba; agora 1× por sessão
- **Importação de horas extras**: lançamentos novos gravados num único INSERT por funcionário (era 1 conexão por lançamento)
- **F5 deslogava**: o cookie de sessão era injetado junto com o `st.rerun()` do login e o rerun o descartava antes do navegador executar o JS — agora é gravado no render seguinte, já autenticado
- **Limpeza de cache da escala nunca executava**: três `invalidar(...)` estavam colados no fim de uma linha de comentário (`abas/escala.py`, `abas/escala_exportar.py`)
- **Upload ao Drive acima de 5 MB** falharia (upload simples) — agora usa upload resumable (`storage_drive.py`)

### Performance
- **Escala**: grid, calendário e modelo Excel cacheados — o modelo Excel (openpyxl, célula a célula) era refeito a cada clique só para o botão de download; rerun ~250ms → ~45ms. "Gerar Agora" passou de 1 consulta por célula (~1.100 idas ao Turso) para uma leitura + gravação em lote
- **Previsão de faltas (ML)**: `predict_proba` numa única chamada em vez de uma por funcionário/dia — 7,75s → 0,53s, resultado idêntico. Era o grosso do tempo dos alertas da tela inicial
- **Dashboard e Alertas** usam a fonte cacheada de alertas da home em vez de recalcular (~17 conexões por clique → 0–4)
- **Configurações** (`db_config.get_configuracao`): todas as chaves numa consulta, cache de 60s invalidado por `set_configuracao` (a aba Férias abria 7 conexões por clique)
- **Ficha do Funcionário**: uma conexão por clique em vez de uma por consulta (19 → 5), sem cache — dados continuam frescos após upload
- **Funcionários**: Excel de ativos/demitidos cacheados

- **Funcionários paginado** (12 por página): cada cartão (foto, popover de PDF, botões) custava widgets do Streamlit a cada clique; busca e filtros valem para a lista inteira e voltam à página 1 ao mudar. Rerun ~310ms → ~170ms
- **Dashboard**: as 10 figuras principais cacheadas pelo conteúdo dos dados + data de hoje (`_fig_cacheada`) — montar figura Plotly era o grosso do clique; resumo do comparativo mensal cacheado 120s. "Análise Avançada" só monta os gráficos com a chave "Carregar análise avançada" ligada (o Streamlit executa o expander mesmo fechado). Rerun ~625ms → ~325ms, figuras idênticas
- **Início**: contagens do topo numa conexão e cacheadas 60s; sazonalidade (24 meses) cacheada 5 min; tabela de períodos criada 1× por processo — 5 → 1 consulta por clique

### Removido
- `obter_status_salvo_escala` em `abas/relatorios.py` (código morto)

## 2026.10.1 (2026-10-06)
### Adicionado
- **IRRF pela Lei 15.191/2025** (isenção até R$ 2.428,80, novas deduções) + redutor da Lei 15.270/2025 em `calculos_trabalhistas`, constantes e `tabelas_legais.json`; DIRF e rescisão ajustadas
- **Tutorial Completo** na Central de Ajuda; docs de regras de cálculo e tabelas INSS/IRRF revisadas
- **Versão automática ano.mês.contador** (`atualizar_versao.py`): `GERAR_EXE.bat` sobe a versão antes de compilar; `VERSION` é a fonte única (instalador, Configurações, Ajuda, AEJ)

### Corrigido
- **F5 derrubava o login e a aba aberta**: token também gravado em cookie e lido no servidor via `st.context.cookies`; aba ativa retomada via `?aba=`

### Alterado
- Divididos os 5 arquivos com mais de 1000 linhas (importar, dashboard_graficos, exportacao_excel, launcher, escala) — nomes antigos continuam importáveis
- Menu lateral legível em tema claro e escuro

## 2026.32 (2026-07-08)
### Adicionado
- **Banco na nuvem com Turso (libSQL) — persistência real** (`utils/db_core.py`): `get_connection()` passa a usar o Turso remoto quando `TURSO_DATABASE_URL` + `TURSO_AUTH_TOKEN` existem (Secrets do Streamlit Cloud); sem credenciais, cai no SQLite local (dev/testes/desktop). Antes, na nuvem, o disco era efêmero e o banco resetava para o `.db` do repositório a cada reboot, perdendo tudo que era lançado. Produção agora é 100% web
- **`migrar_para_turso.py`**: sobe o banco local → Turso uma vez (`--dry-run`, `--force`); abre o local em somente-leitura
- **`baixar_do_turso.py`**: backup real do Turso → `backups/backup_turso_DATA.db` (INSERT multi-linha + reconexão automática se o stream cair). O `backup.py` do app copia só o arquivo local, inútil na nuvem
- **Login/usuários persistentes no Turso** (`utils/auth_core.py`, Opção B): `_conn()` virou context manager e usa o Turso quando há credenciais — criar-usuário/trocar-senha/RBAC deixam de se perder no reboot. Sem Turso, mantém o arquivo dedicado `kitagawa_usuarios.db`. Todos os consumidores (`auth_ui`, `rbac_config_ui`, `audit`) passam pelo mesmo `_conn()`
- **Testes** (`tests/test_migracao_turso.py`, +10): helpers de schema/contagem/cópia dos scripts de migração e backup, mais round-trip migrar→baixar (usando dois sqlite, sem rede)

### Corrigido
- **Boot do banco incompatível com o Turso** (`utils/db.py`, `app.py`): `migrar_banco()` usava `SAVEPOINT` + conexão longa e o stream HTTP do Turso caía (`stream not found`), derrubando a inicialização. Backfill agora não re-levanta `ROLLBACK` sobre stream morto e `migrar_banco()` honra o docstring (nunca interrompe o boot); em `app.py` cada etapa de init (init_db / migrar_banco / inicializar_banco_otimizado) é isolada
- **Painel 360° da ficha quebrava no Turso** (`utils/ficha_funcionario.py`): `_p360_query` usava `conn.row_factory`, atributo que a conexão libsql/Turso não expõe → as ~11 queries falhavam e o painel vinha vazio. Passa a montar os dicts via `cursor.description` (compatível com sqlite3 e libsql). `lastrowid`, `executemany` e `executescript` foram verificados e funcionam no Turso
- **Detecção de usuário duplicado no Turso** (`utils/auth_core.py`): o libsql não levanta `sqlite3.IntegrityError` na violação de `UNIQUE` — `criar_usuario` passa a detectar pela mensagem, mantendo o retorno "já existe"
- **UserWarning ruidoso do pandas com Turso** (`app.py`): a conexão DBAPI2 do libsql gera aviso "pandas only supports SQLAlchemy" em todo `read_sql` (funciona, mas polui o log) — filtrado no boot

### Performance
- **Menu lento na nuvem** (`utils/auth_core.py`, `utils/rbac_config_ui.py`): `pode_acessar_aba` é chamada ~90x por render (o menu testa cada item) e, após o login no Turso, cada chamada virava uma ida à rede — lentidão sentida sobretudo ao entrar/sair da tela Início. O perfil do usuário passa a ser cacheado em `st.session_state` (1 consulta por sessão em vez de 90 por render), invalidado no logout e na troca de perfil

## 2026.31 (2026-07-06)
### Corrigido
- **Tela inicial (home) lenta — maior gargalo de performance** (`abas/home_v2.py`, `app.py`): a home chamava `GeradorAlertasRH().gerar_todos_alertas()` (~6s, varre todos os funcionários) em **três pontos sem cache** — `_kpi_bar`, `_faixa_alertas` e a sidebar via `_contar_alertas_criticos` — em caches separados, fazendo a home levar ~12-18s pra abrir no login e **a cada navegação entre abas**. Nova fonte única cacheada `_alertas_rh_cached()` (TTL 5min) compartilhada pelos três: `gerar_todos_alertas` roda 1x por 5min em todo o app; reruns/navegação caem para ~0ms
- **Lista de funcionários lenta ao digitar na busca** (`utils/funcionarios_listagem.py`, `utils/cache.py`): a listagem relia `SELECT *` (com os BLOBs de foto de todos os funcionários) do banco a cada tecla digitada. Query movida para `_carregar_lista_funcionarios()` cacheada (TTL 120s), invalidada em toda edição/exclusão via `_limpar_funcionarios`
- **Painel 360° da ficha lento** (`utils/ficha_funcionario.py`): `_p360_query` (11 queries por render) agora cacheada (TTL 60s), invalidada em edições de funcionário
- **Expanders aninhados quebravam em runtime** (`StreamlitAPIException`): `banco_horas_ui` (expander "Detalhes" dentro de "Fechamento Automático de Mês" — quebrava no caminho de sucesso) e `registro` (expander de erro dentro de "Gerar Registros do Mês" — mascarava o erro real). Interno → `st.markdown`
- **Correção cadastral do portal ficava ilegível no RH** (`utils/aprovacao.py`): solicitações tipo `correcao_cadastral` (aba Meus Dados do portal) apareciam com rótulo cru e sem mostrar campo/valor no painel de Aprovações. Adicionado a `_TIPOS` ("✏️ Correção Cadastral") + branch de renderização com campo e valor correto
- **Stall de rede no dashboard/feriados**: timeout da busca de clima (`abas/dashboard.py`) 5s→2s e `API_TIMEOUT` de feriados (`abas/feriados.py`) 10s→5s — evitam travar o rerun até o timeout quando a rede falha

### Alterado
- KPI da home: "👥 Ativos" → "👥 Funcionários ativos"

## 2026.30 (2026-07-04)
### Adicionado
- **Logo Kitagawa em TODOS os Excel** — helpers compartilhados em `excel_helpers.py`: `inserir_logo()` (reusa `pdf_base.get_logo_path()`) para relatórios estilizados com faixa de título (custo por equipe, turnover, absenteísmo, funcionários ativos/demitidos, consolidado índice+resumo); e `banner_logo_topo()` que insere faixa de título com logo no topo das exportações de dados crus, empurrando os dados uma linha para baixo (atestados, EPI, ocorrências, uniformes, cursos NR, RAIS, CAGED, PCMSO e o export genérico de `export_utils.exportar_excel`). Logo inserida uma vez por relatório na aba principal (turnover caiu de ~578KB para ~152KB). Décimo/DRE já embutia logo próprio
- **Testes de geração de Excel** (`tests/test_excel_geradores.py`, +21 testes): smoke test de todos os geradores de .xlsx — valida assinatura ZIP `PK` + abertura no openpyxl, com dados normais e vazios. Cobre atestados, EPI, ocorrências, uniformes, cursos NR, export genérico, custo por equipe, absenteísmo, turnover, décimo/DRE, PCMSO, RAIS, funcionários ativos/demitidos e CAGED
- **Harness de geração de Excel** (`gerar_excel_teste.py`): gera todos os principais .xlsx com dados fake em `_excel_teste/` para conferência manual de abas/colunas/logo; um crash num gerador não interrompe os demais
- **Crachá lote — verso sem espelho + nomes grandes** (`utils/cracha.py`): removido o espelhamento horizontal do verso (montagem sem dobra — corta e cola as costas; linha do meio relabelada de DOBRAR para CORTAR); nome grande agora cabe via fonte adaptativa (`_fit_size`) + quebra em 2 linhas na frente e na caixa "Nome" do verso

### Corrigido
- **Crachá — código de barras da frente** (`utils/cracha.py`): subido ~3mm e travado com teto no `BC_Y` para não vazar do cartão quando o nome longo (2 linhas) empurra o conteúdo; foto reduzida 30→26mm para recuperar o espaço vertical
- **Crachá quebrava com `NameError` em produção** (`utils/cracha_ui.py`): `aba_cracha` chamava `gerar_cracha_pdf`/`gerar_cracha_lote` sem importá-los de `utils.cracha` — a tela derrubava ao clicar em "Gerar Crachá". Import adicionado (padrão try/except flat)
- **Texto vazando/transbordando em vários PDFs** — leva de ajustes de layout, todos cirúrgicos (sem tocar lógica de negócio):
  - **Espelho de ponto** (`utils/pdf.py`): o nome do funcionário ocupava só 85mm e era coberto pela coluna Matrícula → nome passa a ocupar a linha inteira (170mm); demais campos reorganizados
  - **Ficha de EPI** (`utils/epi_pdf.py`): a coluna "DATA ADM: dd/mm/aaaa" transbordava para fora da página (era 20mm) → rebalanceada para 38mm; linha de assinatura reescrita em duas células explícitas (DATA | ASSINATURA) a partir da margem esquerda
  - **Contrato CLT** (`utils/contrato_pdf.py`): fontes e espaçamento enxutos; linha em branco vira espaçador de 2.5mm em vez de consumir uma linha inteira de 7mm — cabe mais conteúdo por página
  - **Holerite / espelho** (`utils/pdf_folha.py`): removido `rowHeights` fixo do cabeçalho — a linha cresce quando o nome quebra, sem o texto vazar por cima da linha de baixo; logo padrão garantido em todos os holerites/espelhos via `_resolver_logo` mesmo quando o chamador não passa um
  - **Timeline de atividades** (`utils/historico_atividades.py`): nome longo agora quebra com `multi_cell` em vez de estourar a largura da página
- **Logo Kitagawa no cabeçalho do histórico de cursos NR** (`utils/cursos_nr.py`) e do **termo de advertência** (`utils/ocorrencias_pdf.py`) — completa a cobertura de logo iniciada em 2026.28

### Adicionado
- **Harness visual de geração de PDFs** (`gerar_pdfs_teste.py`): gera todos os principais PDFs do sistema com dados normais **e de stress** (nome enorme, 31 linhas de ponto, acentos, valores zerados) em `_pdfs_teste/` para conferência manual de paginação/espaçamento/acentos; um crash num gerador não interrompe os demais

## 2026.29 (2026-07-04)
### Adicionado
- **Portal do Colaborador — 3 novas abas** (`utils/portal_colaborador.py`):
  - **📅 Apontamento** — calendário do mês com as folgas/escala do colaborador (Folga/Trabalho/Férias/Atestado/Falta/Dispensa em cores) e contador de folgas. Fonte: tabela `escala` (`_escala_do_mes`)
  - **💰 Benefícios** — benefícios ativos (VT/VR/plano) com valor total, desconto do funcionário e total descontado no mês, reusando `beneficios.calcular_beneficios_folha` filtrado pelo nome (`_beneficios_do_funcionario`)
  - **📢 Comunicados** — avisos publicados pelo RH; um comunicado em destaque aparece fixado no topo do portal. Nova tabela `comunicados_rh` (**migração 4.11**) + seção admin na aba de links para publicar/remover/destacar (`criar_comunicado`, `listar_comunicados_ativos`, `desativar_comunicado`)
- **Portal — histórico de solicitações** (`_historico_solicitacoes`): o colaborador acompanha o status das próprias solicitações (🟡 Pendente / 🟢 Aprovado / 🔴 Negado) via `aprovacao.listar_solicitacoes(funcionario=…)`
- **Portal — solicitar correção de dados** na aba Meus Dados: cria solicitação tipo `correcao_cadastral` no fluxo de Aprovações
- **Fuso horário de Brasília** (`utils/tz.py`): `aplicar_fuso_brasil()` fixa `TZ=America/Sao_Paulo` (+`time.tzset()`, no-op no Windows) no boot de `app.py`, `launcher.py` e `api/run.py`. Corrige de uma vez as ~148 chamadas de `datetime.now()` e `datetime('now','localtime')` que saíam em UTC no servidor de deploy. +3 testes (`tests/test_tz.py`)

### Alterado
- **Portal — aba Holerite** agora oferece só as competências com registros de ponto e **até o mês atual** (selectbox de competências disponíveis, sem meses futuros — `_competencias_disponiveis`); logo Kitagawa no cabeçalho do portal
- **`CURRENT_TIMESTAMP` → `datetime('now','localtime')`** em todo o código de produção (78 ocorrências em 21 arquivos: 63 `DEFAULT` de coluna + 15 usos avulsos em INSERT/UPDATE/COALESCE). O SQLite grava `CURRENT_TIMESTAMP` sempre em UTC ignorando o fuso do processo; passa a gravar em horário de Brasília, complementando o fix de `utils/tz.py`
- +5 testes de portal (`tests/test_portal_colaborador.py`): competências, escala do mês e CRUD de comunicados

## 2026.28 (2026-07-03)
### Corrigido
- **Crash de cold-start na Streamlit Cloud (`KeyError` ao importar auth)** — `from utils.auth import …` falhava no boot do deploy por reentrância do importlib (o módulo era removido do `sys.modules` a meio do import) e o fallback flat `from auth_core import` nunca funciona na cloud. Import agora é resiliente em três frentes: `utils/auth.py` (auth_core/auth_ui via `importlib` com retry e limpeza do estado parcial), `app.py` (mesmo padrão para `utils.auth`). +13 smoke tests (`tests/test_smoke_imports_ui.py`)
- **Sistema de migração** — removido bloco de função órfão dentro de `migrar_para_2_6` (fazia fall-through gravando `schema_version=4.10` prematuramente em bancos legados) e o orquestrador paralelo incompleto `migrations_runner.py` (parava na 2.7; redundante no `app.py`). Fluxo único: `init_db → migrar_banco → inicializar_banco_otimizado → executar_migracoes`
- **Nomes de mês/dia em português independente do locale** — `strftime('%B')`/`'%A'` saíam em inglês na cloud ("July", "Thursday"); troca por `MESES_PT`/`DIAS_SEMANA_PT` em aniversariantes (home_v2), dashboard, chatbot e outros
- **`duckduckgo-search` → `ddgs`** (pacote renomeado; requirements + import tolerante aos dois nomes)

### Alterado
- **Aba unificada "Usuários & Permissões"** — junta num só lugar: cadastro de usuários (CRUD), perfis por usuário, mapa de acesso, reset de emergência (break-glass) e tempo de sessão (TTL). Substitui o item de menu "Permissões RBAC" e remove as duplicações: sub-aba "Usuários" em Configurações e o card de gestão de usuários. Configurações → aba "🔐 Sessão" removida (TTL migrou)
- **Logo Kitagawa em praticamente todos os PDFs** — helper `pdf_base.inserir_logo()`; aplicado a contrato, advertência, CAT, ordem de serviço, PPP, afastamento, holerite (path robusto), DIRF, GFIP, folha, espelho, histórico, custo por equipe, relatório executivo/turnover e no botão genérico de exportar. Única exceção: grade de Escala
- **Crachá** — removida a sub-aba duplicada em Funcionários (acesso único pelo item de menu)

### Adicionado
- **Portal do Colaborador — aba "👤 Meus Dados"** (somente leitura: nome, CPF mascarado, cargo, setor, admissão, contato, gestor, status) e **solicitação de documentos** (declaração de vínculo, comprovante de rendimentos, declaração de horário, nada consta) que cai no fluxo de Aprovações do RH (tipo "documento")

## 2026.27 (2026-07-02)
### Adicionado
- **Portal do Colaborador — autoatendimento por link pessoal** (`utils/portal_colaborador.py`): funcionário acessa por link pessoal `?portal=<token>` (token HMAC-SHA256 estável, reusa a chave secreta do sistema) **sem login de admin** — `processar_portal_se_presente()` roda no boot antes de `exigir_login()`, espelhando o padrão do QR Ponto. No portal o colaborador vê o **próprio holerite** (PDF, reusa `tab_holerite._gerar_pdf`), **espelho de ponto** do mês, **saldos** (banco de horas + férias) e abre **solicitações de férias/abono** que caem no workflow de Aprovações (`criar_solicitacao`). Toda consulta é escopada ao nome validado pelo token — sem acesso a dados de terceiros. Aba admin (menu, restrita a RH) gera os links pessoais. Validação de token com `hmac.compare_digest`. +7 testes (`tests/test_portal_colaborador.py`)
- **DCTFWeb — apuração previdenciária para conferência** (`utils/dctfweb.py`): nova aba em Obrigações Legais que calcula por competência os valores que compõem a DCTFWeb (INSS segurados + CPP patronal 20% + RAT + terceiros), com KPIs e detalhe por funcionário, para conferir antes de transmitir no eCAC. Reusa `gfip.calcular_gfip_mes()` (base/patronal/RAT) e soma o INSS dos segurados via `calcular_inss`; alíquota de terceiros configurável (padrão 5,8%). Deixa claro que a DCTFWeb é montada no eCAC a partir do eSocial + EFD-Reinf — este relatório não transmite. `compor_apuracao()` é função pura testável. +4 testes (`tests/test_dctfweb.py`)
- **AEJ — Arquivo Eletrônico de Jornada (Portaria 671/2021)** (`utils/aej.py`): par do AFD — a jornada *apurada* no leiaute legal do MTE (**versão 001**, formato delimitado por pipe `|`, ISO-8859-1, CR+LF, sem CRC). Registros 01 (cabeçalho), 02 (REP-A), 03 (vínculos), 04 (horário contratual), 05 (marcações com tpMarc E/S, sequência de par entrada/saída e fonte), 08 (identificação do PTRP) e 99 (trailer). Reconstrói pares entrada/saída dos registros consolidados + batidas do app; sequência resetada por dia; código do horário contratual na primeira entrada. Usa um **horário contratual padrão único** editável na tela (o sistema não guarda horário contratual formal por funcionário). +9 testes (`tests/test_aej.py`)
  - **AEJ reconstituído** — não substitui um PTRP homologado; funcionários sem CPF são excluídos
- **OCR de folha de ponto por foto — ligado à UI** (`abas/registro_importacao.py`): o motor de OCR (`utils/ocr_ponto_melhorado.py`, easyocr) já existia e estava completo, mas nenhum entrypoint estava conectado a um botão alcançável — o feature ficava morto. Nova seção `_secao_ocr_foto()` em Registrar Ponto: seleciona o funcionário, faz upload de uma ou mais fotos, grava cada imagem em arquivo temporário, chama `processar_folha_ponto()`, agrega totais (lidos/salvos/duplicados) e invalida o cache. Mensagem amigável quando `easyocr` não está instalado. +4 testes (`tests/test_ocr_foto_wiring.py`)
- **Validação de Cadastro pré-obrigações** (`utils/validacao_cadastro.py`): nova aba (primeiro item de Obrigações Legais) que aponta quais funcionários estão sem os campos obrigatórios (CPF, PIS/PASEP, CBO, nascimento, admissão, CTPS, categoria eSocial) para gerar AFD, RAIS, GFIP, eSocial, DIRF e CAGED. Mostra prontidão por obrigação (barra %), pendências por funcionário (tabela filtrável + export CSV) e sinaliza se os dados da empresa não estão configurados, com atalho para o Wizard. `avaliar_linha()` é função pura testável
  - **Dados da empresa centralizados** (`utils/db_config.py`): `dados_empresa()` e `empresa_configurada()` — fonte única lida do `configuracoes` (gravado pelo Wizard)
  - +9 testes (`tests/test_validacao_cadastro.py`)
- **AFD — Arquivo-Fonte de Dados do ponto (Portaria 671/2021)** (`utils/afd.py`): nova aba em Obrigações Legais que exporta as marcações de ponto no leiaute legal do MTE (**versão 003, formato REP-A**). Reconstrói as batidas a partir dos registros consolidados por dia (`registros`) e das batidas individuais (`registros_app`); decompõe cada dia em entrada/almoço-ida/almoço-retorno/saída; gera NSR sequencial na exportação; CPF do empregado descriptografado via `decifrar_cpf`. Registros tipo 1 (cabeçalho), 2 (empregador), 5 (empregado), 3 (marcação) e 9 (trailer) com larguras de byte exatas do anexo; CRC-16/KERMIT nos tipos 1–5 (validado contra o exemplo oficial `"123456789"` → `2189`); codificação ISO-8859-1, terminador CR+LF; nome do arquivo `AFD{cnpj}REP_A.txt`
  - **AFD reconstituído** para conferência/fiscalização — não substitui um REP homologado quando legalmente exigido; funcionários sem CPF cadastrado são reportados e excluídos do arquivo
  - +10 testes (`tests/test_afd.py`)

### Corrigido
- **Portal — saldo de férias sempre vazio** (`utils/portal_colaborador.py`): `_ferias_do_funcionario` consultava `WHERE nome = ?`, mas a tabela `ferias` usa a coluna `nome_funcionario`; o try/except mascarava o erro e o saldo aparecia sempre vazio. Corrigido para a coluna real + colunas exibidas ajustadas (`periodo_numero`/`observacao`). Bug encontrado na verificação end-to-end com dados reais; +1 teste de regressão
- **OCR — download do modelo quebrava no Windows** (`utils/ocr_ponto_melhorado.py`): a barra de progresso do easyocr usa caractere de bloco (█) que levanta `UnicodeEncodeError` no console cp1252; adicionado `verbose=False` no `Reader`. Também blindado o log de processamento com `CREATE TABLE IF NOT EXISTS logs_processamento` antes do INSERT (a tabela podia não existir se o `OCRProcessor` falhasse antes de `criar_tabelas`). Verificado: pipeline OCR executa ponta-a-ponta

### Removido
- **Código morto de OCR** (auditoria de módulos): removidos `utils/integracao_ocr_kitagawa.py` (versão legada com `extrair_dados()` stub e retorno simulado) e `utils/interface_ocr_ponto.py` (UI tkinter com chamadas comentadas), ambos não roteados; e as funções mortas `processar_pasta_folhas()` e `processar_foto_ponto()` em `app.py` (nunca chamadas; a primeira referenciava função não importada). Import órfão `OCRConfig` removido de `app.py`; smoke tests dos módulos deletados removidos de `tests/test_ui_smoke.py`. O motor em uso (`ocr_ponto_melhorado.py`) permanece intacto

---

## 2026.26 (2026-06-30)
### Técnico
- **Split de 5 módulos grandes** (facade pattern — mesmo padrão de `banco_horas`, `cursos_nr`, `ocorrencias`): arquivos >900 linhas que misturavam lógica de banco com camada Streamlit foram divididos em pares lógica + UI:
  - `dashboard_alertas.py` (911 → 682) + `dashboard_alertas_ui.py` (259): `AlertaRH`, `GeradorAlertasRH` e `alertas_experiencia_vencendo` ficam no módulo lógico; 8 importadores (`funcionarios`, `health`, `notificacao_desktop`, `previsao_ml`, `relatorio_executivo`, `dashboard`, `home`, `home_v2`) não carregam mais Streamlit via dependência transitiva
  - `custo_equipe.py` (975 → 502) + `custo_equipe_ui.py` (510): coleta de dados por equipe e exportações Excel/PDF separadas da aba Plotly com KPIs e gráficos
  - `cracha.py` (994 → 785) + `cracha_ui.py` (241): geração PDF do crachá separada do fluxo de seleção/configuração Streamlit
  - `qrponto.py` (1051 → 719) + `qrponto_ui.py` (365): tokens HMAC, validação e registro separados do painel QR (`@st.fragment`) e da aba principal
  - `pcmso.py` (1063 → 557) + `pcmso_ui.py` (538): tabelas DB, cálculo de vigência e exportação Excel separados das seções de upload, funções e médico
- Todos os 4993 testes continuam passando (0 regressões)

---

## 2026.25 (2026-06-30)
### Adicionado
- **Pasta Digital → Google Drive** (`utils/storage_drive.py`, `utils/ficha_funcionario.py`, `utils/arquivo_digital.py`): botão "Criar pasta" cria `exports/funcionarios/{nome}` no Drive quando credenciais estão configuradas em `st.secrets`; botão "Abrir pasta" vira `st.link_button` abrindo diretamente a pasta no Google Drive; URL cacheada em `session_state` para não repetir chamada de API em cada rerun; fallback silencioso para filesystem local sem credenciais
  - Novas funções em `storage_drive.py`: `garantir_pasta_funcionario_drive(nome_san)` → folder_id; `url_pasta_funcionario_drive(nome_san)` → webViewLink

### Corrigido
- **Menu acordeão — recolhimento automático**: `st.expander` ignora `expanded=` após interação do usuário — gerador de sufixo invisível no label não era suficiente; substituído por `st.button` para headers de categoria com `_cats_open` em `session_state`; recolhimento ao trocar de categoria funciona de forma confiável (`app.py`)
- **`KeyError: 'utils.auth_core'` no Python 3.12**: `utils/auth.py` e `utils/auth_ui.py` faziam imports diretos sem try/except; adicionado `except (ImportError, KeyError)` (mesmo padrão aplicado anteriormente para `utils.download_utils` e `utils.db`)
- **Aba Ajuda — texto sumia ao rolar**: nav da esquerda (`col_nav`) estendia a página com muitos botões enquanto `col_conteudo` tinha container fixo de 650px; ambas as colunas agora em `st.container(height=650, border=True)` com scroll independente — página não precisa mais rolar
- **"Convocação Urgente" removido do sidebar**: item isolado era duplicata da sub-aba "Convocação de Urgência" dentro de WhatsApp (mesma função `aba_convocacao_urgencia()`); removido de `app.py` (_ROTAS), `menu_config.py` (lista + categoria) e `rbac.py` (permissões)
- **`kaleido==0.2.1`** fixado em `requirements.txt`; `kaleido>=0.2.1` puxava v1.3.0 incompatível com Plotly 5.24.1 (`fig.write_image()` quebrava no Streamlit Cloud)

---

## 2026.24 (2026-06-27)
### Corrigido
- **Race condition — `registros_app`**: `importar_do_sheets()` fazia INSERT antes de chamar `_garantir_tabela()`; adicionado `_garantir_tabela()` no início da função
- **Race condition — `transporte_nr31`**: `_criar_tabelas()` silenciada por try/except no import; `listar_veiculos()` e `alertas_vistoria_vencendo()` podiam falhar se migrações ainda não tivessem rodado; adicionado `_criar_tabelas()` defensivo no início de ambas
- **Race condition — `gerenciar_backups`**: `_historico_db()` fazia SELECT em `backup_history` sem garantir que a tabela existia; adicionado `CREATE TABLE IF NOT EXISTS backup_history (...)` antes do SELECT
- **UI duplicada — Convocação Urgente**: "Convocação Urgente" aparecia como item independente no menu (index 15 do `menu_ordem.json`) E como sub-aba em WhatsApp; removido do menu (90 itens agora); feature mantida como sub-aba em `abas/whatsapp.py`
- **UI duplicada — QR Ponto**: atalho na Home navegava para rota "QR Ponto" (standalone), porém existe apenas como sub-aba em "Registrar Ponto"; atalho alterado para destino "Registrar Ponto"

### Adicionado
- **+12 arquivos `.md` de ajuda** em `docs/ajuda/`: `Ficha_do_Funcionario.md`, `Onboarding.md`, `Transporte_Rural.md`, `Assistente_de_Folha.md`, `Calculadora_de_Rescisao.md`, `Ponto_App_Movel.md`, `CNAB_Retorno.md`, `RAIS.md`, `EFD_Reinf.md`, `Pesquisa_de_Clima.md`, `Configuracao_Inicial.md`, mais `Heatmap_Absenteismo.md` já existente
- **Central de Ajuda** (`abas/ajuda.py`): expandida de 87 → **99 seções** com novos grupos em Colaboradores, Financeiro, Ponto, Análise, Operacional, Obrigações Legais e Sistema

### Técnico
- **`estrutura do programa.txt`** atualizada: v2026.27, MIGRATION_VERSION 4.10, 90 itens de menu, 4993 testes, todos os novos módulos registrados (`banco_horas_ui`, `chatbot_rh_ui`, `setup_wizard`, `assistente_folha`, etc.)

---

## 2026.23 (2026-06-27)
### Técnico
- **Split `banco_horas.py`** (facade pattern): lógica DB + `_listar_funcionarios_ativos` + constantes permanecem em `banco_horas.py` (329 linhas); toda camada Streamlit movida para `utils/banco_horas_ui.py` (725 linhas); `aba_banco_horas()` em `banco_horas.py` é stub facade; `chatbot_rh.py` já tinha split concluído (`chatbot_rh_ui.py` 377 linhas)
- **Testes**: 4993 passed, 0 falhas após split

---

## 2026.22 (2026-06-27)
### Adicionado
- **Wizard de Configuração Inicial** (`utils/setup_wizard.py`): 3 passos guiados (Empresa → Jornada → Confirmar); persiste `empresa_nome`, `empresa_cnpj`, `empresa_endereco`, `jornada_padrao`, `horario_inicio/fim`, `intervalo_almoco_min` em `configuracoes`; `wizard_concluido()` detecta estado; rota "Configuração Inicial" no menu
- **Assistente de Lançamento de Folha** (`utils/assistente_folha.py`): agrega registros de ponto do mês (`apurar_ponto()`), calcula prévia completa (`calcular_previa()`) via `calcular_folha_funcionario()`, persiste em `folha_mensal` como rascunho (`lancar_folha()`); ajustes individuais por funcionário (periculosidade, insalubridade, VT, outros); rota "Assistente de Folha" no menu após "Folha Mensal"
- **Banner de setup no Início** (`abas/home_v2.py`): aparece para admin/rh quando `wizard_concluido() == False`; botão "Iniciar Configuração" navega direto para o wizard

### Corrigido
- **`contrato_pdf.py` — cursor fpdf2**: `multi_cell(0, 7, txt)` sem `new_x/new_y` explícitos deixava cursor na borda direita após cada linha; `FPDFException: Not enough horizontal space`; corrigido com `new_x="LMARGIN", new_y="NEXT"`
- **`contrato_pdf.py` — em-dash**: `—` em `_TIPOS_CONTRATO` e cláusulas causava `FPDFUnicodeEncodingException` (Helvetica core / latin-1); substituído por `-`
- **`backup.py` — contaminação de teste**: `_registrar_historico` abria banco de produção via `get_connection()` global; substituído por `sqlite3.connect(str(self.db_path))`; eliminou 13 erros de teardown
- **`health.py:210` — SQL injection**: `f"SELECT COUNT(*) FROM {tabela}"` sem validação; adicionado `_validar_identificador()` antes do execute

### Técnico
- **Migração 4.10**: índice `idx_hist_usuario` em `historico_alteracoes(usuario, timestamp|data_alteracao)`; detecta coluna via `PRAGMA table_info` (compatível com schema legado); `MIGRATION_VERSION = "4.10"`
- **BOM removido**: 19 arquivos Python com UTF-8 BOM corrigidos — `abas/dashboard.py`, `abas/ferias.py`, `abas/home.py`, `abas/registro.py`, `abas/relatorios.py`, `abas/whatsapp.py` e 13 em `utils/`
- **Testes**: `test_previsao_folha.py` (26), `test_pcmso.py` (24), `test_contrato_pdf.py` (24), `test_setup_wizard.py` (18), `test_assistente_folha.py` (18) — **+110 testes**; baseline atualizado para **4993 passando**

---

## 2026.21 (2026-06-25)
### Adicionado
- **Backup History** (`utils/gerenciar_backups.py`): aba reestruturada em 3 tabs — Histórico (lê `backup_history` do DB), Arquivos, Restaurar; métricas de backups realizados com tipo/tamanho/status
- **RBAC — Ativar/Desativar usuário** (`utils/rbac.py`): botões Desativar/Reativar com `_toggle_ativo()`; usuários inativos em expander separado; data de criação exibida por usuário
- **PWA universal**: `pwa.py` sempre tenta copiar `manifest.json` + ícones para `static/` e patchar `index.html`; `service worker` registrado via JS; Blob URL mantido como fallback em ambientes read-only (cloud)
- **Log backup manual**: `backup.py` registra entrada em `backup_history` após cada backup manual bem-sucedido

### Corrigido
- **QR Ponto — API FastAPI**: auto-iniciar porta 8001 junto com Streamlit; URL usa domínio público no Streamlit Cloud via `Host` header; fallback para Streamlit se FastAPI não responder
- **QR Ponto — celular**: `st.camera_input` removido da confirmação (travava); QR some automaticamente após scan; timer decrescente via JS puro (não dependia de rerun Streamlit)
- **QR Ponto — fuso**: batidas registradas em UTC-3 (Brasília), não UTC
- **Chatbot RH — folha_mensal**: colunas `nome_funcionario→funcionario`, `competencia→mes/ano`, `total_bruto/desconto/liquido→JSON parsing` corrigidas
- **fpdf2 deprecation**: `ln=True/False` substituído por `new_x/new_y` em toda base de PDFs
- **Tema — dark mode automático**: removido; tema sempre inicia como Claro; usuário controla via seletor manual

### Técnico
- **Migração 4.8**: garante tabelas ausentes em bancos cloud (`entrega_epi`, `solicitacoes_aprovacao`, `transporte_veiculos/viagens`) — schema idempotente
- **Migração 4.9**: tabela `backup_history` (arquivo, tipo, tamanho_bytes, status, usuario, criado_em) + 2 índices; `MIGRATION_VERSION = "4.9"`
- **SQLite PRAGMAs** (`db_core.py`): `synchronous=NORMAL`, `cache_size=-16000` (16 MB), `temp_store=MEMORY`, `ANALYZE` na primeira conexão por processo
- **data_layer cache**: TTL process-local em 8 funções de leitura (60–1800 s) + `clear_cache()`; `test_data_layer` isola cache entre testes
- Cobertura adicionada para 6 módulos críticos sem testes

---

## 2026.20 (2026-06-24)
### Adicionado
- **RAIS** (`utils/rais.py`): geração GDRAIS Genérico (tab-delimitado) + Excel de revisão
- **CNAB 240 Retorno** (`utils/cnab_retorno.py`): leitura e processamento de arquivo de retorno bancário
- **EFD-Reinf** (`utils/efd_reinf.py`): R-1000 (contribuinte), R-2010 (serviços tomados), R-9001 (fechamento)
- **Pesquisa de Clima** (`utils/pesquisa_clima.py`): NPS organizacional com ciclos, questões configuráveis e respostas anônimas
- **Google Sheets — integração de ponto**: leitura, importação e exportação de registros de ponto; auto-sync a cada 5 min + botão manual com reset de cache; push de funcionários e banco de horas para GAS
- **Horímetro** (`api/main.py`): campo `maquina`/`horimetro` no app de ponto; endpoint `GET /funcionarios/ativos` público; `registros_app` sincronizados ao ponto oficial com cálculo de horas normais/extras
- **OCR — Histórico de processamento**: `logs_processamento` gravados no DB; histórico exibido na UI de OCR
- **Status do Sistema**: movido do sidebar para aba dedicada "Saúde do Sistema"

### Técnico
- **Migração 4.6**: tabelas `pesquisa_clima`, `pesquisa_questoes`, `pesquisa_respostas` + 3 índices
- **Migração 4.7**: tabela `registros_app` (ponto móvel + horímetro: nome, tipo, maquina, horimetro, frente, origem) + 3 índices
- QR Ponto removido de `menu_ordem.json` — é sub-aba de Registrar Ponto (83 itens)

---

## 2026.19 (2026-06-23)
### Adicionado
- **e-Social S-1200** (`utils/esocial.py`): novo evento XML de remuneração mensal; estrutura `evtRemun/v01_00/ideEstab/ideVinculo/dmDev/infoPerApur/infoIRRF`; nova aba `tab_rem` na UI; download direto por funcionário/competência
- **CAT → e-Social**: botão "🏛️ XML S-2210 (e-Social)" no histórico de CAT navega para aba e-Social via `st.session_state["_navegar_para_aba"]`
- **Chatbot RH — 2 novas ferramentas**: `query_ocorrencias` (tipo/gravidade/data/status/descrição) e `query_epi` (JOIN `entrega_epi`+`epis`, destaca vencidos por `data_validade < hoje`)
- **Export Burnout + Retenção**: botões Excel/CSV/PDF adicionados em `burnout_detector.py` e `retencao_proativa.py`
- **Sidebar — badge aprovações pendentes**: contagem em azul HTML ao lado do item "Aprovações" atualizada a cada renderização
- **Sidebar — seção "🕐 Recentes"**: até 5 funcionários visitados recentemente (LIFO via `_func_recentes`); clique em "📁" na listagem registra o nome
- **Dashboard drill-down KPIs**: 6 botões `→ [Aba]` abaixo dos KPIs em `_kpis_dia()` navegam diretamente para Funcionários/Escala/Férias/Atestados/Banco de Horas/Folha Mensal
- **Transporte Rural** (`utils/transporte_nr31.py`): controle de frota NR-31 art. 28 — cadastro de veículos com vistoria obrigatória (6 meses), registro de viagens com multiselect de passageiros (validação de capacidade), semáforo de compliance; `alertas_vistoria_vencendo()` integrado ao dashboard
- **Organograma — download PNG**: botão "⬇️ Baixar PNG" via `fig.to_image("png", width=1400, height=700, scale=2)`
- **Alertas dashboard**: alerta EPI vencendo (CRÍTICA ≤30d, ALTA ≤90d) + alerta vistoria de veículo vencendo integrados ao `dashboard_alertas.py`

### Técnico
- **Migração 4.5**: tabelas `transporte_veiculos` (placa UNIQUE, tipo, capacidade, motorista, vistoria) + `transporte_viagens` (passageiros JSON, km_inicial/final, FK veículo) + 2 índices; `config.py` → `MIGRATION_VERSION = "4.5"`
- Menu: rota "Transporte Rural" em SST / Compliance; `menu_ordem.json` atualizado
- Baseline: **4796 passando, 0 falhas** (+68 vs versão anterior)

---

## 2026.18 (2026-06-22)
### Qualidade de código — classes PDF
- 9 classes PDF extraídas de dentro de funções para nível de módulo (regra: nunca definir classes dentro de funções):
  - `cursos_nr.py`: `_PDF` → `_CursosNrHistoricoPDF`
  - `escala_pdf.py`: `EscalaConsolidada` → `_EscalaConsolidadaPDF` (`n_funcs`, `ultimo_dia`)
  - `export_utils.py`: `_PDF` → `_ExportTabelaPDF` (`titulo`, `subtitulo`)
  - `exportacao_pdf.py`: `PDF` → `_ConsolidadoPDF` (`has_logo`, `logo_path`, `nome_mes`, `ano`)
  - `ocorrencias_pdf.py`: `PDF` → `_TermoOcorrenciaPDF`; `Boletinho` → `_BoletinhoPDF` (`logo_path`)
  - `ordem_servico.py`: `_PDF` → `_OrdemServicoPDF`; constantes `EMPRESA`/`CNPJ` → `_OS_EMPRESA`/`_OS_CNPJ` de módulo
  - `relatorio_executivo.py`: `_PDF` → `_RelatorioExecutivoPDF` (`empresa`, `mes`, `ano`); `_MESES` → `_MESES_NOMES`
  - `relatorios_espelho.py`: `_PDF` → `_EspelhoPDF`

### UX sidebar
- Botão `🏥 Saúde do Sistema` removido da seção "Ações do Sistema" (redundante com a aba dedicada no menu)

### Técnico
- Baseline: **4728 passando, 0 falhas** (inalterado)

---

## 2026.17 (2026-06-22)
### Corrigido
- **RBAC — 17 abas sem permissão**: perfil `rh_estrategico` ganhou acesso a 14 abas órfãs (QR Ponto, NR-31 Rural, Ferramentas Rastreáveis, Monitoramento de Calor, DDS, Convocação Urgente, Crachá, Importar Funcionários, Arquivo Digital, Histórico Salarial, Custo por Equipe, KPIs de RH, Retenção Proativa, Changelog); `rh_operacional` +10; `financeiro` +4; `operador` +1
- **menu_ordem.json encoding**: arquivo reescrito em UTF-8 puro — corrige encoding duplo que exibia caracteres incorretos nos nomes acentuados (ex: `FuncionÃ¡rios` → `Funcionários`); 84 → 83 itens (QR Ponto removido do menu lateral — é sub-aba de Registrar Ponto)
- Gerenciar Backups / Saúde do Sistema / Permissões RBAC mantidos bloqueados para perfis não-admin/gestor

### Técnico
- Baseline: **4728 passando, 0 falhas** (inalterado)

---

## 2026.16 (2026-06-22)
### Documentação — Central de Ajuda
- **16 novos arquivos docs/ajuda/**: Uniformes, Afastamentos, Advertencias, CAGED, CAT, PPP, Compliance_SST, NR31_Rural, Ferramentas_Rastreaveis, Monitoramento_Calor, DDS, Folha_Mensal, Tabelas_Legais, Permissoes_RBAC, Saude_do_Sistema, Changelog_Sistema
- **Login_e_Usuários.md** atualizado: tabela de 3 níveis → 6 perfis RBAC (admin, gestor, rh_estrategico, rh_operacional, financeiro, operador) com escopo de acesso por perfil
- **Permissoes_RBAC.md**: tabela completa módulo × perfil para todas as categorias (Colaboradores, Ponto, Financeiro, SST, Obrigações Legais, RH Estratégico, Análise, Sistema)
- **abas/ajuda.py**: 22 novas entradas — 88 seções mapeadas (era 71); grupos Colaboradores, Financeiro, RH, Operacional e Sistema expandidos

### Técnico
- Baseline: **4728 passando, 0 falhas** (inalterado)

---

## 2026.15 (2026-06-22)
### Adicionado
- **DDS — Diálogo Diário de Segurança** (`utils/dds.py`): registro obrigatório NR-31 art. 87; 14 temas sugeridos; multiselect de participantes por turno/frente/condutor; histórico filtrado por tema/data; evidência legal para fiscalização SRTE

### Corrigido (bugs produção)
- **retencao_proativa.py**: `calcular_scores()` não existe em `turnover_risco` → corrigido para `_coletar_features()` + `calcular_score_risco()`; `"score"` → `"score_risco"` na filtragem
- **importar.py** `aba_importar()`: `NameError: st` — `streamlit` não importado no escopo da função → `import streamlit as st` adicionado
- **ferramentas.py** `devolver_ferramenta()`: `UPDATE...ORDER BY...LIMIT` inválido no SQLite → subquery `WHERE id=(SELECT...ORDER BY...LIMIT 1)`
- **dirf.py**: CPF exibido sem formatação (ex: `12345678900`) na tabela e no PDF → `formatar_cpf()` aplicado

### Testes (78 novos → baseline 4728)
- `test_nr31.py`: 8 constantes (27 itens, 6 categorias, código facão) + 4 DB (idempotência, múltiplos turnos, observação, carregar inspeção)
- `test_wbgt.py`: fórmulas ISO 7243 (com/sem sol), limites NR-15 Quadro 3, avaliação OK/ALERTA/CRÍTICO, DB registro/listagem com data atual
- `test_dds.py`: temas, registro (JSON participantes, IDs incrementais, observações), listagem (limit, order, qtd_part)
- `test_ferramentas.py`: cadastro + UNIQUE, número upcase, entrega→Em uso, devolução→Disponível/Manutenção, histórico por funcionário, contar_por_status

### Técnico
- **Migração 4.4**: tabela `dds` + 2 índices; `config.py` → `MIGRATION_VERSION = "4.4"`
- Menu: DDS adicionado em SST / Compliance; 82 itens em `menu_ordem.json`
- Baseline: **4728 passando, 0 falhas**

---

## 2026.14 (2026-06-22)
### Adicionado — Pacote Campo / Cana-de-Açúcar
- **NR-31 Rural** (`utils/nr31.py`): checklist de conformidade NR-31 (Portaria MTE 86/2005) com 27 itens em 6 categorias (Água, Sanitários, Transporte, EPIs Rurais, Saúde, Segurança); registro diário por turno/frente/responsável; histórico colorido com % conformidade; alerta de não-conformes antes do turno
- **Ferramentas Rastreáveis** (`utils/ferramentas.py`): cadastro de facões e equipamentos cortantes com número gravado (exigência NR-31); vinculação ferramenta↔funcionário; entrega/devolução com condição; histórico completo; inventário por status (Disponível/Em uso/Em manutenção/Extraviado/Descartado)
- **Monitoramento de Calor WBGT** (`utils/wbgt.py`): registro diário de temperatura bulbo úmido/seco/globo; cálculo automático WBGT (ISO 7243); limites NR-15 Anexo 3 por regime de trabalho (Leve/Moderado/Pesado); regime recomendado de pausas; alertas OK/ALERTA/CRÍTICO; aba de referência com tabela NR-15 e fórmulas; registro essencial para defesa em ações trabalhistas

### Técnico
- **Migração 4.3**: 3 novas tabelas (`nr31_checklist`, `ferramentas`, `ferramentas_historico`, `monitoramento_calor`) + 8 índices; `config.py` → `MIGRATION_VERSION = "4.3"`
- Menu: 3 novas rotas em categoria "SST / Compliance"; 81 itens em `menu_ordem.json`
- Baseline: **4650 passando, 0 falhas**

---

## 2026.13 (2026-06-22)
### Corrigido
- **cnab.py**: `_data_cnab` definida duas vezes (linhas 40 e 233 com nomes de parâmetro distintos) — duplicata na linha 233 removida
- **provisoes.py**: lógica invertida no cálculo do 13º — `frac_mes=0` (funcionário novo) gerava `salario/12` em vez de 0; `frac_mes=12` dava mesmo resultado errado; corrigido com `meses_decimo = frac_mes if frac_mes > 0 else (12 if meses > 0 else 0)`
- **dirf.py**: WHERE tautológico `status != 'Ativo' OR status = 'Ativo'` (sempre TRUE) → `WHERE status = 'Ativo'`
- **gfip.py**: colunas `pis_pasep` e `categoria_esocial` sem `COALESCE` causavam crash em bancos sem migração 4.0 aplicada
- **folha_mensal.py + afastamentos.py**: `calcular_inss`/`calcular_irrf` importados de `constantes_trabalhistas` (módulo errado → stub de 9% flat); corrigido para `calculos_trabalhistas`; `calcular_irrf` retorna dict — extraído `irrf_result["irrf"]`
- **decimo_pdf.py**: classes `PDF` definidas dentro de funções (violação CLAUDE.md) — extraídas para `_RescisaoPDF` e `_DecimoPDF` em nível de módulo

### Deduplicação
- **FGTS_ALIQUOTA**: literais `* 0.08` substituídos por `* FGTS_ALIQUOTA` em `calculos_trabalhistas.py` (3 ocorrências), `chatbot_rh.py` e `dashboard_graficos.py`
- **chatbot_rh.py**: tabelas INSS/IRRF inline de 2024 (~15 linhas) removidas; usa `calculos_trabalhistas.calcular_inss/calcular_irrf` com extração do dict
- **decimo_pdf.py**: `_pdf_safe` e `_get_logo_path` locais removidos; importados de `utils/pdf_base`

### Limpeza
- **abas/home_v3.py** deletado (837 linhas, zero imports em produção, zero testes)
- **config/menu_ordem.json**: 33 rotas órfãs adicionadas (47 → 80 itens) — todos os módulos das sessões 9–10 agora acessíveis via menu

### Adicionado
- **Filtros rápidos — 5 telas**:
  - `funcionarios_listagem.py`: selectbox Função/Cargo na linha de filtros (junto com Status e Equipe)
  - `banco_horas.py` (Visão Geral): pills Positivo ▲ / Negativo ▼ / Zerado ◆ / Todos + Equipe + busca por nome
  - `ocorrencias_ui.py` (Consultar): filtros Gravidade (Baixa/Média/Alta/Info), Status (Ativo/Cumprido/Cancelado) e Responsável (texto)
  - `folha_mensal.py` (Histórico): filtros Ano e Status da folha (Aberto/Pago/Cancelado)
  - `ferias.py` (Listagem): selectbox Funcionário + pills Futuras / Em andamento / Passadas

### Técnico
- Baseline: **4650 passando, 0 falhas** (13 skipped, 4 xfailed pré-existentes)

---

## 2026.12 (2026-06-20)
### Corrigido
- **Sidebar mobile na web**: bloco `@media (max-width: 1024px)` era injetado em todos os ambientes, espremendo o conteúdo em coluna estreita no celular; agora só injetado quando `KITAGAWA_EXE=1` (launcher pywebview)
- **PWA na web**: `inicializar_pwa()` não tenta mais escrever no `static/` read-only do Streamlit Cloud; erro `Permission denied` eliminado
- **Threads sem contexto Streamlit**: `notificar_aniversarios` e `notificar_alertas_criticos` usavam `st.session_state` e `st.toast` em threads daemon — warnings `missing ScriptRunContext` eliminados; substituídos por flags de módulo
- **Backup no Streamlit Cloud**: backups eram perdidos ao reiniciar container; `backup_automatico_diario()` agora sincroniza para Google Drive quando `GDRIVE_*` secrets configurados

### Adicionado
- **PWA web via Blob URL**: `_injetar_manifest_web()` injeta `<link rel="manifest">` no `document.head` da página via Blob URL (mesmo origem, sem escrita em disco)
- **CNAB 240 no Fechamento de Mês**: nova aba "🏦 CNAB 240" gera remessa bancária para crédito de salários diretamente da tela de fechamento (BB, CEF, Bradesco, Itaú)
- **Testes ppp.py** (21 casos): cobertura completa das funções de DB e geração PDF do PPP
- **Testes recuperacao_emergencia.py** (20 casos): verificação de integridade, backup zip/db, restauração automática e diagnóstico completo

### Técnico
- `abas/configuracoes_tema.py`: `bloco_sidebar_fixa` calculado antes do `return`; condicionado a `os.environ.get("KITAGAWA_EXE")`
- `utils/pwa.py`: `_injetar_manifest_web()` via `st.components.v1.html` com Blob URL; early return em ambiente web sem KITAGAWA_EXE
- `utils/notificacao_desktop.py`: `_aniversarios_data_notificada: str` e `_alertas_criticos_notificados: bool` como flags de módulo
- `utils/backup.py`: `storage_drive.salvar(f"backups/{nome}", bytes)` chamado após backup bem-sucedido quando `_modo_drive()` ativo
- `utils/fechamento_mes.py`: 3ª aba com `gerar_cnab240()` lendo `salario_base/agencia_banco/conta_banco/banco_codigo` do banco
- Baseline: **4695 passando, 0 falhas**

---

## 2026.11 (2026-06-20)
### Adicionado
- **Cobertura de testes — infraestrutura e negócio**: 10 novos arquivos de teste cobrindo módulos de cálculo, utilitários e CRUD
- **205 novos casos de teste** — baseline: 4654 passando, 0 falhas

### Técnico
- `test_folha_mensal.py`: `calcular_folha_funcionario` — HE50/100, periculosidade 30%, insalubridade (mínimo/médio/máximo), desconto falta, VT teto 6%, FGTS 8%, líquido
- `test_constantes_trabalhistas.py`: FAIXAS_INSS (4 faixas), FAIXAS_IRRF (5 faixas), `faixas_inss_vigentes()`, `faixas_irrf_vigentes()`, `salario_minimo_vigente()`
- `test_turnover_calculos.py`: `calcular_headcount_mensal`, `calcular_distribuicao_motivos`, `calcular_por_equipe` (custo × fator reposição), `calcular_kpis`
- `test_quota_social.py`: `_pct_pcd_obrigatorio` (5 faixas Lei 8.213/91) + `calcular_quotas` com DB mock
- `test_simulador_reajuste.py`: `calcular_impacto` — reajuste positivo/negativo/zero, não muta original
- `test_uploads_nomes.py`: `_sanitizar`, `gerar_nome_aso/folha_ponto/guia_fgts/ordem_servico/periodico/cnh` (7 funções puras)
- `test_relatorios_calculos.py`: `calcular_metricas_presenca`, `converter_str_para_time` (NaN/None/FOLGA), `aplicar_ferias_no_ponto`
- `test_migrations_runner.py`: `_versao_tuple`, `obter_versao_banco`, `listar_migracoes_pendentes`, validação de sequência crescente
- `test_onboarding.py`: CRUD completo com DB mock — `criar_checklist` (TEMPLATES), `atualizar_tarefa`, `adicionar_tarefa`, `deletar_tarefas_funcionario`
- `test_sucessao.py`: `salvar_entrada` (upsert via INSERT OR REPLACE), `listar_plano`, `remover_entrada` — DB mock com UNIQUE constraint

---

## 2026.10 (2026-06-20)
### Adicionado
- **Cobertura de testes expandida**: 10 novos arquivos de teste cobrindo lógica de negócio crítica — RBAC, provisões CLT, jornada 12x36, nine-box, PDI, avaliação 360°, heatmap absenteísmo, NLP offline, CAGED formatação, CAT
- **181 novos casos de teste** — baseline: 4449 passando, 0 falhas

### Técnico
- `test_rbac.py`: `pode_acessar`, `eh_admin`, `perfil_efetivo`, `label_perfil` — todos os 6 perfis testados
- `test_provisoes.py`: `calcular_provisoes_funcionario` — FGTS, multa 40%, férias proporcionais, 13º, arredondamento 2 casas
- `test_jornada_12x36.py`: `gerar_escala_12x36` (colunas, horas, dias do mês) + `validar_escala_12x36` (alertas CLT 180h e 36h mínimo)
- `test_nine_box.py`: `_escala_3` (limites exatos 1/2/3) + `coletar_nine_box` (DB mock)
- `test_pdi.py`: CRUD completo — `criar_pdi`, `adicionar_acao`, `atualizar_status_acao`, `listar_pdis`, `listar_acoes`
- `test_avaliacao_desempenho.py`: `criar_ciclo`, `salvar_resposta` (nota_geral calculada, upsert), `resultado_ciclo`, `listar_ciclos`
- `test_heatmap_absenteismo.py`: `montar_heatmap` — percentuais 0%/50%/100%, pivot shape, NaN ausentes
- `test_ocorrencias_nlp.py`: tier offline `_classificar_regras` — 9 categorias + fallback + case insensitive
- `test_caged.py`: 7 funções puras de formatação CAGED (salário 12 chars, CPF/PIS 11 chars, nome 40 chars uppercase sem acento, data DDMMAAAA, CBO, tipo emprego)
- `test_cat.py`: `registrar_cat`, `listar_cats` (filtros), `obter_cat`, `atualizar_status_cat` (DB mock)

---

## 2026.9 (2026-06-20)
### Adicionado
- **PWA instalável**: sistema agora pode ser instalado como app no Chrome/Edge via botão "Instalar"
- Ícone 192×192 (any) e 512×512 (any + maskable com padding 20% para Android)
- Funciona em modo servidor (`KITAGAWA.exe --servidor`) e dev local

### Técnico
- `pwa/manifest.json`: display `standalone`, theme `#1e5099`, lang `pt-BR`, 3 ícones
- `pwa/icon-192.png`, `pwa/icon-512.png`, `pwa/icon-512-maskable.png`: gerados via PIL do logo original
- `utils/pwa.py`: `inicializar_pwa()` — copia `pwa/*` para `streamlit/static/`, patcha `index.html` com `<link rel="manifest">` + `<meta theme-color>` + `<link apple-touch-icon>`; idempotente (só opera se arquivo ausente ou mais novo); suporte a PyInstaller `_MEIPASS`
- `app.py`: chama `inicializar_pwa()` no início de `main()` via try/except com fallback flat-import

---

## 2026.8 (2026-06-20)
### Adicionado
- **9 arquivos de teste P0** cobrindo módulos sem cobertura: aprovação, benefícios, export_utils, gestão de contratos, cargos e salários, agenda de exames, advertências, afastamentos, organograma
- 157 novos casos de teste — baseline: 4268 passando, 0 falhas

### Corrigido
- `utils/export_utils.py`: `exportar_pdf_tabela()` retornava `ZeroDivisionError` ao receber DataFrame sem colunas — adicionado early return `if not cols: return None`
- `utils/epi_pdf.py`: classe `PDF(FPDF)` definida dentro de função — extraída para nível de módulo como `_EpiPDF` (regra: nunca definir classes dentro de funções)

---

## 2026.7 (2026-06-20)
### Adicionado
- **Audit trail completo**: alterações em funcionários, EPI, aprovações e entregas agora são registradas automaticamente na Auditoria
- **Validação de PIS/PASEP**: dígito verificador validado antes de salvar
- **Validação de CNPJ**: dígitos verificadores com algoritmo oficial
- **Export multi-formato**: todos os relatórios agora oferecem botões Excel, CSV e PDF
- **RBAC — nível Admin**: novo perfil `admin` acima de `gestor`, com acesso completo incluindo usuários e sistema
- **Mobile responsivo**: CSS adaptativo para telas até 640px — toque mínimo 44px, inputs sem zoom, tabelas com scroll horizontal
- **Saúde do Sistema**: tela dedicada acessível pelo menu (categoria Sistema)
- **Changelog**: esta tela — histórico de versões do sistema

### Técnico
- `utils/export_utils.py`: helper `botoes_exportar(df, nome, key_prefix)` reutilizável
- `utils/cpf_cripto.py`: funções `validar_pis()` e `validar_cnpj()` adicionadas
- `utils/rbac.py`: perfil `admin` + função `eh_admin()`
- `utils/auth_core.py`: `NIVEIS` inclui `"admin"`; fallback `nivel_acesso` reconhece `admin`
- Testes P0: `test_esocial.py` (26), `test_cnab.py` (20), `test_dirf.py` (26), `test_gfip.py` (22) — 94 testes novos

---

## 2026.6 (2026-06-17 / Sessão 10)
- Tela inicial redesenhada (`home_v2.py`) com KPI bar, 5 grupos de atalhos e clima
- 9 módulos órfãos registrados no menu (QR Ponto, Custo por Equipe, KPIs RH, Crachá etc.)
- 28 novos arquivos de ajuda em `docs/ajuda/`
- Baseline: 3912 testes passando

## 2026.5 (2026-06-17 / Sessão 9)
- Migração 4.0: 13 tabelas novas (PDI, 9-Box, CNAB, e-Social, GFIP, DIRF etc.)
- Novos módulos: simulador de reajuste, provisões, turnover, sucessão, heatmap absenteísmo, jornada 12x36, contrato PDF, e-Social XML, DIRF, GFIP/SEFIP, CNAB 240, cotas sociais, cargos e salários, avaliação 360°, PDI, 9-box, gestão de contratos, agenda de exames, benefícios VT/VA, previsão de folha, relatório executivo

## 2026.4 (2026-06-16 / Sessão 8)
- Onboarding automático ao cadastrar funcionário
- Auto-rescisão: banner com link direto ao salvar status "Demitido"
- Alertas de férias vencidas (+330 dias)
- Favoritos no menu (até 5 itens)
- Tour guiado de 5 passos

## 2026.3 (2026-06-15 / Sessão 7)
- Migração 3.9: tabela `solicitacoes_aprovacao` + `gestor_direto`
- Módulo de aprovações (férias, hora extra, abono, troca de escala)
- Organograma interativo: treemap, sunburst, gestor
- Sidebar redesenhado com grupos/categorias
- 4 novos temas: Solarized, Oceano, Pôr do Sol, Midnight

## 2026.2 (2026-06-14 / Sessão 6)
- Integração Groq (LLM gratuito) como 4° tier do chatbot e analytics
- `utils/llm_local.py`: `chamar_groq()`, `verificar_groq()`, `buscar_web()`
- Bug fixes: importar_relatorio_fgts.py (TypeError), dashboard_alertas.py (meses negativos)

## 2026.1 (2026-06-13 / Sessões 1–5)
- Auditoria de profissionalismo completa (FASE 1–5)
- FastAPI REST (`api/main.py`) com X-API-Key e 7 endpoints
- Chatbot RH com tool calling multi-turn
- Migração 3.7: 6 índices de performance
- Migração 3.8: uniformes (catálogo + entregas)
- Launcher standalone (PyInstaller) com modo servidor
- Baseline: 3834 testes passando

## 2026.0 (Primeiro commit)
- Estrutura inicial do sistema com ponto eletrônico, funcionários, escala, banco de horas, férias, atestados, EPIs, ocorrências, relatórios básicos

## 🔧 Estoque de Peças — histórico do app separado (até 2026-10-08)

### Últimas mudanças antes da integração ao RH

#### Corrigido
- A planilha de controle do almoxarifado enviada em **Importar planilha** (a lista simples) lia só a primeira aba
  (saídas) e mostrava todas as linhas com erro. Agora o sistema percebe que é a planilha de várias abas e abre
  a importação certa ali mesmo. A coluna PRODUTO também passa a valer como nome da peça na lista simples.
- Importação de planilha: célula de quantidade (ou mínimo/custo) vazia numa peça já cadastrada **zerava** o saldo
  (com ajuste de inventário) e o mínimo dela.
- **F5 voltava para a tela de login** com "manter conectado" marcado (principalmente com o banco na nuvem,
  que deixa a página mais lenta): o código do cookie era trocado no banco antes de o navegador receber o
  novo, e o antigo era apagado na hora. Agora o código anterior ainda vale por 10 minutos depois da troca,
  o cookie é regravado até o navegador confirmar, e códigos que nunca chegaram ao navegador são limpos.
  Sair do sistema e "desconectar os outros aparelhos" encerram também esses códigos anteriores.
- **Estorno feito por duas pessoas ao mesmo tempo** devolvia a peça duas vezes; agora o segundo é recusado.
- **Recebimento do mesmo pedido por duas pessoas ao mesmo tempo** podia dar entrada em dobro no estoque; e
  receber/cancelar/enviar ao mesmo tempo podia receber num pedido já cancelado. Agora a segunda ação é
  recusada com aviso para abrir de novo e conferir.
- **Usuário desativado ou excluído** continuava usando o sistema aberto por até 8 horas, e mudança de perfil
  só valia depois de entrar de novo. Agora a sessão confere o usuário a cada 30 segundos.
- Tentativas de senha errada feitas ao mesmo tempo (outra aba/aparelho) não se perdem mais na contagem do bloqueio.
- **O.S.:** duas pessoas abrindo a tela no mesmo segundo geravam o mesmo número, e a segunda não conseguia
  gravar; agora ganha outro número. "Últimas O.S." (PDF), Indicadores e Pneus ordenavam a data como texto
  (31/01 aparecia depois de 01/02).
- Renomear máquina, pessoa ou fazenda para um nome que já existe mostrava erro técnico; agora avisa.
  Fazendas/setores cadastrados em *Máquinas e Pessoas* ficam em maiúsculas, como nas saídas.
- Importação da planilha: datas gravadas como número do Excel ou com hora ("05/10/2026 08:30") eram ignoradas.
- Importação da planilha (conferida com *Estoque Kitagawa 2026.xlsx*):
  - Aba com **mais de uma seção** (ex.: *ALMOXARIFADO SFS* com "ROLAMENTOS" e depois "PEÇAS VARIADAS"): o
    cabeçalho do meio virava uma peça com erro e as peças sem código da segunda seção (bomba hidráulica,
    contator, diafragma...) se perdiam. Agora cada seção é lida com o próprio cabeçalho.
  - **Rolamentos** perdiam a marca e o nome (ficavam só com o código, na categoria "Outros"), e o mesmo
    rolamento de duas marcas era contado uma vez só. Agora: "ROLAMENTO 6204-2RS", marca TIMKEM, categoria
    Rolamentos, uma peça por marca; marca e código digitados trocados são desvirados.
  - Código e marca na mesma célula ("R10020 DELA ROSA") são separados; só a marca na coluna de código
    ("AGCO", "TUROTEST") vira a marca; aspas soltas no código ("CZ'120") são removidas.
  - Na aba de lubrificantes, nomes como "15 W 40", "SPIRAX" ou "433" viram "OLEO 15W40", "OLEO SPIRAX",
    "OLEO 433" (o código gerado continua o mesmo, para não duplicar quem já importou).
  - Com "cadastrar os produtos das saídas" ligado, produto que batia com mais de uma peça (ex.: "OLEO 85W140",
    três óleos no estoque) virava peça nova; agora fica pendente para você escolher qual é.
  - Aba de retirada sem nenhuma data (ex.: *LUBRIFICANTE SÃO FRANCISCO*, que só lista os óleos já contados no
    estoque) aparece desmarcada com o aviso "controle ainda não preenchido".
- Mensagem de lançamento mostra o saldo realmente gravado; baixa de O.S., edição/exclusão de peça e
  fornecedores desfazem a operação inteira se der erro no meio.

#### Alterado
- **Código da peça não é mais obrigatório** (cadastro e importação de planilha): sem código, o sistema cria um
  automático (SC-00001, SC-00002...). Na planilha, linha sem código com o mesmo nome de uma peça já cadastrada
  atualiza essa peça. Só o nome continua obrigatório.
- Importação de planilha: quantidade, mínimo, máximo e custo **em branco** não são erro: ficam 0 na peça nova e
  não mudam na peça que já existe.
- Importação da planilha: a chave *Cadastrar também os produtos das saídas que não estão nas abas de estoque*
  vem ligada, para todo o histórico de saídas entrar (os produtos novos ficam com saldo zero).
- Código reorganizado em módulos menores (nenhum passa de 1000 linhas): `database.py` agora reúne
  `banco_conexao`, `banco_estrutura`, `banco_estoque`, `banco_configuracoes`, `banco_usuarios` e
  `banco_pedidos`; as telas de `estoque.py` foram para `telas_comum`, `telas_consulta`, `telas_compras` e
  `telas_cadastro`. Nada muda para quem usa o sistema.

### [2026.10.7] — 2026-10-05

#### Adicionado
- **Almoxarifados (estoque por cidade):** cadastre os locais em *Configurações → Regras do estoque*. Cada peça tem
  saldo e estoque mínimo em cada almoxarifado; o primeiro cadastrado recebe o estoque que já existia.
  - Seletor **📍** no topo: escolha uma cidade para ver e lançar só nela, ou **Todos** para ver tudo somado (a
    Consulta mostra a coluna *Por almoxarifado* e a ficha da peça o saldo/mínimo de cada local).
  - Início, Consulta, Reposição, Histórico, Relatórios e o aviso de "em falta" seguem a cidade escolhida.
  - **🔁 Transferência** entre almoxarifados (o total não muda; não é estornada, faz-se a de volta).
  - Estorno volta no mesmo almoxarifado do lançamento; saída sem saldo naquele local é bloqueada.
- **Importação da planilha do almoxarifado** (*Cadastrar Peça → 📒 Planilha do almoxarifado*): reconhece as abas
  de estoque (SFS/Barretos, lubrificantes, filtros) e de saídas pelo cabeçalho; entende quantidades como
  "2 [40L]", "[18KG] 1", "1 PACOTE DE 100 PEÇAS", "500 ML"; limpa códigos (traços, CNPJ, lote) e marcas
  ("JHONN DEERE" → "JOHN DEERE"); junta a mesma peça de abas diferentes com o saldo de cada cidade; liga cada
  saída à peça pelo código ou nome (com escolha manual para os casos duvidosos) e refaz o histórico com as
  datas da planilha, terminando no saldo das abas de estoque. Frotas, pessoas, fazendas e fornecedores
  entram nas listas do sistema. Tudo é gravado de uma vez (ou nada).
- **Fazenda / setor de destino e lote** nas saídas (tela de saída, histórico, busca e Excel); lista de
  *Fazendas e Setores* em *Máquinas e Pessoas*; relatório de **retiradas por fazenda/setor**.
- Ficha da peça: **onde foi usada** (por máquina, fazenda/setor e pessoa) e **quando chegou** (entradas com
  fornecedor, NF, quem recebeu e quem lançou).
- Recebimento de pedido, recebimento por planilha, lista de compras e O.S. perguntam **em qual almoxarifado**
  quando o topo está em "Todos" (com uma cidade escolhida, lançam nela).

#### Corrigido (revisão antes de usar)
- Importação: peça digitada duas vezes na mesma aba (linhas vizinhas iguais, ex.: RE195491 6 + 6) era somada
  em dobro; agora conta uma vez, e a prévia lista **todas** as peças repetidas para você decidir uma a uma.
- Importação: categoria pela palavra que vem primeiro ("MANGUEIRA ... ÓLEO" é mangueira, não lubrificante;
  "BOMBA HIDRÁULICA" é hidráulica, não motor) e aviso de "quantidade em embalagens" só para óleo/graxa.
- Com uma cidade escolhida, a ficha da peça mostrava o saldo total; agora mostra o daquela cidade. O histórico
  mostra o saldo no almoxarifado ao lado do total, e o PDF diz de qual almoxarifado é.
- Ajuste de inventário pode contar peça que ainda não existe na cidade escolhida.
- Em "Todos", o estoque mínimo da peça (soma das cidades) fica travado na edição; muda-se o de cada cidade.

### [2026.10.6] — 2026-10-04

#### Adicionado
- **Quantidade com vírgula para produtos a granel:** peças em **L, kg ou m** aceitam valores como 2,5 L de óleo
  ou 0,5 kg de graxa em entradas, saídas, inventário, O.S., pedidos, importação e planilha de recebimento.
  Peças contadas (un, pç, jg, kit, cx) continuam só com números inteiros, e o sistema avisa se vier vírgula.
- **Embalagem de compra:** no cadastro da peça, informe como o fornecedor vende (ex.: *caixa com 100 pç*,
  *balde de 20 L*). A lista de compras, o pedido de compra (tela, WhatsApp e PDF) e a planilha de recebimento
  passam a sair em embalagens fechadas ("3 cx c/ 100 pç", com o preço da caixa), e o estoque continua na unidade.
- **Entrada em embalagens:** na Entrada, peças com embalagem permitem digitar "chegaram 2 caixas a R$ 500" e o
  sistema converte para 200 pç a R$ 5,00.
- **Unidade e embalagem automáticas pelo nome:** no cadastro (opção *Automático*) e na importação de planilha,
  "Óleo 15W40 balde 20 L" vira unidade L com embalagem balde de 20; "Parafuso M8" vira pç.

#### Corrigido
- Peça com saldo fracionado (ex.: 0,5 L) aparecia como **🔴 Em falta**.
- Estorno de lançamento fracionado: 0,5 L dizia "nada a estornar" e 2,5 L estornava só 2.
- No Histórico, selecionar um lançamento com quantidade fracionada travava a tela.
- Pedido com 0,5 L faltando não mostrava mais a área de recebimento.
- Saldos e quantidades com vírgula eram truncados nas telas, no PDF e nas mensagens (2,5 L aparecia como 2).

#### Alterado
- Totais de "unidades" que somavam litros com peças (Histórico, Consulta, PDF) foram trocados por contagem
  de lançamentos/peças, que fazem sentido com unidades diferentes.

### [2026.10.5] — 2026-10-03

#### Adicionado
- **Atalho para cadastrar código desconhecido:** ao ler pela câmera (ou buscar na Consulta) um código que não
  existe, aparece o botão **➕ Cadastrar esta peça**, que abre o cadastro com o código já preenchido. Vindo da
  tela de Entrada e Saída, depois de cadastrar o sistema volta para o lançamento com a peça selecionada.

#### Corrigido
- **Dados de exemplo voltavam sozinhos:** se todas as máquinas, pessoas ou peças fossem apagadas, os exemplos
  eram recriados quando o servidor reiniciava. Agora os exemplos entram uma única vez, só num banco totalmente
  vazio; apagar depois não traz nada de volta (nem o "voltar ao padrão" das Configurações).
- O aviso de código não cadastrado sumia ao clicar em qualquer coisa; agora fica até escolher uma peça.

### [2026.10.4] — 2026-10-03

#### Adicionado
- **Pedidos de Compra** (Gestão → Pedidos de Compra):
  - criação manual (já sugere as peças do fornecedor que estão no mínimo) ou pela **Reposição**, com o botão
    *Gerar pedidos de compra* (um pedido por fornecedor);
  - numeração sequencial (PC-0001…), situação *Aberto → Enviado → Recebido em parte → Recebido* (ou *Cancelado*)
    e histórico de tudo o que aconteceu no pedido;
  - envio ao fornecedor com texto pronto, botão de WhatsApp e **PDF do pedido** (dados do fornecedor, itens,
    total e assinaturas), registrando a previsão de entrega;
  - **recebimento em partes** pela tela ou pela planilha do pedido: dá entrada no estoque com a NF e atualiza
    o pedido na mesma operação; não deixa receber mais do que falta;
  - aviso de **pedidos atrasados** e não enviados na tela inicial;
  - **pontualidade dos fornecedores** (prazo real e % de entregas no prazo) e **histórico de preços** por peça.
- A lista de compras **desconta o que já foi pedido** e ainda não chegou (coluna *Já pedido*), para não comprar em dobro.
- Ficha da peça mostra quanto está em pedido e o histórico de preços pagos.
- **Testes de navegador** no repositório (`tests/navegador`) e **testes automáticos no GitHub Actions** a cada envio.
- `.streamlit/config.toml` com proteção XSRF, limite de upload e menu do Streamlit escondido.
- README com o passo a passo para acesso pela internet com **HTTPS** (Cloudflare Tunnel, certificado ou proxy).

#### Alterado
- Cookie de "manter conectado" reforçado: `SameSite=Strict`, `Secure` automático em HTTPS, **código trocado a
  cada entrada automática** e **válido só no mesmo tipo de navegador/aparelho** (cookie copiado é recusado).

#### Corrigido
- **Lançamentos simultâneos:** duas pessoas lançando a mesma peça ao mesmo tempo podiam perder uma das
  baixas. Agora a gravação só acontece se o saldo não mudou desde a leitura; senão relê e tenta de novo
  (testado com 8 lançamentos em paralelo).

#### Removido
- Pastas `api/` e `pwa/` (aplicativo antigo que gravava em CSV e não funcionava mais com o banco atual).

### [2026.10.3] — 2026-10-03

#### Adicionado
- **Relatório de estoque em PDF** (Relatórios → 📄 Relatório em PDF), com cabeçalho com logo, empresa,
  data de emissão, quem gerou e numeração "Página X de Y". Escolha as seções:
  - **Resumo geral:** cartões (peças, unidades, valor, em falta, abaixo do mínimo, em dia) e gráficos de
    valor por categoria e das peças com mais dinheiro parado;
  - **Posição do estoque:** agrupada por categoria ou por localização, com subtotais, total geral e
    situação colorida (em falta / repor / OK);
  - **O que comprar:** lista de reposição por fornecedor com quantidade sugerida e total estimado;
  - **Movimentações do período** (30/90/180/365 dias): entradas, saídas, ajustes, peças mais consumidas
    e gasto por máquina;
  - **Curva ABC do consumo;**
  - **Folha de inventário** ordenada por prateleira, com caixas para anotar a contagem, campos de
    assinatura e opção de contagem às cegas (sem mostrar o saldo do sistema).
  - Filtros: todas as peças, só em falta/abaixo do mínimo, só com saldo e por categoria.
- Botão **📄 PDF desta lista** na tela Consultar (gera o PDF exatamente com a busca/filtros aplicados).

### [2026.10.2] — 2026-10-03

#### Adicionado
- **Manter conectado:** ao atualizar a página (F5) a pessoa continua logada, por 30 dias por padrão
  (ajustável em Configurações → Segurança). O navegador guarda só um código aleatório; o banco guarda o hash dele.
  Sair, trocar a senha, ter a senha redefinida ou ser desativado desconecta os aparelhos.
- **Minha conta → Aparelhos conectados:** lista de onde a conta está aberta e botão para desconectar os outros.
- **Planilha de recebimento:** baixe um modelo com as peças pedidas (ou as que estão para repor, ou todas),
  preencha a quantidade que chegou, o custo e a nota fiscal, envie o arquivo e dê entrada em tudo de uma vez.
  Disponível em *Entrada e Saída* e em *Reposição*. Linhas em branco são ignoradas e as com erro são apontadas
  antes de lançar; o lote entra inteiro ou não entra.
- **Configurações → Segurança:** dias do "manter conectado", tempo de inatividade, tentativas e tempo de bloqueio.

#### Alterado
- **Menu do topo redesenhado:** barra compacta (logo, alertas clicáveis que abrem a Reposição, modo escuro,
  usuário), seções em pílulas e telas como abas sublinhadas, todas com ícone.
- No celular a barra fica em duas linhas e as seções/abas rolam para o lado.
- Botão "Deploy" e o menu ⋮ do Streamlit escondidos.

#### Corrigido
- Abas "Entrada e Saída" e "Consultar" se sobrepunham em telas mais estreitas.
- Aba ativa ficava desalinhada das outras.
- Abrir o endereço `/inicio` mostrava "Page not found".
- Aviso de Caps Lock ficava por cima da dica "Press Enter to submit form".
- Cache da conexão e das configurações não diferenciava o banco em uso (parâmetros com `_` são ignorados
  pelo cache do Streamlit).

### [2026.10.1] — 2026-10-03

#### Adicionado
- **Tela de login** com logo animado, aviso de **Caps Lock ativado** nos campos de senha e dica de primeiro acesso.
- **Usuários:** criar, editar, desativar, excluir, definir nova senha e desbloquear; registro de acessos
  (logins, recusas, bloqueios, alterações de usuários).
- **Perfis de acesso:** 👑 Administrador, 📦 Almoxarifado, 🔧 Mecânico (só saídas, O.S. e pneus) e
  👁️ Somente consulta. Menus e botões aparecem conforme o perfil.
- **Segurança:** senhas com hash PBKDF2 (nunca guardadas em texto), troca obrigatória da senha provisória,
  bloqueio após tentativas erradas, saída automática por inatividade e proteção do último administrador.
- **Minha conta:** cada pessoa troca a própria senha.
- **Configurações:** tema **claro / escuro / automático**, cor de destaque, botões grandes (tablet/luva),
  nome da empresa, regras da reposição (dias de consumo, margem, prazo padrão), mínimo padrão,
  aviso de variação de custo, exigência de responsável na saída, backup e informações do sistema.
- Chave **🌙 Modo escuro** no cabeçalho para trocar o tema com um toque.
- O histórico mostra **quem lançou** cada movimentação (usuário logado).

#### Alterado
- **Menu horizontal no topo** (sem menu lateral), com seções Estoque, Gestão, Oficina e Sistema;
  alertas de estoque e o usuário logado ficam no cabeçalho.
- Gráficos acompanham o tema claro/escuro.
- O campo "quem retirou/recebeu" já vem marcado com a pessoa logada, quando ela está na lista.

#### Corrigido
- PDF da oficina quebrava com emojis no status da O.S. (ex.: "🔧 Em Manutenção"); o texto agora é
  limpo antes de ir para o PDF, mantendo os acentos. Fonte "Arial" (descontinuada no fpdf2) trocada por "helvetica".
- Servidor já aberto não criava as tabelas novas após atualização (cache da preparação do banco ignorava
  a versão da estrutura); agora a estrutura tem número de versão e a migração roda de novo quando muda.

### [2026.10.0] — 2026-10-03

O sistema passa a ser centrado no **estoque de peças**, com as telas da oficina integradas a ele.

#### Adicionado
- **Menu lateral** com três grupos: 📦 Estoque, 📑 Gestão e 🔧 Oficina.
- **Início:** números do dia (peças, valor em estoque, em falta, abaixo do mínimo, lançamentos),
  botões grandes de ação rápida, lista "Precisa de atenção", últimos lançamentos e guia de primeiros passos.
- **Entrada e Saída** em 3 passos:
  - entrada com fornecedor, nota fiscal e recálculo do **custo médio ponderado**;
  - saída com responsável obrigatório, máquina de destino e **bloqueio de saldo negativo**;
  - **ajuste de inventário** a partir da contagem física, com motivo.
- **Consultar Estoque:** busca sem acento por nome, código, marca, prateleira, fornecedor ou máquina;
  filtros por categoria, máquina e situação; leitura de código de barras pela câmera; exportação para Excel.
- **Ficha da peça:** saldo, mínimo/máximo, custo, localização, máquinas que usam a peça, gráfico da
  evolução do saldo, últimos lançamentos, edição e arquivamento.
- **Reposição / Compras:** lista sugerida com três motivos (em falta, abaixo do mínimo, acaba antes do
  prazo de entrega do fornecedor), quantidades editáveis, pedido por fornecedor com texto pronto,
  botão de WhatsApp, planilha do pedido e **entrada do pedido recebido de uma só vez**.
- **Histórico de movimentações** com filtros por período, tipo e texto, totais de entradas/saídas,
  exportação e **estorno** de lançamentos (cria o lançamento inverso, sem apagar nada).
- **Cadastro de peças** com categoria, unidade, localização, estoque mínimo/máximo, custo, fornecedor,
  máquinas compatíveis e observações; **importação de planilha** Excel/CSV com prévia e validação;
  lista de peças arquivadas com opção de restaurar.
- **Fornecedores:** cadastro com contato, telefone, e-mail, CNPJ e prazo de entrega.
- **Relatórios:** valor por categoria, consumo semanal, gasto por máquina, peças mais retiradas,
  retiradas por responsável, **curva ABC**, **itens parados** e giro anual estimado; exportação completa.
- **Banco de dados:** tabelas `movimentacoes_estoque` (kardex), `fornecedores` e `compatibilidade_pecas`.
- **Modo local (SQLite)** quando o Turso não está configurado: o sistema funciona sem internet.
- **Catálogo de demonstração** (32 peças, 6 fornecedores, 120 dias de histórico) criado só em banco vazio.
- **51 testes automatizados** (banco, regras de negócio e telas) e `README.md`.

#### Alterado
- A **Ordem de Serviço** registra no histórico do estoque a baixa de cada peça aplicada, com O.S.,
  máquina e mecânico.
- As telas da oficina foram movidas para `oficina.py`; o estoque fica em `estoque.py`, as regras em
  `estoque_logica.py` e o banco em `database.py`.
- A antiga aba "Estoque de Peças" foi substituída pelas telas novas.
- A exportação Excel da oficina inclui as abas de movimentações e fornecedores.
- **Excluir peça** passou a ser **arquivar**; a exclusão definitiva só é permitida para peças sem histórico.
- Renomear ou excluir uma máquina atualiza também as compatibilidades das peças.

#### Corrigido
- O arquivo `gitignore` não tinha o ponto inicial e era ignorado pelo git; agora é `.gitignore`, e o
  `secrets.toml` com o token do Turso deixa de correr o risco de ser enviado ao GitHub.
- Bancos existentes são migrados automaticamente (só acrescenta colunas, sem perder dados).

### [2026.9.0] — 2026-09-04
#### Removido
- Arquivos CSV antigos (`estoque_pecas.csv`, `lista_maquinas.csv`, `lista_mecanicos.csv`), substituídos
  pelo banco de dados.

### [2026.7.0] — 2026-07-17
#### Adicionado
- Painel de indicadores de manutenção com gráficos Plotly.
- Alertas de estoque baixo e em falta na O.S. e na barra lateral.
- Histórico de horímetro para cálculo de horas rodadas dos pneus.

#### Alterado
- Armazenamento migrado de CSV para o banco **Turso (SQL)**.
- Código separado em `database.py` e `utils.py`.
- Horários fixados no fuso de Brasília.

#### Corrigido
- Ordem do `st.set_page_config`, exportação do PDF com fpdf2 e função de validação do banco ausente.

## 🌾 Insumos Agrícolas — histórico do app separado (até 2026-10-08)

### 1.13.1 — 08/10/2026
- **Recuperação automática durante atualizações:** quando o Streamlit Cloud instala uma versão nova com o
  sistema aberto, às vezes aparecia um erro técnico (`KeyError: 'db'`, `'auth'`, `'popup_avisos'`...) e era
  preciso fazer *Reboot*. Agora o sistema mostra “Recarregando em instantes...” e volta sozinho. Se não
  conseguir depois de 3 tentativas, mostra uma mensagem explicando o que fazer e um botão **Tentar de novo**.
- Testes automáticos: nova etapa que simula esse erro de atualização.

### 1.13.0 — 08/10/2026
- **Cópias automáticas (proteção contra perder tudo):** antes de **Substituir tudo** pela planilha ou de
  **restaurar um backup**, o sistema guarda sozinho uma cópia completa dos cadastros, lançamentos e usuários.
  A cópia fica no próprio banco, então vale também no Supabase (antes isso só existia no banco local do
  computador). Em 💾 Importar / Backup › **🕒 Cópias automáticas** dá para baixar uma cópia ou **voltar** para
  ela; voltar também guarda antes o que existe, então dá para desfazer. Ficam as 10 mais recentes.
- **Validade na transferência:** ao transferir um produto, a validade e o lote do mais antigo na origem vão
  junto (dá para trocar). O produto passa a aparecer em ⏰ Validades e nos avisos também no local de destino.
  Se a quantidade for maior que o lote mais antigo, a tela avisa para lançar em duas transferências.
- **Relatórios:** a pizza “Nº de saídas por classe” não conta mais as devoluções.

### 1.12.0 — 08/10/2026
- **Corrigir fornecedor e preço:** a janela ✏️ Editar de uma entrada agora mostra **Fornecedor** e **Valor
  unitário (R$)**. Não é mais preciso excluir e lançar de novo para corrigir um preço. A quantidade 0 continua
  aceita (por exemplo, quando ainda não chegou a nota).

Revisão de todas as janelas. Correções:
- **Validades:** um lote antigo vencido continuava aparecendo como “vencido com saldo” enquanto houvesse
  qualquer saldo do produto no local, mesmo depois de usado e substituído por um lote novo. Isso dava alarme
  falso no Painel, nos Avisos e na janela de avisos ao entrar. Agora o sistema estima quanto resta de cada lote
  (sai primeiro o que chegou antes). A tela mostra **Resta deste lote** e **Total no local**.
- **Relatórios e Painel:** produtos em DOSE, BOMBONA, BAG e outras unidades sumiam das tabelas por fazenda,
  classe, mês e funcionário, e do gráfico mensal. Agora cada unidade tem a sua coluna e a sua opção no gráfico.
- **Usuários:** editar um usuário com uma senha que não confere salvava o nome e o perfil mesmo assim, e depois
  mostrava o erro. Agora nada é salvo. Também não aceita mais nome vazio.
- Testes automáticos: agora abrem também cada janela (editar e excluir lançamento, produto, fazenda, usuário,
  avisos) e conferem usuários, bloqueio por senha errada e validades. Saída mais limpa.

### 1.11.0 — 08/10/2026
- **Testes automáticos:** `testar (antes de publicar).bat` simula o uso do sistema (cadastrar, editar,
  excluir, movimentar, mesclar, renomear, importar, backup) e abre todas as telas clicando nos botões. Roda no
  SQLite e num PostgreSQL de teste igual ao Supabase, em bancos temporários: os dados reais nunca são tocados.
  Termina com **TUDO CERTO** ou com a lista do que falhou.
- **Nomes antigos recuperados:** produtos, fazendas e funcionários renomeados antes da 1.10.1 ganham o nome
  antigo como apelido automaticamente (o sistema recupera pela auditoria). Se o cadastro foi mesclado depois, o
  apelido vai para o que ficou.
- **Restaurar backup:** antes de confirmar, a tela mostra quantos produtos, movimentações e usuários o backup
  tem e avisa quais usuários atuais não estão nele (e perderiam o acesso), inclusive se for você.
- Modo demonstração: a janela de abertura mostra o login certo (admin / demo ou operador / demo).

### 1.10.1 — 08/10/2026
Nova revisão em busca de erros, com simulações de cadastrar, editar, excluir, movimentar e mesclar (no SQLite e
no PostgreSQL). Correções:
- **Renomear produto, fazenda ou funcionário:** o nome antigo se perdia. Na próxima importação da planilha
  (que ainda usa o nome antigo) o sistema cadastrava de novo e **duplicava as saídas históricas**. Agora o nome
  antigo vira apelido do cadastro, como já acontece na mesclagem.
- **Importação ("Atualizar sem apagar nada"):** ao ligar um nome desconhecido da planilha a um produto que já
  tem aquelas saídas, elas eram lançadas de novo. Agora as saídas que já existem são puladas.
- **Produtos:** dava para cadastrar um produto novo com o nome antigo de um produto mesclado, e a importação
  passava a mandar os lançamentos para o produto errado. Agora o sistema avisa qual é o cadastro certo (igual
  às fazendas e funcionários).
- **Mesclar duplicados:** se o cadastro já tinha sido mesclado em outra aba ou por outra pessoa, aparecia um
  erro (TypeError). Agora ele é ignorado, ou aparece um aviso para atualizar a página.
- **Histórico:** a coluna Origem aparecia vazia nos lançamentos do modo demonstração.

### 1.10.0 — 07/10/2026
- **Modo demonstração:** `testar (modo demonstracao).bat` abre o sistema com dados de exemplo (produtos,
  fazendas, funcionários, compras, saídas, transferências, um produto vencido e outros acabando), para
  mostrar ou testar sem mexer nos dados reais. Login **admin** / **demo** ou **operador** / **demo**.
  - Usa um banco temporário recriado a cada abertura; o Supabase e o banco local nunca são usados.
  - O login fica separado: entrar ou sair na demonstração não afeta o programa normal no mesmo navegador.
- **Validades:** as colunas Anotação, Lote e Classe vazias aparecem em branco, e não como "None".

### 1.9.0 — 06/10/2026
- **Apelidos para fazendas e funcionários:** ao mesclar (ex.: "VASCOCELOS" em "VASCONCELOS"), o nome antigo
  passa a ser reconhecido. Na próxima importação da planilha ele não é cadastrado de novo e as saídas vão para
  o cadastro certo, como já acontecia com os produtos.
  - As mesclagens de fazendas e funcionários feitas antes desta versão também viram apelidos
    automaticamente (o sistema recupera os nomes pela auditoria).
  - A importação não duplica uma saída que já existe só porque a planilha usa o nome antigo da fazenda.
  - Cadastrar uma fazenda ou funcionário com um nome antigo avisa qual é o cadastro certo.
  - Os apelidos entram no backup.

### 1.8.2 — 06/10/2026
Revisão geral do sistema em busca de erros. Correções:
- **Importação ("Atualizar sem apagar nada"):** quando dois nomes da planilha eram ligados ao mesmo produto
  (ex.: "XEQUE MATE" e "XEQUE MATTE") no mesmo local, o saldo era ajustado errado e podia até zerar. Agora os
  dois nomes são somados antes de comparar com o sistema.
- **Saída para fazenda:** o mesmo produto em duas linhas não somava as quantidades na hora de conferir o
  saldo, e podia deixar o estoque negativo sem avisar. Agora avisa.
- **Contagem do local inteiro:** apagar o número de um produto lançava uma perda de todo o estoque dele. Agora
  célula vazia significa "não contei" e não gera ajuste.
- **Permissões:** se um administrador vira operador (ou muda o nome), isso vale na hora, sem precisar sair e
  entrar de novo.
- **Auditoria:** dois lançamentos gravados no mesmo instante (por exemplo, duas pessoas) podiam fazer a
  verificação de integridade acusar adulteração por engano. Agora eles entram na fila.
- **Estoque:** um local desativado que ainda tem saldo continua aparecendo na tabela.

### 1.8.1 — 06/10/2026
- **Correção:** apertar F5 (recarregar a página) no sistema publicado voltava para a tela de login. Agora você
  continua conectado, na mesma página, pelo tempo escolhido no login (30 dias com "Manter conectado", ou 12
  horas). Depois de clicar em **Sair**, o F5 não entra de novo.

### 1.8.0 — 06/10/2026
- **Mesclar duplicados mais fácil:** agora é uma lista com caixinhas. Você marca os cadastros que são a mesma
  coisa, escolhe qual nome fica e clica em **Mesclar**. Dá para juntar vários de uma vez.
  - Campo **Procurar** para achar os nomes; os itens marcados continuam marcados quando você muda a busca.
  - Clicar numa **sugestão** marca os dois itens na lista.
  - O sistema já sugere manter o cadastro com mais lançamentos (dá para trocar).
  - Botão **Limpar marcações**.

### 1.7.3 — 06/10/2026
- **Correção:** depois de salvar algo (por exemplo, uma mesclagem em *Cadastros → Mesclar duplicados*), a tela
  voltava sozinha para a primeira aba. Agora ela continua na aba em que você estava. Vale para Cadastros,
  Movimentar e Configurações.

### 1.7.2 — 06/10/2026
- **Correção:** a tela *Cadastros → Mesclar duplicados* dava erro (TypeError) quando ficava selecionado um
  cadastro que não existia mais (por exemplo, logo depois de uma mesclagem). Agora essas seleções são
  descartadas sozinhas.
- Cada opção da mesclagem mostra o número do cadastro (#id), para não confundir dois cadastros com o
  mesmo nome.

### 1.7.1 — 05/10/2026
- **Correção:** o sistema dava erro ao abrir quando não havia nenhuma saída no período de consumo
  (janela de avisos / produtos acabando).

### 1.7.0 — 05/10/2026
- **Janela de avisos importantes** ao entrar (uma vez por dia): estoque crítico ou que acabou (com sugestão de
  compra), produtos vencidos ainda em estoque, produtos que vencem em 30 dias e aplicações fora da carência ou
  com reentrada proibida. Pode ser reaberta pelo botão 🔔 no menu.
- **Logo animada na tela de login**: entra girando, flutua com um brilho verde. Quem usa "reduzir movimento"
  no aparelho vê a logo parada.
- **Importação melhorada**, agora em 3 passos (*analisar → conferir → importar*); nada é gravado antes de
  você confirmar:
  - mostra os produtos novos e os já cadastrados, as diferenças de saldo por local, as saídas novas e as
    linhas ignoradas;
  - **reconhece nomes parecidos** (ex.: "XEQUE MATTE" → "XEQUE MATE") e deixa escolher o produto certo.
    O nome fica ligado ao produto para as próximas importações;
  - **"Atualizar sem apagar nada"** ajusta os saldos para a contagem da planilha (ajuste "Contagem de
    inventário", com histórico) e adiciona só as saídas que ainda não existem, sem duplicar;
  - "Substituir tudo" continua disponível. Barra de progresso e registro na auditoria.

### 1.6.0 — 05/10/2026
- **Nova página ⚙️ Configurações**, com quatro partes:
  - **Aparência:** tema Claro / Escuro / Automático. A escolha fica salva no usuário e vale em qualquer aparelho.
  - **Minha conta:** trocar senha e desconectar os aparelhos conectados.
  - **Avisos e estoque mínimo:** os parâmetros saíram da página Avisos (só administrador altera).
  - **Sobre:** versão e histórico de mudanças.
- **Botão 🌙 Modo escuro / ☀️ Modo claro** no menu lateral, que troca o tema com um clique.
- **O login continua ativo ao recarregar a página** (F5). Opção "Manter conectado neste aparelho (30 dias)".
  Sem ela, a sessão dura 12 horas. Sair encerra a sessão. Trocar a senha desconecta os outros aparelhos.

### 1.5.0 — 05/10/2026
- **Modo claro e modo escuro** com as cores da Kitagawa. Cada pessoa escolhe no menu ⋮ (canto superior
  direito) › Settings: claro, escuro ou o tema do computador/celular.
- Tudo legível nos dois temas: textos com cor fixa passaram a seguir o tema, cores das classes nos gráficos
  revisadas (contraste mínimo de 3:1 nos dois fundos) e gráficos com número no padrão brasileiro.

### 1.4.0 — 05/10/2026
- **Relatórios em PDF e Word (.docx)** em todos os lugares que já exportavam Excel: cabeçalho com logo,
  título, data/hora e quem gerou, tabela com linhas alternadas e numeração de páginas.
- **Números no padrão brasileiro** nas tabelas (`2.700`, `1,5`), nos gráficos, no Excel, no PDF e no Word.
  Quantidades com até 3 casas decimais (kg e litros).
- **Moeda em R$** (`R$ 1.234,56`): valor unitário e valor total no histórico e nos relatórios, e total da
  entrada mostrado antes de registrar.
- Correção: travamento `DeadlockDetected` quando o sistema abria em dois lugares ao mesmo tempo
  (Streamlit Cloud + computador). A estrutura do banco agora tem número de versão e só é alterada quando muda.
- Compatível com o Streamlit 1.65: sem avisos de funções antigas (`use_container_width`, `components.html`).

### 1.3.1 — 05/10/2026
- Senha do Supabase com caracteres especiais (`@ # / ? %`) funciona sem precisar trocar.
- Quando a conexão falha, a tela explica o motivo e como resolver: região errada, Direct connection,
  senha incorreta etc. A senha nunca aparece.

### 1.3.0 — 05/10/2026
- **Banco na nuvem (Supabase/PostgreSQL)** e publicação no **Streamlit Cloud** (veja `PUBLICAR.md`).
  Sem configuração, continua usando o banco local (SQLite).
- Proteção RLS em todas as tabelas, e a auditoria é bloqueada contra alteração/exclusão também no PostgreSQL.
- Backup e restauração em arquivo `.zip`, que vale para os dois bancos.
- Script `migrar_para_supabase.py` para levar os dados locais para a nuvem.

### 1.2.0 — 05/10/2026
- Cadastro do produto: classe toxicológica, grupo químico, modo de ação, dose por hectare, carência,
  reentrada, embalagem (bombona, bag...) e as categorias "Atendimento Especial" e unidades g, ml, dose.
- Saída com dados da aplicação (cultura, talhão, área, colheita prevista, hora). Alertas de **fora da
  carência**, **reentrada em andamento** e **dose acima da recomendada**.
- Estoque **crítico** (abaixo de 50% do mínimo) e validade em **30/60/90 dias**.
- **Auditoria inalterável** com verificação de integridade.
- Ajustes de inventário com motivo: perda, avaria, vazamento, amostra grátis, vencido...
- Entrada lançada em número de embalagens.

### 1.1.0 — 05/10/2026
- Tela de login com usuários (administrador/operador), bloqueio após 5 senhas erradas e aviso de Caps Lock.
- Avisos de produto acabando (pelo consumo médio) e estoque mínimo automático de 5% do total que chegou.
- EPIs fora do controle.
- Botões ✏️ Editar e 🗑️ Excluir em todos os cadastros e históricos.

### 1.0.0 — 05/10/2026
- Primeira versão: importação da planilha *Estoque Kitagawa 2026*, estoque por local, saídas para fazendas,
  entradas, transferências, devoluções, ajustes, histórico, validades, relatórios de consumo, cadastros,
  mesclagem de nomes duplicados, exportação para Excel e backup.

## ⛽ Abastecimento — histórico do app separado (até 2026-10-12)

### [12.5.2] — 2026-10-06

#### Corrigido
- **F5 ainda voltava para a tela de login** quando a página demorava a carregar (Dashboard e Registros com muitos dados). O acesso só era guardado no navegador depois de a página terminar de carregar; trocar de aba ou apertar F5 antes disso cancelava a gravação. Agora é guardado logo depois de entrar.

### [12.5.1] — 2026-10-06

#### Corrigido
- **F5 no site publicado voltava para a tela de login** mesmo com "Lembrar neste dispositivo" marcado: no Streamlit Cloud o cookie não chegava ao sistema. Agora o navegador também guarda o acesso no armazenamento local, e a tela de login o usa para entrar direto.

#### Alterado
- **F5 continua na mesma tela** (ex.: Registros) em vez de voltar ao Dashboard. A tela aberta fica no endereço (`?pagina=registros`).
- "Lembrar neste dispositivo" já vem marcado. Desmarque em computador compartilhado.

### [12.5.0] — 2026-10-06

#### Adicionado
- **"Lembrar neste dispositivo (30 dias)"** na tela de login. Marcado, o sistema continua conectado ao apertar F5 ou reabrir o navegador, sem pedir a senha de novo. "Sair" esquece o dispositivo. Trocar a senha ou desativar o usuário desconecta os outros dispositivos lembrados (o dispositivo onde a senha foi trocada continua lembrado).
- O navegador agora oferece **salvar a senha** e preenche usuário e senha na tela de login.

### [12.4.1] — 2026-10-03

#### Removido
- **"Alterar minha senha" na tela de login.** Para trocar a própria senha, entre no sistema e use **Configurações → Minha conta**. Quem esqueceu a senha pede a um administrador para resetá-la.

### [12.4.0] — 2026-10-03

#### Adicionado
- **Aviso "Caps Lock está ativado"** na tela de login, abaixo do campo de senha (e também em "Alterar minha senha"). Aparece enquanto o Caps Lock estiver ligado e o cursor estiver num campo de senha.

### [12.3.1] — 2026-10-03

#### Corrigido
- **Dashboard, Gestão de Frota e Centro de Custos mostravam no máximo 1000 lançamentos.** O Supabase entrega até 1000 linhas por consulta; com períodos longos ("Tudo", "1ano") os mais antigos ficavam de fora dos totais e gráficos sem aviso. Agora os lançamentos são lidos em lotes. Vale também para "Mostrar 2000/10000" em Registros.
- **Consumo (km/L) exagerado** quando algum abastecimento do veículo estava sem horímetro (0): a conta considerava o veículo rodando desde o zero.
- **Veículos → Editar:** ao trocar o veículo escolhido, os campos continuavam com os dados do primeiro (placa, modelo, tipo, status), e salvar podia gravar o modelo errado.
- Veículos → Cadastrar: o ID gerado para drone/máquina passava por cima da placa digitada depois de trocar o tipo.
- **Novo Registro exigia litros até para manutenção** (filtro, pneu, peça); agora litros só é obrigatório para abastecimento.
- Novo Registro recusa datas no futuro e anos antes de 2000 (erros de digitação como 01/02/0025), e a data volta para hoje depois de salvar.
- **Data de "hoje" adiantada à noite:** o servidor roda no horário UTC, então depois das 21h o sistema já considerava o dia seguinte (data padrão do lançamento, filtros de período, mês atual do Dashboard). Agora usa o horário de Brasília.
- PDF com mais de 500 linhas: a linha TOTAL somava só as 500 exibidas; agora soma todas.

#### Alterado
- Os botões PDF/Excel geram o arquivo só no clique (antes eram montados a cada interação na página, deixando as telas lentas com muitos lançamentos).

#### Adicionado
- Testes automáticos em `streamlit/tests/` (importação, consumo, banco, relatórios, backup e todas as telas no modo demonstração). Para rodar, na pasta `streamlit`: `pip install pytest` e `python -m pytest tests`.

### [12.3.0] — 2026-10-03

#### Adicionado
- **Aviso de horímetro menor que o anterior** no Novo Registro e na edição em Registros. Mostra o último horímetro cadastrado do veículo (valor, data, produto e condutor) e **não bloqueia** o salvamento. Compara com o lançamento anterior à data escolhida (funciona para lançamentos com data passada); horímetro 0 (não informado) não gera aviso.
- Abaixo do campo Horímetro, uma linha discreta com o horímetro anterior para referência.

### [12.2.0] — 2026-10-03

#### Corrigido
- **Importação trocava dia e mês** quando a planilha tinha datas de verdade do Excel e o dia era até 12 (01/06/2025 era gravado como 06/01/2025). Isso bagunçava a ordem por data e os totais por mês. A leitura foi corrigida e também aceita datas como número de série do Excel.
- **Para corrigir o que já foi importado:** Importar Planilhas → aba **Corrigir datas antigas** (só administradores). Reenvie as mesmas planilhas; só os lançamentos com data trocada são corrigidos, nada é importado de novo nem apagado, e cada correção fica no Histórico.
- Ordenar por data ao clicar no título da coluna ordenava pelo dia (texto) no Centro de Custos, na Frota ("Último") e no Histórico ("Quando"); agora ordena pela data.
- Excel exportado tinha as datas como texto; agora são datas de verdade (ordenam e filtram certo).
- Lançamentos do mesmo dia aparecem sempre na mesma ordem (o mais novo primeiro).

#### Adicionado
- Condutores: **editar** (renomeia também nos lançamentos) e **excluir** (os lançamentos mantêm o nome).
- Tela Histórico explica como criar a tabela quando ela ainda não existe no banco.

### [12.1.0] — 2026-10-03

#### Adicionado
- **Histórico de alterações** (menu Sistema → Histórico, só administradores): quem criou, editou ou excluiu lançamentos, veículos, condutores e usuários, e quando; importações de planilha e restaurações de backup também aparecem. Filtros por período, usuário, ação e tipo; clique numa linha para ver todos os campos antes e depois; exportação em PDF/Excel.
- Na edição de um lançamento: "Lançado por … em … · última alteração por …".
- **PDF e Excel por veículo** na Gestão de Frota → Por veículo, com resumo (custo, abastecimento, manutenção, litros, preço médio, consumo) e total.
- Modo demonstração (`testar (modo demonstracao).bat`): abre com dados de exemplo, sem banco, senha `demo`.
- Tabela `historico` no `supabase_schema.sql` (rode no Supabase).

#### Alterado
- **Senhas com bcrypt.** As senhas antigas (SHA-256) continuam funcionando e são convertidas para bcrypt automaticamente no primeiro login de cada usuário — ninguém precisa trocar a senha.
- Litros com 2 casas decimais em todas as telas, tabelas e relatórios; preço por litro com 3 casas; horímetro mostra a casa decimal quando existe.
- PDFs e Excel com as cores da marca e fundo claro (o Excel tinha linhas pretas).

#### Corrigido
- O login guardava o hash da senha na sessão do navegador.
- Totais e tabelas arredondavam litros (50,25 L aparecia como 50,3 L ou 50 L).

### [12.0.0] — 2026-10-03

Versão anterior: v11 (2026.8).

#### Adicionado
- **Identidade visual Kitagawa:** novos temas "Kitagawa" (escuro, padrão) e "Kitagawa Claro" com as cores da logo (verde-limão e grafite), fontes Inter e Montserrat, logo na aba do navegador.
- Ícones de traço (Material Symbols) no lugar dos emojis em menus, botões, abas, títulos e cartões.
- Nova tela de login com fundo em degradê da marca e versão no rodapé.
- **Backup** em Configurações (somente administradores): baixar backup completo (.zip), exportar todas as tabelas para Excel e restaurar um backup (mescla, sem apagar nada; usuários/senhas só se marcado).
- Versão do sistema visível no login, no menu lateral, nas Configurações e no rodapé dos PDFs (`streamlit/versao.py`).
- Botão **☀️ Tema claro / 🌙 Tema escuro** na tela de login e no menu lateral. O tema escolhido no login vira a preferência do usuário.
- Configurações em abas: **Aparência**, **Minha conta** (trocar a própria senha) e **Usuários** (só administradores: criar usuário, definir senha, mudar perfil, ativar/desativar).
- Gestão de Frota com indicadores no topo e abas **Resumo** (tabela ordenável com participação no custo), **Gráficos** (custo por veículo e custo × litros por mês) e **Por veículo**.
- Registros: indicadores de total, filtro por categoria, escolha de quantas linhas mostrar, e edição/exclusão clicando na linha da tabela (a exclusão pede confirmação).
- PDFs com linha de **TOTAL** para valores e litros.
- Tabela `preferencias_usuario` no `supabase_schema.sql` (necessária para salvar o tema de cada usuário).

#### Alterado
- Bibliotecas atualizadas: Streamlit 1.35 → 1.65, Supabase 2.4 → 2.32, pandas 2.2 → 3.0, Plotly 5 → 7, ReportLab 4 → 5, openpyxl 3.1.5.
- Barra do Streamlit ("Deploy", menu, faixa colorida) escondida.
- Valores em dinheiro no formato **R$ 1.234,56** nos PDFs, no Excel (formato de moeda na célula), no Dashboard, na Frota e nos Registros.
- PDFs com fundo claro, próprios para impressão; o título do relatório estava quase invisível.
- Dashboard com cartões de indicadores, gráfico de rosca por categoria e gráficos com valores em R$ no formato brasileiro.
- Volume e preço médio por litro agora consideram só abastecimentos (antes a manutenção entrava na conta do preço por litro).
- km/L calculado igual no Dashboard e na Frota, sem contar os litros do primeiro abastecimento.
- Menu lateral destaca a página atual, mostra o usuário logado e ganhou o grupo "Lançamentos".
- `iniciar programa.bat` roda o sistema só neste computador (`http://localhost:8501`).

#### Corrigido
- Campos de texto vazios do banco (ex.: veículo sem modelo) apareciam como "nan" e travavam a Gestão de Frota com o pandas 3.
- Ambientes antigos ficavam com `websockets` 12, incompatível com o Supabase novo (agora fixado em 15.0.1).
- **Legibilidade:** textos secundários (legendas, subtítulos, rótulos dos cartões) estavam apagados demais nos 4 temas escuros; as cores foram ajustadas e todos os temas passam no padrão de contraste WCAG.
- Botões principais com letra branca sobre verde/âmbar claro (Dark Emerald e Dark Amber) eram difíceis de ler; agora usam letra escura.
- Tabelas continuavam com fundo preto nos temas claros.
- Tabelas mostravam valores no formato americano (R$ 2290.30); agora R$ 2.290,30, 370,0 L, 59.000.
- Nomes dos temas na pré-visualização das Configurações ficavam invisíveis.
- Importação travava quando uma linha da planilha tinha a data vazia.
- Se o banco cair, as páginas mostram "Sem conexão com o banco de dados" em vez da tela de erro do Python.
- **Segurança:** a tela de login permitia trocar a senha de qualquer usuário deixando a senha atual em branco.
- **Segurança:** operadores conseguiam criar administradores e resetar senhas em Configurações.
- O tema salvo do usuário nunca era carregado depois do login.
- Temas claros deixavam o texto claro sobre fundo claro.
- Gestão de Frota travava quando o período não tinha registros.
- Editar um registro trocava o produto para "DIESEL S10" sem avisar.
- Comparação "vs mês anterior" do Dashboard somava o mesmo mês de todos os anos.
- Os atalhos de período (7d, 30d, 1 ano...) voltavam ao padrão na próxima interação.
- Mensagem "Registro salvo!" do lançamento manual sumia antes de aparecer.
- Alterar a placa de um veículo para uma placa já existente movia os registros mesmo com o erro.
- Importação de planilhas gravava "NAN" em placa/condutor quando a célula estava vazia.
- Opção `ui.hideSidebarNav` descontinuada no `config.toml` (trocada por `client.showSidebarNavigation`).
