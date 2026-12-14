
CREATE TABLE IF NOT EXISTS categories (
    id   SERIAL PRIMARY KEY,
    nom  VARCHAR(50) UNIQUE NOT NULL
);

INSERT INTO categories (nom) VALUES
    ('Courses'), ('Transport'), ('Téléphone'), ('Restaurant'),
    ('Loisirs'), ('Santé'), ('Autre')
ON CONFLICT (nom) DO NOTHING;   
CREATE TABLE IF NOT EXISTS depenses (
    id            SERIAL PRIMARY KEY,
    libelle       VARCHAR(100)  NOT NULL,
    montant       NUMERIC(10,2) NOT NULL CHECK (montant > 0),  -- NUMERIC : exact, adapté à l'argent
    date_depense  DATE          NOT NULL DEFAULT CURRENT_DATE,
    categorie_id  INT           NOT NULL REFERENCES categories(id),
    cree_le       TIMESTAMP     NOT NULL DEFAULT NOW()
);


ALTER TABLE depenses
    ADD COLUMN IF NOT EXISTS utilisateur VARCHAR(100) NOT NULL DEFAULT 'demo@fintrack.local';


ALTER TABLE depenses ADD COLUMN IF NOT EXISTS photo_s3 VARCHAR(255);


DROP INDEX IF EXISTS idx_depenses_date;
CREATE INDEX IF NOT EXISTS idx_depenses_utilisateur_date ON depenses (utilisateur, date_depense DESC);