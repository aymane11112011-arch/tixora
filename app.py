
import json
import os
import re
import secrets
import threading
from datetime import datetime
from functools import wraps
from pathlib import Path

from dotenv import load_dotenv
import mysql.connector
from flask import (
    Flask, g, jsonify, render_template, request,
    redirect, url_for, session, abort
)
from flask_limiter import Limiter
from flask_limiter.util import get_remote_address
from itsdangerous import BadSignature, URLSafeTimedSerializer
from werkzeug.security import check_password_hash, generate_password_hash


# ==========================================
# CONFIGURATION
# ==========================================

BASE_DIR = Path(__file__).resolve().parent

load_dotenv(BASE_DIR / ".env")

app = Flask(
    __name__,
    template_folder=str(BASE_DIR / "templates"),
    static_folder=str(BASE_DIR / "static")
)

secret_key = os.getenv("SECRET_KEY")
admin_username = os.getenv("ADMIN_USERNAME")
admin_password = os.getenv("ADMIN_PASSWORD")

if not secret_key or not admin_username or not admin_password:
    raise RuntimeError(
        "Configuration administrateur manquante dans le fichier .env"
    )

mysql_user = os.getenv("MYSQL_USER", os.getenv("MYSQLUSER"))
mysql_password = os.getenv("MYSQL_PASSWORD", os.getenv("MYSQLPASSWORD"))

if not mysql_user or not mysql_password:
    raise RuntimeError(
        "MYSQL_USER et MYSQL_PASSWORD doivent être définis dans le fichier .env"
    )

MYSQL_CONFIG = {
    "host": os.getenv("MYSQL_HOST", os.getenv("MYSQLHOST", "localhost")),
    "port": int(os.getenv("MYSQL_PORT", os.getenv("MYSQLPORT", "3306"))),
    "user": mysql_user,
    "password": mysql_password,
    "database": os.getenv(
        "MYSQL_DATABASE",
        os.getenv("MYSQLDATABASE", "ticketflow"),
    ),
    "connection_timeout": 5,
    "charset": "utf8mb4",
}

app.secret_key = secret_key
api_token_serializer = URLSafeTimedSerializer(
    app.secret_key,
    salt="tixora-api-token-v1",
)
API_TOKEN_LIFETIME = 1800

app.config.update(
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.getenv(
        "COOKIE_SECURE", "false"
    ).lower() == "true",
    PERMANENT_SESSION_LIFETIME=1800,
    MAX_CONTENT_LENGTH=100 * 1024
)

limiter = Limiter(
    get_remote_address,
    app=app,
    default_limits=[],
    storage_uri=os.getenv("RATELIMIT_STORAGE_URI", "memory://")
)


@app.after_request
def ajouter_entetes_cors(reponse):
    if request.path.startswith("/api/auth/"):
        reponse.headers["Cache-Control"] = "no-store"

    origine = request.headers.get("Origin")
    origines_autorisees = {
        valeur.strip().rstrip("/")
        for valeur in os.getenv("FRONTEND_ORIGINS", "").split(",")
        if valeur.strip()
    }

    if origine and (
        origine.rstrip("/") in origines_autorisees
        or origine.rstrip("/") == request.host_url.rstrip("/")
    ):
        reponse.headers["Access-Control-Allow-Origin"] = origine
        reponse.headers["Access-Control-Allow-Methods"] = (
            "GET, POST, PATCH, DELETE, OPTIONS"
        )
        reponse.headers["Access-Control-Allow-Headers"] = (
            "Authorization, Content-Type, X-CSRF-Token"
        )
        reponse.headers["Access-Control-Max-Age"] = "600"
        reponse.headers.add("Vary", "Origin")

    return reponse


# ==========================================
# FICHIERS ET DONNEES
# ==========================================

FICHIER_JSON = BASE_DIR / "data" / "tickets.json"

CATEGORIES = ("bug", "amélioration", "question")
PRIORITES = ("basse", "moyenne", "haute")
STATUTS = ("ouvert", "en cours", "terminé")

_base_initialisee = False
_verrou_initialisation = threading.Lock()


def maintenant():
    return datetime.now().astimezone().isoformat(timespec="seconds")


