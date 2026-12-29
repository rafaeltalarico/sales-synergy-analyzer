# Plano técnico: piloto LuminAI no WhatsApp

Branch de origem: `feature/mock-to-production` · Branch do piloto: `feature/whatsapp-piloto`

## 1. Objetivo e escopo

O gestor recebe as informações no WhatsApp, sem precisar abrir a aplicação. Foco em três temas:

1. **Prever rupturas:** produtos que vão acabar antes da próxima reposição.
2. **Falhas no abastecimento:** fornecedores com atraso ou entrega parcial.
3. **Comportamento de compra:** o que os clientes compram junto (cross-sell) e variações de giro.

Formato (conforme o vídeo de referência):

- **Alerta diário às 7h**, enviado pelo LuminAI.
- **Perguntas livres** do gestor, respondidas na mesma conversa (ex.: "Quem compra Café Pilão leva o quê junto?").

Piloto com o banco mock, um mercado e de 1 a 5 números autorizados.

**Fora do escopo:** mudanças no frontend web, vários clientes (multi-tenant), cobrança.

## 2. Arquitetura

```
ALERTA DIÁRIO
Agendador (7h) ──> POST /whatsapp/alerta-diario ──> motor de alertas (SQL)
                                                    └─> formata mensagem ──> Meta Cloud API ──> WhatsApp do gestor

PERGUNTA LIVRE
Gestor ──> Meta ──> POST /whatsapp/webhook ──> valida assinatura e número autorizado
                                              └─> histórico da conversa ──> IA (mesmas tools do /analytics)
                                                                          └─> resposta ──> Meta ──> gestor
```

O piloto **reaproveita o backend atual** (FastAPI no Render, Postgres, Claude com tool use). O código novo fica em módulos separados para não aumentar o `main.py`:

| Arquivo | Responsabilidade |
|---|---|
| `backend/ia.py` | Loop de tool use **extraído** do `POST /analytics`, como função `responder(pergunta, historico)`. O `/analytics` e o WhatsApp passam a usar a mesma função, o que remove código, em vez de duplicá-lo. |
| `backend/whatsapp/client.py` | Envio de mensagens (texto livre e template) pela Graph API da Meta. |
| `backend/whatsapp/webhook.py` | Router FastAPI. `GET` faz a verificação do webhook. `POST` recebe as mensagens, valida o `X-Hub-Signature-256`, responde 200 rápido e ignora mensagens repetidas (pelo id). |
| `backend/whatsapp/alertas.py` | Cálculos determinísticos dos alertas (seção 4). Não usam IA. |
| `backend/whatsapp/mensagens.py` | Formatação das mensagens no padrão do vídeo. |
| `backend/whatsapp/conversa.py` | Histórico por telefone, para que a IA entenda o contexto ("e o açúcar?"). |

`main.py` passa a ter apenas `app.include_router(...)`.

## 3. Mudanças no banco (mock)

Tabelas novas da **etapa 1** (`backend/sql/piloto_whatsapp/001_tabelas.sql`):

| Tabela | Campos principais | Para quê |
|---|---|---|
| `fornecedor` | id_fornecedor, nome, prazo_entrega_dias (combinado) | Abastecimento |
| `pedido_compra` | id_pedido, id_fornecedor, data_pedido, data_prevista, data_recebida, status | Atrasos |
| `itens_pedido` | id_pedido, id_produto, qtd_pedida, qtd_recebida | Entregas parciais |
| `produto_parametro` | id_produto, id_fornecedor, estoque_seguranca_dias | Regra de ruptura |

Ficam para a **etapa 4**, quando forem usadas: `whatsapp_destinatario` (telefone, nome, ativo), para que só números autorizados recebam e perguntem, e `whatsapp_mensagem` (histórico da conversa).

Fornecedores e parâmetros (`002_carga_mock.sql`): 3 fornecedores fictícios (um pontual, um que atrasa e um com entregas parciais). Os produtos do fornecedor que atrasa têm 7 dias de estoque de segurança; os demais, 3.

