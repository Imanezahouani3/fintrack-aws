from datetime import date

from flask import Flask, redirect, render_template, request, url_for

app = Flask(__name__)

# Phase 2 : les dépenses sont gardées en mémoire (perdues au redémarrage).
# Elles seront stockées dans RDS PostgreSQL à la phase 3.
depenses = []

# Catégorisation provisoire par mots-clés.
# Elle sera remplacée par l'IA (recherche par le sens avec pgvector) à la phase 6.
MOTS_CLES = {
    "Courses": ["marjane", "carrefour", "bim", "acima", "supermarché"],
    "Transport": ["taxi", "tram", "train", "oncf", "carburant", "essence"],
    "Téléphone": ["inwi", "orange", "maroc telecom"],
    "Restaurant": ["restaurant", "café", "pizza", "snack"],
}


def categoriser(libelle):
    """Renvoie la catégorie dont un mot-clé apparaît dans le libellé, sinon 'Autre'."""
    texte = libelle.lower()
    for categorie, mots in MOTS_CLES.items():
        if any(mot in texte for mot in mots):
            return categorie
    return "Autre"


@app.route("/")
def index():
    totaux = {}
    for d in depenses:
        totaux[d["categorie"]] = totaux.get(d["categorie"], 0) + d["montant"]
    return render_template(
        "index.html",
        depenses=list(reversed(depenses)),  # la plus récente en premier
        totaux=totaux,
        total=sum(totaux.values()),
    )


@app.route("/ajouter", methods=["POST"])
def ajouter():
    libelle = request.form["libelle"].strip()
    montant = float(request.form["montant"])
    depenses.append(
        {
            "libelle": libelle,
            "montant": montant,
            "categorie": categoriser(libelle),
            "date": request.form.get("date") or date.today().isoformat(),
        }
    )
    return redirect(url_for("index"))


@app.route("/health")
def health():
    # Utilisée par l'ALB (phase 5) pour vérifier que le serveur répond.
    return {"status": "ok"}


if __name__ == "__main__":
    # 0.0.0.0 : accepte les connexions venant d'autres machines (nécessaire sur EC2).
    app.run(host="0.0.0.0", port=5000, debug=True)