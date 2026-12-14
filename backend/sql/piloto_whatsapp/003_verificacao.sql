-- Piloto WhatsApp · Etapa 1: consultas de verificação (base dos alertas da etapa 2).
-- Cada consulta começa com o marcador @consulta, lido por backend/scripts/aplicar_piloto.py.

-- @consulta: Produtos em risco de ruptura
WITH ref AS (SELECT MAX(data_compra)::date AS d FROM compra),
vendidos_lote AS (
    SELECT lote, COUNT(*) AS qtd FROM itens_compra GROUP BY lote
),
estoque_atual AS (
    SELECT e.id_produto, SUM(e.quantidade - COALESCE(v.qtd, 0)) AS qtd
    FROM estoque e
    LEFT JOIN vendidos_lote v ON v.lote = e.lote
    WHERE e.quantidade - COALESCE(v.qtd, 0) > 0
    GROUP BY e.id_produto
),
venda AS (  -- média por dia corrido nos últimos 28 dias
    SELECT i.id_produto, COUNT(*) / 28.0 AS por_dia
    FROM itens_compra i
    JOIN compra c ON c.id_compra = i.id_compra, ref
    WHERE c.data_compra > ref.d - 28 AND c.data_compra <= ref.d
    GROUP BY i.id_produto
),
prazo_real AS (
    SELECT id_fornecedor, AVG(data_recebida - data_pedido) AS dias
    FROM pedido_compra
    WHERE status = 'recebido'
    GROUP BY id_fornecedor
)
SELECT p.nome_produto                                         AS produto,
       COALESCE(ea.qtd, 0)                                    AS estoque_un,
       round(v.por_dia, 1)                                    AS venda_media_dia,
       round(COALESCE(ea.qtd, 0) / v.por_dia, 1)              AS cobertura_dias,
       round(COALESCE(pr.dias, f.prazo_entrega_dias)
             + pp.estoque_seguranca_dias, 1)                  AS limite_dias,
       f.nome                                                 AS fornecedor
FROM venda v
JOIN produto p            ON p.id_produto = v.id_produto
JOIN produto_parametro pp ON pp.id_produto = v.id_produto
JOIN fornecedor f         ON f.id_fornecedor = pp.id_fornecedor
LEFT JOIN estoque_atual ea ON ea.id_produto = v.id_produto
LEFT JOIN prazo_real pr    ON pr.id_fornecedor = f.id_fornecedor
WHERE COALESCE(ea.qtd, 0) / v.por_dia
      < COALESCE(pr.dias, f.prazo_entrega_dias) + pp.estoque_seguranca_dias
ORDER BY cobertura_dias;

-- @consulta: Pedidos em aberto com atraso
WITH ref AS (SELECT MAX(data_compra)::date AS d FROM compra)
SELECT pc.id_pedido,
       f.nome             AS fornecedor,
       pc.data_prevista,
       ref.d - pc.data_prevista AS dias_atraso,
       string_agg(p.nome_produto, ', ' ORDER BY p.nome_produto) AS produtos
FROM pedido_compra pc
JOIN fornecedor f   ON f.id_fornecedor = pc.id_fornecedor
JOIN itens_pedido i ON i.id_pedido = pc.id_pedido
JOIN produto p      ON p.id_produto = i.id_produto, ref
WHERE pc.status = 'aberto' AND pc.data_prevista < ref.d
GROUP BY pc.id_pedido, f.nome, pc.data_prevista, ref.d
ORDER BY dias_atraso DESC;

-- @consulta: Desempenho dos fornecedores (últimos 90 dias)
WITH ref AS (SELECT MAX(data_compra)::date AS d FROM compra)
SELECT f.nome                                                         AS fornecedor,
       f.prazo_entrega_dias                                           AS prazo_combinado,
       round(AVG(pc.data_recebida - pc.data_pedido), 1)               AS prazo_real_medio,
       round(100.0 * AVG((pc.data_recebida > pc.data_prevista)::int)) AS pct_pedidos_atrasados,
       round(100.0 * SUM(i.qtd_recebida) / SUM(i.qtd_pedida))         AS pct_qtd_entregue
FROM pedido_compra pc
JOIN fornecedor f   ON f.id_fornecedor = pc.id_fornecedor
JOIN itens_pedido i ON i.id_pedido = pc.id_pedido, ref
WHERE pc.status = 'recebido' AND pc.data_pedido > ref.d - 90
GROUP BY f.id_fornecedor, f.nome, f.prazo_entrega_dias
ORDER BY f.id_fornecedor;