**Volume realista (`backend/scripts/mock_realista.py`).** O mock original vende menos de 1 unidade por dia por produto, o que deixava os alertas artificiais (ex.: giro de +400% por passar de 1 para 5 unidades). O gerador simula 12 meses de operação:
- **Volume:** multiplica as vendas (cerca de 24 vezes), até o produto mais vendido chegar a 20 un/dia. Fica em torno de 60 cupons por dia.
- **Fiel ao mock:** cada cupom novo copia um cupom do mock (mesmos produtos juntos e preços), sem CPF, porque no banco cada CPF só pode ter uma compra. A proporção entre produtos e entre dias da semana também é a do mock, o que preserva o cross-sell.
- **Abastecimento:** pedidos semanais aos fornecedores, com cada entrega virando um lote em estoque. As vendas consomem primeiro o que vence antes; sem estoque, a venda é perdida.
- **Cenário da demonstração:** procura maior de Kit Kat na última semana; última entrega parcial de Kit Kat, Café Pilão e Café em Cápsulas; último pedido do Atacado Beta 3 dias atrasado.
- **Reexecução:** as linhas geradas usam ids a partir de 1.000.000 e são recriadas a cada execução, sempre com o mesmo resultado. As linhas originais do mock não mudam.

Para aplicar tudo, rodar `python -m backend.scripts.aplicar_piloto` na raiz, com o `.env` do backend. Ao final, o script mostra o alerta diário que seria enviado.

**Etapa 2 (implementada):**
- `backend/whatsapp/alertas.py`: ruptura, pedidos atrasados, entregas parciais, validade e giro. Os limites (janela de venda, folga de ruptura, dias de validade, variação e volume mínimo de giro) são constantes no topo do arquivo.
- `001_tabelas.sql` cria índices em `itens_compra (lote, id_compra)` e `compra (data_compra)`. Sem eles, as telas de estoque passavam de 10 segundos com o volume realista.
- `backend/whatsapp/mensagens.py`: monta o texto, com um balão por bloco.
- `GET /whatsapp/preview?nome=...`: mostra o alerta como texto, sem enviar nada.
- A conexão com o banco foi unificada em `backend/db.py`, usada pelo backend e pelos scripts.

## 4. Regras dos alertas

### 4.1 Ruptura
- `venda_media_dia` = unidades vendidas nos últimos 28 dias ÷ 28 (dias **corridos**).
- `cobertura_dias` = estoque atual ÷ venda_media_dia.
- `dias_ate_reposicao`:
  - com pedido em aberto: dias até a data prevista + atraso médio do fornecedor;
  - sem pedido: prazo real médio do fornecedor, ou seja, o prazo se o pedido fosse feito hoje.
- Gera alerta quando `cobertura_dias < dias_ate_reposicao + 1 dia de folga`. O estoque de segurança é usado na hora de calcular o pedido, e não no alerta.
- Mensagem: estoque, venda média e "Inclua no próximo pedido". Se houver pedido em aberto para o produto, informar a data prevista.

### 4.2 Giro e idade do estoque
- **Aceleração:** venda da semana atual contra a semana anterior ≥ +30%, com pelo menos 20 un na semana → "reforce a gôndola e o pedido".
- **Idade crítica:** lote com validade próxima ou muitos dias em estoque com pouca venda → "faça uma ação". Exemplo do vídeo: "55 dias em estoque · 3 un vendidas".

### 4.3 Falhas no abastecimento (novo)
- Pedido em aberto com `data_prevista` vencida → atraso em dias.
- Entrega parcial: `qtd_recebida < qtd_pedida` (fill rate do fornecedor).
- Prazo real médio por fornecedor (`data_recebida - data_pedido`).
- O alerta é prioritário quando o atraso afeta um produto com cobertura baixa (cruzamento com 4.1).

### 4.4 Comportamento de compra
- **Cross-sell sob demanda:** já existe (`produtos_relacionados` / `get_related_products`). A IA responde no WhatsApp.
- **Opcional no piloto:** destaque semanal com 1 ou 2 pares de produtos fortes.
- `compra.data_compra` só tem data, sem hora, então a análise de horário de pico não é possível com o mock atual.
- **LGPD:** o CPF nunca vai para mensagens. Somente dados agregados.

## 5. WhatsApp: configuração na Meta (passo a passo)

Usaremos a **API oficial (WhatsApp Cloud API)**. Soluções não oficiais, via WhatsApp Web, correm risco de bloqueio do número.

