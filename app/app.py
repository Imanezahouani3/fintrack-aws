import os
import secrets
import time
import uuid
from datetime import date, datetime, timezone
from functools import wraps
from pathlib import Path

import boto3
import psycopg
from botocore.config import Config
from dotenv import load_dotenv
from flask import Flask, g, make_response, redirect, render_template, request, url_for
from psycopg.rows import dict_row


load_dotenv(Path(__file__).resolve().parent.parent / ".env")

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 5 * 1024 * 1024  # photo de ticket : 5 Mo maximum

REGION = os.environ.get("AWS_REGION", "eu-north-1")


DUREE_SESSION = 3600  
table_sessions = boto3.resource("dynamodb", region_name=REGION).Table(
    os.environ.get("DYNAMODB_TABLE", "fintrack-sessions")
)


BUCKET_TICKETS = os.environ.get("S3_BUCKET", "fintrack-tickets-imane-2026")
DUREE_LIEN_TICKET = 300  
TYPES_AUTORISES = {"jpg": "image/jpeg", "jpeg": "image/jpeg", "png": "image/png", "pdf": "application/pdf"}

client_s3 = boto3.client(
    "s3",
    region_name=REGION,
    endpoint_url=f"https://s3.{REGION}.amazonaws.com",
    config=Config(signature_version="s3v4"),
)


def enregistrer_ticket(fichier):
    """Envoie la photo dans S3 (dossier tickets/) et renvoie son chemin (sa « clé »), ou None."""
    if not fichier or not fichier.filename:
        return None
    extension = fichier.filename.rsplit(".", 1)[-1].lower()
    if extension not in TYPES_AUTORISES:
        return None
    
    cle = f"tickets/{uuid.uuid4()}.{extension}"
    client_s3.upload_fileobj(
        fichier, BUCKET_TICKETS, cle,
        ExtraArgs={"ContentType": TYPES_AUTORISES[extension]},
    )
    return cle


def lien_ticket(cle):
    """Crée un lien temporaire (URL pré-signée) pour afficher une photo du bucket privé."""
    return client_s3.generate_presigned_url(
        "get_object",
        Params={"Bucket": BUCKET_TICKETS, "Key": cle},
        ExpiresIn=DUREE_LIEN_TICKET,
    )


def creer_session(utilisateur):
    """Enregistre une nouvelle session dans DynamoDB et renvoie son identifiant."""
    session_id = secrets.token_urlsafe(32)  # code aléatoire impossible à deviner
    table_sessions.put_item(
        Item={
            "session_id": session_id,
            "utilisateur": utilisateur,
            "cree_le": datetime.now(timezone.utc).isoformat(),
            "expire_le": int(time.time()) + DUREE_SESSION,  # lu par le TTL de DynamoDB
        }
    )
    return session_id


def utilisateur_connecte():
    """Renvoie l'utilisateur de la session du cookie, ou None si pas de session valide."""
    session_id = request.cookies.get("session_id")
    if not session_id:
        return None
    item = table_sessions.get_item(Key={"session_id": session_id}).get("Item")
    
    if not item or int(item["expire_le"]) < time.time():
        return None
    return item["utilisateur"]


def connexion_requise(vue):
    """Redirige vers la page de connexion si l'utilisateur n'est pas connecté."""

    @wraps(vue)
    def verifier(*args, **kwargs):
        g.utilisateur = utilisateur_connecte()
        if g.utilisateur is None:
            return redirect(url_for("connexion"))
        return vue(*args, **kwargs)

    return verifier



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



def connexion_bdd():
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



@app.route("/connexion", methods=["GET", "POST"])
def connexion():
    if request.method == "POST":
        email = request.form["email"].strip().lower()
        if "@" not in email:
            return render_template("connexion.html", erreur="Adresse e-mail invalide.")
        reponse = make_response(redirect(url_for("index")))
       
        reponse.set_cookie(
            "session_id", creer_session(email),
            max_age=DUREE_SESSION, httponly=True, samesite="Lax",
        )
        return reponse
    return render_template("connexion.html")


@app.route("/deconnexion")
def deconnexion():
    session_id = request.cookies.get("session_id")
    if session_id:
        table_sessions.delete_item(Key={"session_id": session_id})
    reponse = make_response(redirect(url_for("connexion")))
    reponse.delete_cookie("session_id")
    return reponse


@app.route("/")
@connexion_requise
def index():
    with connexion_bdd() as conn:
        depenses = conn.execute(
            """
            SELECT d.date_depense AS date, d.libelle, c.nom AS categorie, d.montant, d.photo_s3
            FROM depenses AS d
            JOIN categories AS c ON c.id = d.categorie_id
            WHERE d.utilisateur = %s
            ORDER BY d.date_depense DESC, d.id DESC
            """,
            (g.utilisateur,),
        ).fetchall()

        lignes = conn.execute(
            """
            SELECT c.nom AS categorie, SUM(d.montant) AS total
            FROM depenses AS d
            JOIN categories AS c ON c.id = d.categorie_id
            WHERE d.utilisateur = %s
            GROUP BY c.nom
            ORDER BY total DESC
            """,
            (g.utilisateur,),
        ).fetchall()

    
    for d in depenses:
        d["lien_ticket"] = lien_ticket(d["photo_s3"]) if d["photo_s3"] else None

    totaux = {l["categorie"]: l["total"] for l in lignes}
    return render_template(
        "index.html",
        utilisateur=g.utilisateur,
        depenses=depenses,
        totaux=totaux,
        total=sum(totaux.values()),
    )


@app.route("/ajouter", methods=["POST"])
@connexion_requise
def ajouter():
    libelle = request.form["libelle"].strip()
    montant = request.form["montant"]
    date_depense = request.form.get("date") or date.today().isoformat()
    photo_s3 = enregistrer_ticket(request.files.get("ticket"))  # 1) la photo va dans S3

  
    with connexion_bdd() as conn:
        conn.execute(
            """
            INSERT INTO depenses (libelle, montant, date_depense, categorie_id, utilisateur, photo_s3)
            VALUES (%s, %s, %s, (SELECT id FROM categories WHERE nom = %s), %s, %s)
            """,
            (libelle, montant, date_depense, categoriser(libelle), g.utilisateur, photo_s3),
        )
   
    return redirect(url_for("index"))


@app.errorhandler(413)
def fichier_trop_gros(erreur):
    return "Photo trop volumineuse : 5 Mo maximum. <a href='/'>Retour</a>", 413


@app.route("/health")
def health():
    return {"status": "ok"}


if __name__ == "__main__":
    
    app.run(host="0.0.0.0", port=5000, debug=True)