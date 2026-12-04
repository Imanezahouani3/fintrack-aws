-- FinTrack : schéma de la base de données (PostgreSQL)
-- À exécuter dans la base "fintrack" :
--   psql "host=... dbname=fintrack user=postgres sslmode=require" -f sql/schema.sql

-- Les catégories de dépenses
CREATE TABLE IF NOT EXISTS categories (
    id   SERIAL PRIMARY KEY,
    nom  VARCHAR(50) UNIQUE NOT NULL
);

INSERT INTO categories (nom) VALUES
    ('Courses'), ('Transport'), ('Téléphone'), ('Restaurant'),
    ('Loisirs'), ('Santé'), ('Autre')
ON CONFLICT (nom) DO NOTHING;   -- permet de relancer le script sans doublons

-- Les dépenses
CREATE TABLE IF NOT EXISTS depenses (
    id            SERIAL PRIMARY KEY,
    libelle       VARCHAR(100)  NOT NULL,
    montant       NUMERIC(10,2) NOT NULL CHECK (montant > 0),  -- NUMERIC : exact, adapté à l'argent
    date_depense  DATE          NOT NULL DEFAULT CURRENT_DATE,
    categorie_id  INT           NOT NULL REFERENCES categories(id),
    cree_le       TIMESTAMP     NOT NULL DEFAULT NOW()
);

-- Accélère l'affichage des dépenses triées par date
CREATE INDEX IF NOT EXISTS idx_depenses_date ON depenses (date_depense DESC);