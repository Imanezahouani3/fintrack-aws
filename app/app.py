import os
from datetime import date
from pathlib import Path

import psycopg
from dotenv import load_dotenv
from flask import Flask, redirect, render_template, request, url_for
from psycopg.rows import dict_row

# Charge les variables du fichier .env (à la racine du projet), qui n'est jamais publié sur GitHub.
load_dotenv(Path(__file__).resolve().parent.parent / ".env")

app = Flask(__name__)

# Catégorisation provisoire par mots-clés.
# Elle sera remplacée par l'IA (recherche par le sens avec pgvector) à la phase 6.
MOTS_CLES = {
    "Courses": ["marjane", "carrefour", "bim", "acima", "supermarché"],
    "Transport": ["taxi", "tram", "train", "oncf", "carburant", "essence"],
    "Téléphone": ["inwi", "orange", "maroc telecom"],
    "Restaurant": ["restaurant", "café", "pizza", "snack"],
    "Loisirs": ["cinéma", "cinema", "concert", "netflix"],
    "Santé": ["pharmacie", "médecin", "clinique"],
}


def categoriser(libelle):
    """Renvoie la catégorie dont un mot-clé apparaît dans le libellé, sinon 'Autre'."""
    texte = libelle.lower()
    for categorie, mots in MOTS_CLES.items():
        if any(mot in texte for mot in mots):
            return categorie
    return "Autre"


def connexion():
    """Ouvre une connexion à RDS PostgreSQL avec les paramètres du fichier .env."""
    return psycopg.connect(
        host=os.environ["DB_HOST"],
        dbname=os.environ.get("DB_NAME", "fintrack"),
        user=os.environ.get("DB_USER", "postgres"),
        password=os.environ["DB_PASSWORD"],
        port=int(os.environ.get("DB_PORT", 5432)),
        sslmode=os.environ.get("DB_SSLMODE", "require"),  # chiffrement en transit (TLS)
        connect_timeout=5,
        row_factory=dict_row,  # chaque ligne est un dictionnaire : d["libelle"]
    )


@app.route("/")
def index():
    with connexion() as conn:
        depenses = conn.execute(
            """
            SELECT d.date_depense AS date, d.libelle, c.nom AS categorie, d.montant
            FROM depenses AS d
            JOIN categories AS c ON c.id = d.categorie_id
            ORDER BY d.date_depense DESC, d.id DESC
            """
        ).fetchall()

        lignes = conn.execute(
            """
            SELECT c.nom AS categorie, SUM(d.montant) AS total
            FROM depenses AS d
            JOIN categories AS c ON c.id = d.categorie_id
            GROUP BY c.nom
            ORDER BY total DESC
            """
        ).fetchall()

    totaux = {l["categorie"]: l["total"] for l in lignes}
    return render_template(
        "index.html",
        depenses=depenses,
        totaux=totaux,
        total=sum(totaux.values()),
    )


@app.route("/ajouter", methods=["POST"])
def ajouter():
    libelle = request.form["libelle"].strip()
    montant = request.form["montant"]
    date_depense = request.form.get("date") or date.today().isoformat()

    # %s : les valeurs sont envoyées séparément de la requête (protection contre l'injection SQL).
    with connexion() as conn:
        conn.execute(
            """
            INSERT INTO depenses (libelle, montant, date_depense, categorie_id)
            VALUES (%s, %s, %s, (SELECT id FROM categories WHERE nom = %s))
            """,
            (libelle, montant, date_depense, categoriser(libelle)),
        )
    # La sortie du bloc "with" valide la transaction (COMMIT).
    return redirect(url_for("index"))


@app.route("/health")
def health():
    # Utilisée par l'ALB (phase 5) pour vérifier que le serveur répond.
    return {"status": "ok"}


if __name__ == "__main__":
    # 0.0.0.0 : accepte les connexions venant d'autres machines (nécessaire sur EC2).
    app.run(host="0.0.0.0", port=5000, debug=True)