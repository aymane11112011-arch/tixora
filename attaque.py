"""Teste le serveur comme un attaquant : on envoie des requêtes sans passer par la page.

Utilisation (le serveur doit tourner dans un autre terminal) :
    py attaque.py
    py attaque.py http://127.0.0.1:5000
"""
import json
import sys
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:5000"

VALIDE = {
    "titre": "Ticket de test",
    "description": "Une description correcte",
    "categorie": "bug",
    "priorite": "haute",
}


def envoyer(methode, chemin, corps=None, brut=None):
    """Envoie une requête et retourne (code HTTP, réponse sous forme de texte)."""
    if brut is not None:
        donnees = brut.encode("utf-8")
    elif corps is not None:
        donnees = json.dumps(corps).encode("utf-8")
    else:
        donnees = None
    requete = urllib.request.Request(
        BASE + chemin,
        data=donnees,
        method=methode,
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(requete) as reponse:
            return reponse.status, reponse.read().decode("utf-8")
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode("utf-8")


def variante(**changements):
    ticket = dict(VALIDE)
    ticket.update(changements)
    return ticket


# (description du test, méthode, chemin, corps, brut, code attendu)
TESTS = [
    ("ticket valide", "POST", "/api/tickets", VALIDE, None, 201),
    ("titre vide", "POST", "/api/tickets", variante(titre=""), None, 400),
    ("titre avec des espaces seulement", "POST", "/api/tickets", variante(titre="   "), None, 400),
    ("titre trop long (5000 caractères)", "POST", "/api/tickets", variante(titre="a" * 5000), None, 400),
    ("description vide", "POST", "/api/tickets", variante(description=""), None, 400),
    ("description trop longue (5000 caractères)", "POST", "/api/tickets", variante(description="a" * 5000), None, 400),
    ("catégorie inconnue", "POST", "/api/tickets", variante(categorie="piratage"), None, 400),
    ("priorité inconnue", "POST", "/api/tickets", variante(priorite="urgentissime"), None, 400),
    ("tous les champs faux", "POST", "/api/tickets", {"titre": "", "description": "", "categorie": "x", "priorite": "y"}, None, 400),
    ("titre qui n'est pas un texte (nombre)", "POST", "/api/tickets", variante(titre=12345), None, 400),
    ("corps qui n'est pas du JSON", "POST", "/api/tickets", None, "ceci n'est pas du json", 400),
    ("JSON qui est une liste", "POST", "/api/tickets", None, "[1, 2, 3]", 400),
    ("HTML dans le titre (doit être gardé comme du texte)", "POST", "/api/tickets", variante(titre="<b>test</b>"), None, 201),
    ("script dans la description (doit être gardé comme du texte)", "POST", "/api/tickets", variante(description="<script>alert('x')</script>"), None, 201),
    ("requête énorme (500 Ko)", "POST", "/api/tickets", variante(description="a" * 500_000), None, 413),
    ("PATCH avec un statut inconnu", "PATCH", "/api/tickets/1", {"statut": "hacké"}, None, 400),
    ("PATCH sur un ticket qui n'existe pas", "PATCH", "/api/tickets/99999", {"statut": "terminé"}, None, 404),
    ("GET avec un filtre inconnu", "GET", "/api/tickets?statut=nimporte", None, None, 400),
]

echecs = 0
for nom, methode, chemin, corps, brut, attendu in TESTS:
    code, reponse = envoyer(methode, chemin, corps, brut)
    ok = code == attendu
    echecs += not ok
    print(("OK    " if ok else "ECHEC ") + f"[{code}, attendu {attendu}] {nom}")
    if not ok:
        print("      réponse :", reponse[:200])

print()
print("Tout est bon." if echecs == 0 else f"{echecs} test(s) en échec.")