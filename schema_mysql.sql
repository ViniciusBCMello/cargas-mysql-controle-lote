-- Gerado por: python -m cargas.esquema > schema_mysql.sql
CREATE TABLE absenteismo_mensal (
	competencia VARCHAR(6) NOT NULL, 
	centro_custo VARCHAR(30) NOT NULL, 
	horas_perdidas_seg BIGINT NOT NULL, 
	horas_escaladas_seg BIGINT NOT NULL, 
	horas_just_seg BIGINT NOT NULL, 
	horas_injust_seg BIGINT NOT NULL, 
	dias INTEGER NOT NULL, 
	arquivo_origem VARCHAR(120), 
	id_unidade INTEGER, 
	id_lote BIGINT NOT NULL, 
	PRIMARY KEY (competencia, centro_custo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE fonte_carga (
	id_fonte INTEGER NOT NULL, 
	codigo VARCHAR(40) NOT NULL, 
	sistema VARCHAR(20) NOT NULL, 
	objeto_origem VARCHAR(200) NOT NULL, 
	granularidade VARCHAR(10) NOT NULL, 
	ativa BOOL NOT NULL DEFAULT '1', 
	PRIMARY KEY (id_fonte), 
	UNIQUE (codigo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE producao_diaria (
	data DATE NOT NULL, 
	centro_custo VARCHAR(30) NOT NULL, 
	id_unidade INTEGER, 
	chamadas INTEGER NOT NULL, 
	tempo_falado_seg INTEGER NOT NULL, 
	id_lote BIGINT NOT NULL, 
	PRIMARY KEY (data, centro_custo), 
	CONSTRAINT uq_producao_data_cc UNIQUE (data, centro_custo)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE turnover (
	id BIGINT NOT NULL AUTO_INCREMENT, 
	data_demissao DATE NOT NULL, 
	matricula INTEGER NOT NULL, 
	nome VARCHAR(50), 
	justa_causa VARCHAR(50), 
	centro_custo VARCHAR(50), 
	id_lote BIGINT NOT NULL, 
	PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_turnover_data ON turnover (data_demissao);

CREATE TABLE lote_carga (
	id_lote BIGINT NOT NULL AUTO_INCREMENT, 
	id_fonte INTEGER NOT NULL, 
	competencia VARCHAR(6), 
	tentativa INTEGER NOT NULL DEFAULT '1', 
	iniciado_em DATETIME NOT NULL DEFAULT (now()), 
	finalizado_em DATETIME, 
	total_recebido BIGINT, 
	total_aceito BIGINT, 
	total_rejeitado BIGINT, 
	total_duplicado BIGINT, 
	situacao VARCHAR(12) NOT NULL DEFAULT 'EXECUTANDO', 
	hash_arquivo VARCHAR(64), 
	referencia_execucao VARCHAR(150), 
	mensagem TEXT, 
	PRIMARY KEY (id_lote), 
	FOREIGN KEY(id_fonte) REFERENCES fonte_carga (id_fonte)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE INDEX ix_lote_fonte_situacao ON lote_carga (id_fonte, situacao);

