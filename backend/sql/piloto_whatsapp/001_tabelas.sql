-- Piloto WhatsApp · Etapa 1: tabelas de abastecimento.
-- Idempotente: pode ser executado mais de uma vez sem erro.

CREATE TABLE IF NOT EXISTS fornecedor (
    id_fornecedor      SERIAL PRIMARY KEY,
    nome               VARCHAR(120) NOT NULL,
    prazo_entrega_dias INTEGER      NOT NULL CHECK (prazo_entrega_dias > 0)  -- prazo combinado
);

-- Fornecedor de cada produto e margem de segurança usada no alerta de ruptura.
CREATE TABLE IF NOT EXISTS produto_parametro (
    id_produto             INTEGER PRIMARY KEY REFERENCES produto (id_produto),
    id_fornecedor          INTEGER NOT NULL REFERENCES fornecedor (id_fornecedor),
    estoque_seguranca_dias INTEGER NOT NULL DEFAULT 3 CHECK (estoque_seguranca_dias >= 0)
);

CREATE TABLE IF NOT EXISTS pedido_compra (
    id_pedido     SERIAL PRIMARY KEY,
    id_fornecedor INTEGER     NOT NULL REFERENCES fornecedor (id_fornecedor),
    data_pedido   DATE        NOT NULL,
    data_prevista DATE        NOT NULL,
    data_recebida DATE,
    status        VARCHAR(20) NOT NULL DEFAULT 'aberto'
                  CHECK (status IN ('aberto', 'recebido', 'cancelado')),
    CHECK (data_prevista >= data_pedido),
    CHECK ((status = 'recebido') = (data_recebida IS NOT NULL))
);
CREATE INDEX IF NOT EXISTS idx_pedido_compra_status ON pedido_compra (status, data_prevista);

CREATE TABLE IF NOT EXISTS itens_pedido (
    id_pedido    INTEGER NOT NULL REFERENCES pedido_compra (id_pedido) ON DELETE CASCADE,
    id_produto   INTEGER NOT NULL REFERENCES produto (id_produto),
    qtd_pedida   INTEGER NOT NULL CHECK (qtd_pedida > 0),
    qtd_recebida INTEGER CHECK (qtd_recebida >= 0),
    PRIMARY KEY (id_pedido, id_produto)
);

-- Com o volume realista, as consultas de estoque contam as vendas por lote o tempo todo.
CREATE INDEX IF NOT EXISTS idx_itens_compra_lote ON itens_compra (lote);
CREATE INDEX IF NOT EXISTS idx_itens_compra_compra ON itens_compra (id_compra);
CREATE INDEX IF NOT EXISTS idx_compra_data ON compra (data_compra);
