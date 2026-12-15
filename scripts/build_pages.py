import json
import shutil
from pathlib import Path
from urllib.parse import urlencode, urlsplit

from jinja2 import Environment, FileSystemLoader, select_autoescape


ROOT = Path(__file__).resolve().parents[1]
TEMPLATE_DIR = ROOT / "templates"
STATIC_DIR = ROOT / "static"
OUTPUT_DIR = ROOT / "build" / "pages"

ROUTES = {
    "accueil": "index.html",
    "page_tickets": "tickets.html",
    "page_statistiques": "statistiques.html",
    "page_nouveau_ticket": "nouveau_ticket.html",
    "connexion": "login.html",
    "inscription": "inscription.html",
    "deconnexion": "#deconnexion",
}


def _verifier_api_url(api_base_url):
    adresse = urlsplit(api_base_url)
    if (
        adresse.scheme != "https"
        or not adresse.netloc
        or adresse.path not in ("", "/")
        or adresse.username
        or adresse.password
        or adresse.query
        or adresse.fragment
    ):
        raise ValueError(
            "API_BASE_URL doit être une URL HTTPS publique, sans identifiants."
        )


def _url_for(endpoint, **valeurs):
    if endpoint == "static":
        chemin = "static/" + valeurs.pop("filename")
    elif endpoint in ROUTES:
        chemin = ROUTES[endpoint]
    else:
        raise ValueError("Route Jinja non prise en charge : " + endpoint)

    requete = urlencode(valeurs)
    return chemin + ("?" + requete if requete else "")


def build_pages(api_base_url, output_dir=OUTPUT_DIR):
    api_base_url = api_base_url.strip().rstrip("/")
    _verifier_api_url(api_base_url)

    environnement = Environment(
        loader=FileSystemLoader(str(TEMPLATE_DIR)),
        autoescape=select_autoescape(("html",)),
    )
    contexte_commun = {
        "url_for": _url_for,
        "csrf_token": lambda: "",
        "session": {"administrateur": False},
    }
    pages = (
        ("index.html", "index.html", {"active_page": "accueil"}),
        ("tickets.html", "tickets.html", {"active_page": "tickets"}),
        (
            "statistiques.html",
            "statistiques.html",
            {"active_page": "statistiques"},
        ),
        (
            "nouveau_ticket.html",
            "nouveau_ticket.html",
            {"active_page": "nouveau_ticket"},
        ),
        (
            "login.html",
            "login.html",
            {
                "mode": "connexion",
                "inscription_reussie": False,
                "erreur": None,
                "identifiant": "",
            },
        ),
        (
            "inscription.html",
            "login.html",
            {
                "mode": "inscription",
                "inscription_reussie": False,
                "erreur": None,
                "identifiant": "",
            },
        ),
    )
    sortie = Path(output_dir)
    sortie.mkdir(parents=True, exist_ok=True)
    (sortie / ".nojekyll").write_text("", encoding="utf-8")

    for nom_sortie, modele, contexte in pages:
        contenu = environnement.get_template(modele).render(
            **contexte_commun,
            **contexte,
        )
        configuration = (
            "<script>"
            "window.TIXORA_API_URL = "
            + json.dumps(api_base_url).replace("<", "\\u003c")
            + "; window.TIXORA_LOGIN_URL = \"login.html\";"
            "</script>"
        )
        contenu = contenu.replace("</head>", configuration + "</head>", 1)

        if nom_sortie in ("login.html", "inscription.html"):
            contenu = contenu.replace(
                "</body>",
                '<script src="static/auth.js" defer></script></body>',
                1,
            )

        (sortie / nom_sortie).write_text(contenu, encoding="utf-8")

    dossier_static_sortie = sortie / "static"
    dossier_static_sortie.mkdir(exist_ok=True)
    for fichier in STATIC_DIR.iterdir():
        if fichier.is_file() and fichier.suffix.lower() != ".py":
            shutil.copy2(fichier, dossier_static_sortie / fichier.name)


if __name__ == "__main__":
    import os

    adresse_api = os.getenv("API_BASE_URL", "")
    if not adresse_api:
        raise SystemExit(
            "Définissez API_BASE_URL avec l’URL publique HTTPS de l’API."
        )
    build_pages(adresse_api)