def _lire_tickets_json():
    if not FICHIER_JSON.exists():
        return []

    try:
        with open(FICHIER_JSON, encoding="utf-8") as fichier:
            donnees = json.load(fichier)

        if not isinstance(donnees, list):
            raise ValueError("Le fichier des tickets doit contenir une liste.")

        return donnees

    except (json.JSONDecodeError, OSError, ValueError) as erreur:
        app.logger.error("Erreur de lecture des tickets : %s", erreur)
        raise


def _connecter_mysql():
    try:
        return mysql.connector.connect(**MYSQL_CONFIG)
    except mysql.connector.Error:
        app.logger.exception("Connexion à MySQL impossible.")
        raise


def _valeurs_ticket(ticket):
    historique = ticket.get("historique") or []

    if not isinstance(historique, list):
        raise ValueError("L'historique d'un ticket doit être une liste.")

    return (
        ticket["titre"],
        ticket["description"],
        ticket["categorie"],
        ticket["priorite"],
        ticket["statut"],
        ticket["date_creation"],
        ticket.get("date_modification") or ticket["date_creation"],
        json.dumps(historique, ensure_ascii=False),
    )


def initialiser_base():
    global _base_initialisee

    if _base_initialisee:
        return

    with _verrou_initialisation:
        if _base_initialisee:
            return

        connexion = _connecter_mysql()
        curseur = connexion.cursor()
        transaction_validee = False

        try:
            curseur.execute("""
                CREATE TABLE IF NOT EXISTS tickets (
                    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                    titre VARCHAR(100) NOT NULL,
                    description VARCHAR(1000) NOT NULL,
                    categorie VARCHAR(32) NOT NULL,
                    priorite VARCHAR(16) NOT NULL,
                    statut VARCHAR(16) NOT NULL,
                    date_creation VARCHAR(40) NOT NULL,
                    date_modification VARCHAR(40) NOT NULL,
                    historique LONGTEXT NOT NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            curseur.execute("""
                CREATE TABLE IF NOT EXISTS users (
                    id BIGINT UNSIGNED NOT NULL AUTO_INCREMENT PRIMARY KEY,
                    identifier VARCHAR(254) NOT NULL UNIQUE,
                    identifier_type VARCHAR(16) NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    date_creation VARCHAR(40) NOT NULL
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            curseur.execute("""
                CREATE TABLE IF NOT EXISTS ticket_owners (
                    ticket_id BIGINT UNSIGNED NOT NULL PRIMARY KEY,
                    user_id BIGINT UNSIGNED NOT NULL,
                    INDEX idx_ticket_owners_user_id (user_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)
            curseur.execute("""
                CREATE TABLE IF NOT EXISTS ticketflow_migrations (
                    migration_key VARCHAR(64) NOT NULL PRIMARY KEY,
                    applied_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4
            """)

            migration = "import_tickets_json_v1"
            curseur.execute(
                "SELECT migration_key FROM ticketflow_migrations "
                "WHERE migration_key = %s",
                (migration,),
            )

            if curseur.fetchone() is None:
                curseur.execute("SELECT COUNT(*) FROM tickets")
                nombre_tickets = curseur.fetchone()[0]

                if FICHIER_JSON.exists() or nombre_tickets:
                    if nombre_tickets == 0:
                        for ticket in _lire_tickets_json():
                            if not isinstance(ticket, dict):
                                raise ValueError(
                                    "Un ticket JSON doit être un objet."
                                )

                            ticket_id = ticket.get("id")
                            if (
                                not isinstance(ticket_id, int)
                                or isinstance(ticket_id, bool)
                                or ticket_id < 1
                            ):
                                raise ValueError(
                                    "Un ticket JSON a un identifiant invalide."
                                )

                            curseur.execute(
                                """
                                INSERT INTO tickets (
                                    id, titre, description, categorie,
                                    priorite, statut, date_creation,
                                    date_modification, historique
                                ) VALUES (
                                    %s, %s, %s, %s, %s, %s, %s, %s, %s
                                )
                                """,
                                (ticket_id,) + _valeurs_ticket(ticket),
                            )

                    curseur.execute(
                        "INSERT INTO ticketflow_migrations (migration_key) "
                        "VALUES (%s)",
                        (migration,),
                    )

            connexion.commit()
            transaction_validee = True
            _base_initialisee = True
        finally:
            if not transaction_validee:
                connexion.rollback()
            curseur.close()
            connexion.close()


def lire_tickets(user_id=None):
    initialiser_base()
    connexion = _connecter_mysql()
    curseur = connexion.cursor(dictionary=True)

    try:
        requete = (
            "SELECT t.id, t.titre, t.description, t.categorie, t.priorite, "
            "t.statut, t.date_creation, t.date_modification, t.historique "
            "FROM tickets AS t"
        )
        parametres = ()

        if user_id is not None:
            requete += (
                " INNER JOIN ticket_owners AS o ON o.ticket_id = t.id"
                " WHERE o.user_id = %s"
            )
            parametres = (user_id,)

        requete += " ORDER BY t.id DESC"
        curseur.execute(requete, parametres)
        tickets = curseur.fetchall()

        for ticket in tickets:
            try:
                ticket["historique"] = json.loads(ticket["historique"])
            except (TypeError, json.JSONDecodeError) as erreur:
                app.logger.error(
                    "Historique invalide pour le ticket %s: %s",
                    ticket["id"],
                    erreur,
                )
                raise ValueError(
                    "L'historique d'un ticket en base est invalide."
                ) from erreur

        return tickets
    finally:
        curseur.close()
        connexion.close()


def ajouter_ticket_en_base(ticket, user_id=None):
    initialiser_base()
    connexion = _connecter_mysql()
    curseur = connexion.cursor()
    transaction_validee = False

    try:
        curseur.execute(
            """
            INSERT INTO tickets (
                titre, description, categorie, priorite, statut,
                date_creation, date_modification, historique
            ) VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
            """,
            _valeurs_ticket(ticket),
        )
        ticket["id"] = curseur.lastrowid

        if user_id is not None:
            curseur.execute(
                "INSERT INTO ticket_owners (ticket_id, user_id) "
                "VALUES (%s, %s)",
                (ticket["id"], user_id),
            )

        connexion.commit()
        transaction_validee = True
        return ticket
    finally:
        if not transaction_validee:
            connexion.rollback()
        curseur.close()
        connexion.close()


def creer_utilisateur_en_base(identifiant, type_identifiant, mot_de_passe_hash):
    initialiser_base()
    connexion = _connecter_mysql()
    curseur = connexion.cursor()
    transaction_validee = False

    try:
        curseur.execute(
            """
            INSERT INTO users (
                identifier, identifier_type, password_hash, date_creation
            ) VALUES (%s, %s, %s, %s)
            """,
            (
                identifiant,
                type_identifiant,
                mot_de_passe_hash,
                maintenant(),
            ),
        )
        user_id = curseur.lastrowid
        connexion.commit()
        transaction_validee = True
        return user_id
    finally:
        if not transaction_validee:
            connexion.rollback()
        curseur.close()
        connexion.close()


def trouver_utilisateur(identifiant):
    initialiser_base()
    connexion = _connecter_mysql()
    curseur = connexion.cursor(dictionary=True)

    try:
        curseur.execute(
            "SELECT id, identifier, identifier_type, password_hash "
            "FROM users WHERE identifier = %s",
            (identifiant,),
        )
        return curseur.fetchone()
    finally:
        curseur.close()
        connexion.close()


def enregistrer_ticket_en_base(ticket):
    initialiser_base()
    connexion = _connecter_mysql()
    curseur = connexion.cursor()
    transaction_validee = False

    try:
        curseur.execute(
            """
            UPDATE tickets
            SET titre = %s, description = %s, categorie = %s,
                priorite = %s, statut = %s, date_creation = %s,
                date_modification = %s, historique = %s
            WHERE id = %s
            """,
            _valeurs_ticket(ticket) + (ticket["id"],),
        )

        if curseur.rowcount == 0:
            raise LookupError("Le ticket à modifier n'existe plus.")

        connexion.commit()
        transaction_validee = True
    finally:
        if not transaction_validee:
            connexion.rollback()
        curseur.close()
        connexion.close()


def supprimer_ticket_en_base(ticket_id):
    initialiser_base()
    connexion = _connecter_mysql()
    curseur = connexion.cursor()
    transaction_validee = False

    try:
        curseur.execute(
            "DELETE FROM ticket_owners WHERE ticket_id = %s",
            (ticket_id,),
        )
        curseur.execute("DELETE FROM tickets WHERE id = %s", (ticket_id,))
        connexion.commit()
        transaction_validee = True
        return curseur.rowcount > 0
    finally:
        if not transaction_validee:
            connexion.rollback()
        curseur.close()
        connexion.close()


def texte(donnees, champ):
    valeur = donnees.get(champ)
    return valeur.strip() if isinstance(valeur, str) else ""


def normaliser_identifiant(identifiant):
    if not isinstance(identifiant, str):
        return None

    valeur = identifiant.strip()

    if "@" in valeur:
        valeur = valeur.casefold()
        if len(valeur) <= 254 and re.fullmatch(
            r"[^@\s]+@[^@\s]+\.[^@\s]+", valeur
        ):
            return "email", valeur
        return None

    telephone = re.sub(r"[\s().-]", "", valeur)
    if re.fullmatch(r"\+?[0-9]{7,15}", telephone):
        return "telephone", telephone
    return None


# ==========================================
# VALIDATION
# ==========================================

def valider_ticket(donnees):
    erreurs = {}

    titre = texte(donnees, "titre")
    description = texte(donnees, "description")

    if not titre:
        erreurs["titre"] = "Le titre est obligatoire."
    elif len(titre) > 100:
        erreurs["titre"] = "100 caractères maximum."

    if not description:
        erreurs["description"] = "La description est obligatoire."
    elif len(description) > 1000:
        erreurs["description"] = "1000 caractères maximum."

    if donnees.get("categorie") not in CATEGORIES:
        erreurs["categorie"] = "Catégorie inconnue."

    if donnees.get("priorite") not in PRIORITES:
        erreurs["priorite"] = "Priorité inconnue."

    return erreurs


# ==========================================
# PROTECTION CSRF
# ==========================================

def csrf_token():
    if "csrf_token" not in session:
        session["csrf_token"] = secrets.token_urlsafe(32)

    return session["csrf_token"]


def creer_jeton_api(administrateur, identifiant, utilisateur_id=None):
    identite = {
        "administrateur": administrateur,
        "identifier": identifiant,
    }

    if utilisateur_id is not None:
        identite["utilisateur_id"] = utilisateur_id

    return api_token_serializer.dumps(identite)


def lire_jeton_api(jeton):
    try:
        identite = api_token_serializer.loads(
            jeton,
            max_age=API_TOKEN_LIFETIME,
        )
    except BadSignature:
        return None

    if (
        not isinstance(identite, dict)
        or not isinstance(identite.get("administrateur"), bool)
        or not isinstance(identite.get("identifier"), str)
    ):
        return None

    if not identite["administrateur"]:
        utilisateur_id = identite.get("utilisateur_id")
        if (
            not isinstance(utilisateur_id, int)
            or isinstance(utilisateur_id, bool)
            or utilisateur_id < 1
        ):
            return None

    return identite


def administrateur_connecte():
    identite_api = getattr(g, "identite_api", None)
    if identite_api is not None:
        return identite_api["administrateur"]
    return bool(session.get("administrateur"))


def utilisateur_id_connecte():
    identite_api = getattr(g, "identite_api", None)
    if identite_api is not None:
        return identite_api.get("utilisateur_id")
    return session.get("utilisateur_id")


@app.context_processor
def injecter_csrf():
    return {"csrf_token": csrf_token}


@app.before_request
def verifier_csrf():
    g.identite_api = None
    authorization = request.headers.get("Authorization", "")

    if authorization.startswith("Bearer "):
        g.identite_api = lire_jeton_api(authorization[7:])

    if request.method == "OPTIONS" and request.path.startswith("/api/"):
        return "", 204

    if request.method in ("POST", "PATCH", "DELETE"):
        if (
            request.path in ("/api/auth/login", "/api/auth/register")
            and request.is_json
        ):
            return None

        if request.path.startswith("/api/") and authorization.startswith(
            "Bearer "
        ):
            if g.identite_api is None:
                return jsonify({"erreur": "Jeton d’accès invalide ou expiré."}), 401
            return None

        fourni = request.headers.get("X-CSRF-Token")

        if not fourni:
            fourni = request.form.get("csrf_token")

        attendu = session.get("csrf_token")

        if not attendu or not fourni or not secrets.compare_digest(
            fourni, attendu
        ):
            abort(403)


@app.errorhandler(403)
def acces_interdit(erreur):
    if request.path.startswith("/api/"):
        return jsonify({
            "erreur": "Protection CSRF : requête refusée."
        }), erreur.code or 403

    return "Requête refusée. Rechargez la page.", erreur.code or 403


@app.errorhandler(413)
def requete_trop_grosse(erreur):
    return jsonify({
        "erreur": "Requête trop volumineuse."
    }), erreur.code or 413


@app.errorhandler(mysql.connector.Error)
def erreur_base_de_donnees(erreur):
    app.logger.error("Erreur MySQL : %s", erreur)

    if request.path.startswith("/api/"):
        return jsonify({
            "erreur": "La base de données est indisponible."
        }), 503

    return "La base de données est indisponible.", 503


# ==========================================
# AUTHENTIFICATION ADMINISTRATEUR
# ==========================================

def utilisateur_connecte():
    if getattr(g, "identite_api", None) is not None:
        return True

    return bool(session.get("administrateur")) or (
        isinstance(session.get("utilisateur_id"), int)
        and not isinstance(session.get("utilisateur_id"), bool)
    )


def utilisateur_requis(fonction):
    @wraps(fonction)
    def wrapper(*args, **kwargs):
        if not utilisateur_connecte():
            if request.path.startswith("/api/"):
                return jsonify({"erreur": "Connexion requise."}), 401
            return redirect(url_for("connexion"))

        return fonction(*args, **kwargs)

    return wrapper


def administrateur_requis(fonction):
    @wraps(fonction)
    def wrapper(*args, **kwargs):

        if not administrateur_connecte():

            if request.path.startswith("/api/"):
                return jsonify({
                    "erreur": "Connexion administrateur requise."
                }), 401

            return redirect(url_for("connexion"))

        return fonction(*args, **kwargs)

    return wrapper


def tickets_visibles():
    if administrateur_connecte():
        return lire_tickets()
    return lire_tickets(utilisateur_id_connecte())


@app.route("/api/auth/login", methods=["POST"])
@limiter.limit("5 per minute")
def connexion_api():
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données JSON invalides."}), 400

    identifiant_saisi = donnees.get("identifier", "")
    mot_de_passe = donnees.get("password", "")
    if not isinstance(identifiant_saisi, str) or not isinstance(
        mot_de_passe, str
    ):
        return jsonify({"erreur": "Identifiant ou mot de passe incorrect."}), 401

    if (
        secrets.compare_digest(
            identifiant_saisi.encode("utf-8"),
            admin_username.encode("utf-8"),
        )
        and secrets.compare_digest(
            mot_de_passe.encode("utf-8"),
            admin_password.encode("utf-8"),
        )
    ):
        jeton = creer_jeton_api(True, admin_username)
        return jsonify({
            "token": jeton,
            "administrateur": True,
            "expires_in": API_TOKEN_LIFETIME,
        })

    identifiant_normalise = normaliser_identifiant(
        identifiant_saisi.strip()
    )
    utilisateur = (
        trouver_utilisateur(identifiant_normalise[1])
        if identifiant_normalise
        else None
    )
    mot_de_passe_valide = (
        check_password_hash(utilisateur["password_hash"], mot_de_passe)
        if utilisateur
        else False
    )

    if not utilisateur or not mot_de_passe_valide:
        return jsonify({"erreur": "Identifiant ou mot de passe incorrect."}), 401

    jeton = creer_jeton_api(
        False,
        utilisateur["identifier"],
        utilisateur["id"],
    )
    return jsonify({
        "token": jeton,
        "administrateur": False,
        "expires_in": API_TOKEN_LIFETIME,
    })


@app.route("/api/auth/register", methods=["POST"])
@limiter.limit("5 per hour")
def inscription_api():
    donnees = request.get_json(silent=True)
    if not isinstance(donnees, dict):
        return jsonify({"erreur": "Données JSON invalides."}), 400

    identifiant_normalise = normaliser_identifiant(
        donnees.get("identifier", "")
        if isinstance(donnees.get("identifier", ""), str)
        else ""
    )
    mot_de_passe = donnees.get("password", "")
    confirmation = donnees.get("confirm_password", "")

    if not identifiant_normalise:
        return jsonify({
            "erreur": (
                "Saisissez une adresse e-mail valide ou un numéro de "
                "téléphone de 7 à 15 chiffres."
            )
        }), 400
    if not isinstance(mot_de_passe, str) or len(mot_de_passe) < 12:
        return jsonify({
            "erreur": "Le mot de passe doit contenir au moins 12 caractères."
        }), 400
    if len(mot_de_passe) > 128:
        return jsonify({
            "erreur": "Le mot de passe ne peut pas dépasser 128 caractères."
        }), 400
    if mot_de_passe != confirmation:
        return jsonify({
            "erreur": "Les deux mots de passe ne correspondent pas."
        }), 400

    try:
        utilisateur_id = creer_utilisateur_en_base(
            identifiant_normalise[1],
            identifiant_normalise[0],
            generate_password_hash(mot_de_passe),
        )
    except mysql.connector.IntegrityError:
        return jsonify({
            "erreur": "Un compte utilise déjà cette adresse ou ce numéro."
        }), 409

    jeton = creer_jeton_api(
        False,
        identifiant_normalise[1],
        utilisateur_id,
    )
    return jsonify({
        "token": jeton,
        "administrateur": False,
        "expires_in": API_TOKEN_LIFETIME,
    }), 201


@app.route("/login", methods=["GET", "POST"])
@limiter.limit("5 per minute", methods=["POST"])
def connexion():

    if utilisateur_connecte():
        return redirect(url_for("accueil"))

    if request.method == "POST":

        identifiant_saisi = request.form.get(
            "identifier",
            request.form.get("username", ""),
        )
        identifiant = identifiant_saisi.strip()
        mot_de_passe = request.form.get("password", "")

        administrateur_identifiant_valide = secrets.compare_digest(
            identifiant_saisi, admin_username
        )

        administrateur_mot_de_passe_valide = secrets.compare_digest(
            mot_de_passe.encode("utf-8"),
            admin_password.encode("utf-8")
        )

        if (
            administrateur_identifiant_valide
            and administrateur_mot_de_passe_valide
        ):

            session.clear()
            session["administrateur"] = True
            session["identifier"] = admin_username
            session["csrf_token"] = secrets.token_urlsafe(32)
            session.permanent = True

            return redirect(url_for("accueil"))

        identifiant_normalise = normaliser_identifiant(identifiant)
        utilisateur = (
            trouver_utilisateur(identifiant_normalise[1])
            if identifiant_normalise
            else None
        )
        mot_de_passe_valide = (
            check_password_hash(utilisateur["password_hash"], mot_de_passe)
            if utilisateur
            else False
        )

        if utilisateur and mot_de_passe_valide:
            session.clear()
            session["administrateur"] = False
            session["utilisateur_id"] = utilisateur["id"]
            session["identifier"] = utilisateur["identifier"]
            session["csrf_token"] = secrets.token_urlsafe(32)
            session.permanent = True

            return redirect(url_for("accueil"))

        return render_template(
            "login.html",
            mode="connexion",
            erreur="Identifiant ou mot de passe incorrect."
        ), 401

    return render_template(
        "login.html",
        mode="connexion",
        inscription_reussie=request.args.get("inscription") == "ok",
    )


@app.route("/inscription", methods=["GET", "POST"])
@limiter.limit("5 per hour", methods=["POST"])
def inscription():
    if utilisateur_connecte():
        return redirect(url_for("accueil"))

    erreur = None

    if request.method == "POST":
        identifiant_normalise = normaliser_identifiant(
            request.form.get("identifier", "")
        )
        mot_de_passe = request.form.get("password", "")
        confirmation = request.form.get("confirm_password", "")

        if not identifiant_normalise:
            erreur = (
                "Saisissez une adresse e-mail valide ou un numéro de "
                "téléphone de 7 à 15 chiffres."
            )
        elif len(mot_de_passe) < 12:
            erreur = "Le mot de passe doit contenir au moins 12 caractères."
        elif len(mot_de_passe) > 128:
            erreur = "Le mot de passe ne peut pas dépasser 128 caractères."
        elif mot_de_passe != confirmation:
            erreur = "Les deux mots de passe ne correspondent pas."
        elif trouver_utilisateur(identifiant_normalise[1]):
            erreur = "Un compte utilise déjà cette adresse ou ce numéro."
        else:
            try:
                user_id = creer_utilisateur_en_base(
                    identifiant_normalise[1],
                    identifiant_normalise[0],
                    generate_password_hash(mot_de_passe),
                )
            except mysql.connector.IntegrityError:
                erreur = "Un compte utilise déjà cette adresse ou ce numéro."
            else:
                session.clear()
                session["administrateur"] = False
                session["utilisateur_id"] = user_id
                session["identifier"] = identifiant_normalise[1]
                session["csrf_token"] = secrets.token_urlsafe(32)
                session.permanent = True
                return redirect(url_for("accueil"))

    return render_template(
        "login.html",
        mode="inscription",
        erreur=erreur,
        identifiant=request.form.get("identifier", ""),
    ), 400 if request.method == "POST" and erreur else 200


@app.route("/logout", methods=["POST"])
@utilisateur_requis
def deconnexion():

    session.clear()

    return redirect(url_for("connexion"))


# ==========================================
# TABLEAU DE BORD
# ==========================================

@app.route("/")
@utilisateur_requis
def accueil():
    return render_template("index.html", active_page="accueil")


@app.route("/tickets")
@utilisateur_requis
def page_tickets():
    return render_template("tickets.html", active_page="tickets")


@app.route("/statistiques")
@utilisateur_requis
def page_statistiques():
    return render_template("statistiques.html", active_page="statistiques")


@app.route("/tickets/nouveau")
@utilisateur_requis
def page_nouveau_ticket():
    return render_template("nouveau_ticket.html", active_page="nouveau_ticket")


@app.route("/api/session")
@utilisateur_requis
def informations_session():

    return jsonify({
        "administrateur": administrateur_connecte(),
        "csrf_token": (
            "" if getattr(g, "identite_api", None) is not None
            else csrf_token()
        )
    })


# ==========================================
# LISTE ET RECHERCHE DES TICKETS
# ==========================================

@app.route("/api/tickets")
@utilisateur_requis
def liste_tickets():

    tickets = tickets_visibles()

    statut = request.args.get("statut", "")
    categorie = request.args.get("categorie", "")
    priorite = request.args.get("priorite", "")
    recherche = request.args.get("recherche", "").strip().casefold()

    if statut and statut not in STATUTS:
        return jsonify({"erreur": "Statut inconnu."}), 400

    if categorie and categorie not in CATEGORIES:
        return jsonify({"erreur": "Catégorie inconnue."}), 400

    if priorite and priorite not in PRIORITES:
        return jsonify({"erreur": "Priorité inconnue."}), 400

    if statut:
        tickets = [
            t for t in tickets if t["statut"] == statut
        ]

    if categorie:
        tickets = [
            t for t in tickets if t["categorie"] == categorie
        ]

    if priorite:
        tickets = [
            t for t in tickets if t["priorite"] == priorite
        ]

    if recherche:
        tickets = [
            t for t in tickets
            if recherche in t["titre"].casefold()
            or recherche in t["description"].casefold()
            or recherche in str(t["id"])
        ]

    tickets.sort(
        key=lambda t: t["id"],
        reverse=True
    )

    return jsonify(tickets)


# ==========================================
# CREATION D'UN TICKET
# ==========================================

@app.route("/api/tickets", methods=["POST"])
@utilisateur_requis
def creer_ticket():

    donnees = request.get_json(silent=True)

    if not isinstance(donnees, dict):
        return jsonify({
            "erreur": "Données JSON invalides."
        }), 400

    erreurs = valider_ticket(donnees)

    if erreurs:
        return jsonify({"erreurs": erreurs}), 400

    date = maintenant()

    ticket = {
        "titre": texte(donnees, "titre"),
        "description": texte(donnees, "description"),
        "categorie": donnees["categorie"],
        "priorite": donnees["priorite"],
        "statut": "ouvert",

        "date_creation": date,
        "date_modification": date,

        "historique": [
            {
                "action": "Création du ticket",
                "date": date
            }
        ]
    }

    if administrateur_connecte():
        ticket = ajouter_ticket_en_base(ticket)
    else:
        ticket = ajouter_ticket_en_base(
            ticket,
            utilisateur_id_connecte(),
        )

    return jsonify(ticket), 201


# ==========================================
# DETAIL D'UN TICKET
# ==========================================

@app.route("/api/tickets/<int:ticket_id>")
@utilisateur_requis
def detail_ticket(ticket_id):

    for ticket in tickets_visibles():

        if ticket["id"] == ticket_id:
            return jsonify(ticket)

    return jsonify({
        "erreur": "Ticket introuvable."
    }), 404


# ==========================================
# MODIFICATION D'UN TICKET
# ==========================================

@app.route("/api/tickets/<int:ticket_id>", methods=["PATCH"])
@administrateur_requis
def modifier_ticket(ticket_id):

    donnees = request.get_json(silent=True)

    if not isinstance(donnees, dict):
        return jsonify({
            "erreur": "Données JSON invalides."
        }), 400

    champs_modifiables = {
        "statut", "categorie", "priorite", "titre", "description"
    }

    if not donnees or set(donnees) - champs_modifiables:
        return jsonify({
            "erreur": "Requête vide ou contenant des champs inconnus."
        }), 400

    tickets = lire_tickets()

    for ticket in tickets:

        if ticket["id"] != ticket_id:
            continue

        modifications = []

        for champ, choix in (
            ("statut", STATUTS),
            ("categorie", CATEGORIES),
            ("priorite", PRIORITES)
        ):

            if champ in donnees:

                if donnees[champ] not in choix:
                    return jsonify({
                        "erreur": champ + " inconnu."
                    }), 400

                if ticket[champ] != donnees[champ]:
                    ticket[champ] = donnees[champ]
                    modifications.append(champ + " modifié")

        if "titre" in donnees or "description" in donnees:

            nouvelles_donnees = {
                "titre": donnees.get("titre", ticket["titre"]),
                "description": donnees.get(
                    "description", ticket["description"]
                ),
                "categorie": ticket["categorie"],
                "priorite": ticket["priorite"]
            }

            erreurs = valider_ticket(nouvelles_donnees)

            if erreurs:
                return jsonify({"erreurs": erreurs}), 400

            for champ in ("titre", "description"):
                if champ in donnees:
                    valeur = texte(nouvelles_donnees, champ)
                    if ticket[champ] != valeur:
                        ticket[champ] = valeur
                        modifications.append(champ + " modifié")

        if modifications:

            date = maintenant()

            ticket["date_modification"] = date

            ticket.setdefault("historique", []).append({
                "action": ", ".join(modifications),
                "date": date
            })

            enregistrer_ticket_en_base(ticket)

        return jsonify(ticket)

    return jsonify({
        "erreur": "Ticket introuvable."
    }), 404


# ==========================================
# SUPPRESSION D'UN TICKET
# ==========================================

@app.route("/api/tickets/<int:ticket_id>", methods=["DELETE"])
@administrateur_requis
def supprimer_ticket(ticket_id):

    if supprimer_ticket_en_base(ticket_id):
        return jsonify({
            "message": "Ticket supprimé."
        })

    return jsonify({
        "erreur": "Ticket introuvable."
    }), 404


# ==========================================
# STATISTIQUES
# ==========================================

@app.route("/api/statistiques")
@utilisateur_requis
def statistiques():

    tickets = tickets_visibles()

    return jsonify({

        "total": len(tickets),

        "ouverts": sum(
            t["statut"] == "ouvert" for t in tickets
        ),

        "en_cours": sum(
            t["statut"] == "en cours" for t in tickets
        ),

        "termines": sum(
            t["statut"] == "terminé" for t in tickets
        ),

        "priorites": {
            p: sum(
                t["priorite"] == p for t in tickets
            )
            for p in PRIORITES
        },

        "categories": {
            c: sum(
                t["categorie"] == c for t in tickets
            )
            for c in CATEGORIES
        }
    })


# ==========================================
# DEMARRAGE
# ==========================================

if __name__ == "__main__":
    app.run(debug=os.getenv("FLASK_DEBUG", "false").lower() == "true")
