-- Piloto WhatsApp · Etapa 1: carga de abastecimento do MOCK.
-- Datas relativas à última venda registrada (MAX(compra.data_compra)), como na página BI.
-- Recria apenas as tabelas do piloto; produto, compra, itens_compra e estoque não são alterados.
-- Valores fictícios (prazos, atrasos, segurança): ajustar quando houver os parâmetros reais.

SELECT setseed(0.42);  -- mesmos números a cada execução

TRUNCATE itens_pedido, pedido_compra, produto_parametro, fornecedor RESTART IDENTITY CASCADE;

-- Três perfis para os alertas aparecerem: pontual, atrasa e entrega parcial.
INSERT INTO fornecedor (id_fornecedor, nome, prazo_entrega_dias) VALUES
    (1, 'Distribuidora Alfa', 3),  -- pontual
    (2, 'Atacado Beta',       5),  -- atrasa até 4 dias
    (3, 'Indústria Gama',     7);  -- entrega parcial em metade dos pedidos
SELECT setval('fornecedor_id_fornecedor_seq', 3);

INSERT INTO produto_parametro (id_produto, id_fornecedor, estoque_seguranca_dias)
SELECT id_produto, (id_produto % 3) + 1, 3
FROM produto;

-- Pedidos recebidos: um por fornecedor a cada 14 dias, nas últimas 18 semanas.
INSERT INTO pedido_compra (id_fornecedor, data_pedido, data_prevista, data_recebida, status)
SELECT f.id_fornecedor,
       x.data_pedido,
       x.data_pedido + f.prazo_entrega_dias,
       x.data_pedido + f.prazo_entrega_dias
           + CASE WHEN f.id_fornecedor = 2 THEN floor(random() * 5)::int ELSE 0 END,
       'recebido'
FROM fornecedor f
CROSS JOIN generate_series(0, 8) AS k
CROSS JOIN LATERAL (
    SELECT (SELECT MAX(data_compra) FROM compra)::date - 126 + 14 * k + (f.id_fornecedor - 1) AS data_pedido
) x
ORDER BY f.id_fornecedor, k;

-- Pedidos em aberto: Beta com 3 dias de atraso; Alfa ainda dentro do prazo.
INSERT INTO pedido_compra (id_fornecedor, data_pedido, data_prevista, status)
SELECT id_fornecedor, ref - dias_atras, ref - dias_atras + prazo_entrega_dias, 'aberto'
FROM fornecedor
CROSS JOIN (SELECT MAX(data_compra)::date AS ref FROM compra) r
JOIN (VALUES (1, 1), (2, 8)) AS a (id, dias_atras) ON a.id = fornecedor.id_fornecedor;

-- Itens: cada pedido leva os produtos do fornecedor, com ~14 dias de venda média.
WITH ref AS (SELECT MAX(data_compra)::date AS d FROM compra),
media AS (
    SELECT i.id_produto, COUNT(*) / 90.0 AS por_dia
    FROM itens_compra i
    JOIN compra c ON c.id_compra = i.id_compra, ref
    WHERE c.data_compra > ref.d - 90 AND c.data_compra <= ref.d
    GROUP BY i.id_produto
)
INSERT INTO itens_pedido (id_pedido, id_produto, qtd_pedida, qtd_recebida)
SELECT pc.id_pedido,
       pp.id_produto,
       q.qtd,
       CASE
           WHEN pc.status <> 'recebido' THEN NULL
           WHEN pc.id_fornecedor = 3 AND random() < 0.5 THEN round(q.qtd * (0.7 + random() * 0.2))::int
           ELSE q.qtd
       END
FROM pedido_compra pc
JOIN produto_parametro pp ON pp.id_fornecedor = pc.id_fornecedor
LEFT JOIN media m ON m.id_produto = pp.id_produto
CROSS JOIN LATERAL (SELECT GREATEST(6, ceil(COALESCE(m.por_dia, 0) * 14))::int AS qtd) q
ORDER BY pc.id_pedido, pp.id_produto;
