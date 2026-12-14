-- Piloto WhatsApp: fornecedores e parâmetros do MOCK.
-- Pedidos, lotes e vendas com volume realista são gerados em backend/scripts/mock_realista.py.
-- Valores fictícios (prazos, segurança): ajustar quando houver os parâmetros reais.

TRUNCATE itens_pedido, pedido_compra, produto_parametro, fornecedor RESTART IDENTITY CASCADE;

-- Três perfis para os alertas aparecerem: pontual, atrasa e entrega parcial.
INSERT INTO fornecedor (id_fornecedor, nome, prazo_entrega_dias) VALUES
    (1, 'Distribuidora Alfa', 3),  -- pontual
    (2, 'Atacado Beta',       5),  -- atrasa até 4 dias
    (3, 'Indústria Gama',     7);  -- entrega parcial em metade dos pedidos
SELECT setval('fornecedor_id_fornecedor_seq', 3);

-- Segurança maior para quem compra do fornecedor que atrasa.
INSERT INTO produto_parametro (id_produto, id_fornecedor, estoque_seguranca_dias)
SELECT id_produto, (id_produto % 3) + 1, CASE (id_produto % 3) + 1 WHEN 2 THEN 7 ELSE 3 END
FROM produto;
