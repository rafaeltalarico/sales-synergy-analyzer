-- Piloto WhatsApp · Etapa 1: ajuste do MOCK para o alerta de ruptura aparecer.
-- Remove entradas de lotes que nunca tiveram venda (passam a ser "pedido que ainda não chegou")
-- e reduz um lote por produto. Afeta só 3 produtos. Idempotente: rodar de novo não muda nada.

-- Café em Cápsulas Nescafé Dolce Gusto (id 13): fica com 6 un (lote C1Z4B9)
DELETE FROM estoque WHERE id_estoque IN (218, 198) AND lote IN ('E5S2V6', 'U8F2J6');

-- Chocolate Kit Kat 41,5g (id 20): fica com 4 un
DELETE FROM estoque WHERE id_estoque = 65 AND lote = 'F2J9U1';
UPDATE estoque SET quantidade = 17 WHERE id_estoque = 205 AND lote = 'J9U7F1';  -- era 22 (13 vendidas)

-- Café Pilão Tradicional 250g (id 8): fica com 4 un
DELETE FROM estoque WHERE id_estoque = 193 AND lote = 'X7R4K9';
UPDATE estoque SET quantidade = 4 WHERE id_estoque = 53 AND lote = 'K2R9X3';     -- era 18 (nenhuma vendida)