1. Acessar **business.facebook.com** e usar ou criar a conta empresarial do LuminAI.
2. Acessar **developers.facebook.com**, em *Meus apps* → *Criar app* → tipo **Empresa**. Dentro do app, adicionar o produto **WhatsApp**.
3. Na tela *WhatsApp → Configuração da API*, a Meta fornece um **número de teste** gratuito. Na mesma tela, cadastrar os números que vão receber mensagens no piloto; cada número confirma com um código.
4. Gerar o **token de acesso**. O temporário dura 24h e serve para o primeiro teste. Para o piloto, criar um *usuário do sistema* no Business Manager com token permanente.
5. Em *WhatsApp → Configuração → Webhook*:
   - URL: `https://<backend>.onrender.com/whatsapp/webhook`
   - Token de verificação: o mesmo valor que estiver no Render
   - Assinar o campo **messages**
6. Criar um **modelo de mensagem** (categoria *Utilidade*) para o alerta das 7h e enviar para aprovação.
   - Regra da Meta: mensagem iniciada pela empresa fora da janela de 24h exige um modelo aprovado.
   - Estratégia proposta: o modelo é curto ("Bom dia, {{1}}! Seus alertas de hoje estão prontos") e tem um botão "Ver alertas". Quando o gestor toca no botão, a janela de 24h se abre e os alertas completos seguem como texto livre. Isso evita que a lista variável dependa de um modelo engessado.
7. No Render (serviço do backend → *Environment*), adicionar as variáveis:
   - `WHATSAPP_TOKEN`
   - `WHATSAPP_PHONE_NUMBER_ID`
   - `WHATSAPP_VERIFY_TOKEN`
   - `WHATSAPP_APP_SECRET`
   - `CRON_SECRET`

**Custo:** a Meta cobra por mensagem de modelo, conforme a categoria. Consultar a tabela vigente antes de sair do número de teste.

## 6. Agendamento das 7h

- Fortaleza é UTC-3, sem horário de verão, então 7h local = **10:00 UTC** (`0 10 * * *`).
- **Opção A:** *Cron Job* do Render chamando `POST /whatsapp/alerta-diario` com o cabeçalho `CRON_SECRET`. Verificar o preço no plano do Render.
- **Opção B:** GitHub Actions agendado. É gratuito, mas pode atrasar alguns minutos.
- **Atenção:** no plano gratuito do Render o serviço hiberna. A primeira mensagem depois de um período parado pode demorar ou falhar. Para o piloto com o gestor, recomenda-se uma instância que não hiberne.

## 7. Segurança

- Validar a assinatura de toda requisição do webhook (`WHATSAPP_APP_SECRET`).
- Responder somente a números em `whatsapp_destinatario`.
- Proteger o endpoint do alerta com `CRON_SECRET`.
- Não registrar CPF nem conteúdo sensível nos logs.
- Credenciais apenas em variáveis de ambiente.

## 8. Correções prévias no código atual

Encontradas na leitura da branch. Afetam diretamente a qualidade dos alertas:

1. **`/stock/classification`, venda média:**
   - Hoje divide o total vendido pelos *dias com venda*, e não pelos dias corridos. Isso superestima a demanda.
   - A divisão é entre inteiros (`total_vendido / dias_com_venda`), então em itens de giro lento a média vira 0 e a regra é ignorada.
   - Correção: usar dias corridos e converter para `numeric`.
2. **`/stock/classification`, rótulo IDADE CRÍTICA:** hoje mistura *cobertura < 15 dias* (que na verdade é risco de **ruptura**) com validade próxima. Os dois casos devem ser separados.
3. **`/api/markup/product/<int:product_id>`:** usa sintaxe do Flask.
   - No FastAPI a rota correta é `{product_id}`.
   - O `return ({...}), 500` da linha anterior também é do Flask e devolve status 200.
4. **A confirmar:** a lógica atual considera que cada linha de `itens_compra` corresponde a 1 unidade vendida (`COUNT(*)` / `SUM(1)`).

## 9. Etapas

| # | Etapa | Pronto quando |
|---|---|---|
| 1 | Tabelas novas e carga de dados do mock | As consultas de ruptura e abastecimento retornam casos esperados |
| 2 | Motor de alertas e formatação + endpoint `GET /whatsapp/preview` | O texto do alerta diário sai igual ao do vídeo, sem WhatsApp |
| 3 | Configuração da Meta (seção 5) e envio de teste | Mensagem chega no celular do piloto |
| 4 | `backend/ia.py` + webhook + histórico | O gestor pergunta no WhatsApp e recebe a resposta com dados |
| 5 | Agendamento das 7h e acompanhamento do piloto | Alerta chega todo dia às 7h |

**Métricas do piloto:** alertas enviados, perguntas respondidas, tempo de resposta e ações relatadas pelo gestor.

## 10. Decisões pendentes

- [ ] Prazo de reposição padrão e estoque de segurança (em dias), geral ou por fornecedor.
- [ ] Limites do alerta de giro (%) e da idade crítica (dias de validade / dias em estoque).
- [ ] Números e nomes de quem participa do piloto.
- [x] Conta Meta Business: número brasileiro próprio do LuminAI (o número de teste +1 555 é bloqueado para celulares +55, erro 130497) e token permanente de usuário do sistema.
- [ ] Agendamento: Render Cron Job ou GitHub Actions. Plano do Render que será usado.
- [ ] Confirmar que 1 linha de `itens_compra` = 1 unidade.

## 11. Cliente piloto: cross-sell diário com dados do E-Connect

Primeiro cliente real. Em vez do banco mock, os dados vêm da API do sistema E-Connect do cliente.

- `backend/econnect/client.py`: login (`/api/Login/login`) e itens de venda (`/api/Vendas/ItensVendas`, até 1 mês por consulta). Variáveis no `.env`: `ECONNECT_USUARIO`, `ECONNECT_SENHA` (e `ECONNECT_EMPRESA_ID` só se o usuário tiver mais de uma empresa; senão vem do login).
- `backend/econnect/crosssell.py`: agrupa os itens pela chave da NF-e (1 cupom) e conta os pares de produtos. Top 3 do período, com pelo menos 3 cupons por par e sem pares do mesmo subgrupo (o mesmo pão em duas tabelas de preço aparecia como par).
- `backend/whatsapp/modelo_crosssell.py`: modelo de mensagem (template) `luminai_crosssell_tickets` (substituiu o `luminai_crosssell_diario`), com hoje, últimos 7 dias e mês atual. Fora da janela de 24h a Meta só entrega por modelo aprovado, e os campos do modelo não aceitam quebra de linha: cada par vai num campo; período com menos de 3 pares recebe "—".
- `backend/scripts/criar_modelo_crosssell.py`: envia o modelo para aprovação (uma vez; precisa de `WHATSAPP_WABA_ID`).
- `backend/scripts/enviar_crosssell.py`: consulta o E-Connect e envia o modelo. Sem telefone, só mostra a mensagem. Ao enviar, não imprime dados de venda (o repositório é público e os logs do agendamento também).

Validado em 28/12/2026 contra a exportação do próprio E-Connect (01/12 a 28/12): mesma contagem de cupons (diferença de 1 venda feita entre as duas consultas) e mesmos pares, contagens e percentuais.

**Pendências:**
- [x] Modelo aprovado na Meta, mas reclassificado como **marketing** (custa mais e a entrega não é garantida). Pedir revisão até 27/02/2027 ou tentar um texto mais "relatório".
- [x] Agendamento diário às 20h: Cron Job `luminai-crosssell-20h` no Render (schedule `0 23 * * *` em UTC; branch `feature/whatsapp-piloto`; build `pip install python-dotenv==1.0.0`; comando `python -m backend.scripts.enviar_crosssell $CROSSSELL_TELEFONE`; variáveis `CROSSSELL_TELEFONE`, `WHATSAPP_TOKEN`, `WHATSAPP_PHONE_NUMBER_ID`, `ECONNECT_USUARIO`, `ECONNECT_SENHA`, `TZ=America/Fortaleza`). O GitHub Actions foi descartado: atrasou o disparo em mais de 5h.
- [ ] O número do LuminAI se desconectou sozinho uma vez (28/12, causa desconhecida) e foi recadastrado com IDs novos.
