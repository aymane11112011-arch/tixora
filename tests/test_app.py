import copy
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

os.environ.setdefault("SECRET_KEY", "test-secret-key-for-unit-tests")
os.environ.setdefault("ADMIN_USERNAME", "test-admin")
os.environ.setdefault("ADMIN_PASSWORD", "test-password")
os.environ.setdefault("MYSQL_USER", "test-db-user")
os.environ.setdefault("MYSQL_PASSWORD", "test-db-password")

import app as application
from scripts.build_pages import build_pages


class ApplicationTests(unittest.TestCase):
    def setUp(self):
        application.limiter.reset()
        self.tickets = {}
        self.prochain_id = 1
        self.proprietaires = {}
        self.utilisateurs = {}
        self.prochain_utilisateur_id = 1
        self.client = application.app.test_client()

        for nom, methode in (
            ("lire_tickets", self.lire_tickets),
            ("ajouter_ticket_en_base", self.ajouter_ticket),
            ("creer_utilisateur_en_base", self.creer_utilisateur),
            ("trouver_utilisateur", self.trouver_utilisateur),
            ("enregistrer_ticket_en_base", self.enregistrer_ticket),
            ("supprimer_ticket_en_base", self.supprimer_ticket),
        ):
            correctif = patch.object(application, nom, side_effect=methode)
            correctif.start()
            self.addCleanup(correctif.stop)

    def lire_tickets(self, user_id=None):
        tickets = sorted(
            (copy.deepcopy(ticket) for ticket in self.tickets.values()),
            key=lambda ticket: ticket["id"],
            reverse=True,
        )
        if user_id is not None:
            tickets = [
                ticket for ticket in tickets
                if self.proprietaires.get(ticket["id"]) == user_id
            ]
        return tickets

    def ajouter_ticket(self, ticket, user_id=None):
        ticket = copy.deepcopy(ticket)
        ticket["id"] = self.prochain_id
        self.prochain_id += 1
        self.tickets[ticket["id"]] = ticket
        if user_id is not None:
            self.proprietaires[ticket["id"]] = user_id
        return copy.deepcopy(ticket)

    def creer_utilisateur(self, identifiant, type_identifiant, mot_de_passe_hash):
        user_id = self.prochain_utilisateur_id
        self.prochain_utilisateur_id += 1
        self.utilisateurs[identifiant] = {
            "id": user_id,
            "identifier": identifiant,
            "identifier_type": type_identifiant,
            "password_hash": mot_de_passe_hash,
        }
        return user_id

    def trouver_utilisateur(self, identifiant):
        utilisateur = self.utilisateurs.get(identifiant)
        return copy.deepcopy(utilisateur) if utilisateur else None

    def enregistrer_ticket(self, ticket):
        self.tickets[ticket["id"]] = copy.deepcopy(ticket)

    def supprimer_ticket(self, ticket_id):
        self.proprietaires.pop(ticket_id, None)
        return self.tickets.pop(ticket_id, None) is not None

    def connecter(self):
        page = self.client.get("/login")
        self.assertEqual(page.status_code, 200)

        with self.client.session_transaction() as session:
            jeton_formulaire = session["csrf_token"]

        reponse = self.client.post("/login", data={
            "username": application.admin_username,
            "password": application.admin_password,
            "csrf_token": jeton_formulaire,
        })
        self.assertEqual(reponse.status_code, 302)

        session = self.client.get("/api/session")
        self.assertEqual(session.status_code, 200)
        return {"X-CSRF-Token": session.get_json()["csrf_token"]}

    def test_dashboard_is_available_after_login(self):
        non_connecte = self.client.get("/")
        self.assertEqual(non_connecte.status_code, 302)

        self.connecter()
        tableau = self.client.get("/")

        self.assertEqual(tableau.status_code, 200)
        self.assertIn(b'id="stat-total"', tableau.data)
        self.assertIn(b'aria-label="Navigation principale"', tableau.data)
        self.assertIn(b'href="/tickets"', tableau.data)
        self.assertIn(b'href="/statistiques"', tableau.data)
        self.assertIn(b'href="/tickets/nouveau"', tableau.data)
        self.assertIn(b"script.js", tableau.data)

    def test_user_registration_is_private_and_read_only(self):
        page = self.client.get("/inscription")
        self.assertEqual(page.status_code, 200)

        with self.client.session_transaction() as session:
            jeton = session["csrf_token"]

        mot_de_passe = "mot-de-passe-de-test-2026"
        inscription = self.client.post("/inscription", data={
            "identifier": "  Aymane.Test@Example.com ",
            "password": mot_de_passe,
            "confirm_password": mot_de_passe,
            "csrf_token": jeton,
        })
        self.assertEqual(inscription.status_code, 302)

        with self.client.session_transaction() as session:
            user_id = session["utilisateur_id"]
            self.assertFalse(session["administrateur"])

        jetons = self.client.get("/api/session").get_json()
        self.assertFalse(jetons["administrateur"])
        headers = {"X-CSRF-Token": jetons["csrf_token"]}

        creation = self.client.post(
            "/api/tickets",
            json={
                "titre": "Demande privée",
                "description": "Description réservée à son auteur.",
                "categorie": "question",
                "priorite": "moyenne",
            },
            headers=headers,
        )
        self.assertEqual(creation.status_code, 201)
        ticket = creation.get_json()
        self.assertEqual(self.proprietaires[ticket["id"]], user_id)
        self.assertNotEqual(
            self.utilisateurs["aymane.test@example.com"]["password_hash"],
            mot_de_passe,
        )

        self.ajouter_ticket({
            "titre": "Ticket d’un autre utilisateur",
            "description": "Privé",
            "categorie": "bug",
            "priorite": "basse",
            "statut": "ouvert",
            "date_creation": "2026-01-01T10:00:00",
            "date_modification": "2026-01-01T10:00:00",
            "historique": [],
        }, user_id=999)

        tickets = self.client.get("/api/tickets")
        self.assertEqual(
            [item["id"] for item in tickets.get_json()],
            [ticket["id"]],
        )
        ticket_autre = self.prochain_id - 1
        self.assertEqual(
            self.client.get(f"/api/tickets/{ticket_autre}").status_code,
            404,
        )
        modification_interdite = self.client.patch(
            f"/api/tickets/{ticket['id']}",
            json={"statut": "terminé"},
            headers=headers,
        )
        self.assertEqual(modification_interdite.status_code, 401)
        suppression_interdite = self.client.delete(
            f"/api/tickets/{ticket['id']}",
            headers=headers,
        )
        self.assertEqual(suppression_interdite.status_code, 401)

        with self.client.session_transaction() as session:
            session.clear()
        page_connexion = self.client.get("/login")
        self.assertEqual(page_connexion.status_code, 200)
        with self.client.session_transaction() as session:
            jeton_connexion = session["csrf_token"]
        connexion = self.client.post("/login", data={
            "identifier": "aymane.test@example.com",
            "password": mot_de_passe,
            "csrf_token": jeton_connexion,
        })
        self.assertEqual(connexion.status_code, 302)

    def test_phone_number_can_be_used_to_register_and_login(self):
        page = self.client.get("/inscription")
        self.assertEqual(page.status_code, 200)

        with self.client.session_transaction() as session:
            jeton = session["csrf_token"]

        mot_de_passe = "telephone-test-passe-long"
        inscription = self.client.post("/inscription", data={
            "identifier": "+33 (6) 12-34-56-78",
            "password": mot_de_passe,
            "confirm_password": mot_de_passe,
            "csrf_token": jeton,
        })
        self.assertEqual(inscription.status_code, 302)
        utilisateur = self.utilisateurs["+33612345678"]
        self.assertEqual(utilisateur["identifier_type"], "telephone")

        with self.client.session_transaction() as session:
            session.clear()
        self.client.get("/login")
        with self.client.session_transaction() as session:
            jeton_connexion = session["csrf_token"]
        connexion = self.client.post("/login", data={
            "identifier": "+33 6 12 34 56 78",
            "password": mot_de_passe,
            "csrf_token": jeton_connexion,
        })
        self.assertEqual(connexion.status_code, 302)

    def test_registration_rejects_mismatched_passwords(self):
        self.client.get("/inscription")
        with self.client.session_transaction() as session:
            jeton = session["csrf_token"]

        reponse = self.client.post("/inscription", data={
            "identifier": "personne@example.com",
            "password": "un-mot-de-passe-valide",
            "confirm_password": "un-autre-mot-de-passe",
            "csrf_token": jeton,
        })

        self.assertEqual(reponse.status_code, 400)
        self.assertIn(b"Les deux mots de passe ne correspondent pas", reponse.data)
        self.assertEqual(self.utilisateurs, {})

    def test_admin_can_delete_ticket(self):
        jetons = self.connecter()
        creation = self.client.post(
            "/api/tickets",
            json={
                "titre": "À supprimer",
                "description": "Ticket de test",
                "categorie": "bug",
                "priorite": "basse",
            },
            headers=jetons,
        )
        ticket_id = creation.get_json()["id"]

        suppression = self.client.delete(
            f"/api/tickets/{ticket_id}",
            headers=jetons,
        )

        self.assertEqual(suppression.status_code, 200)
        self.assertEqual(self.client.get("/api/tickets").get_json(), [])

    def test_api_token_authenticates_admin_without_csrf_cookie(self):
        connexion = self.client.post(
            "/api/auth/login",
            json={
                "identifier": application.admin_username,
                "password": application.admin_password,
            },
        )

        self.assertEqual(connexion.status_code, 200)
        jeton = connexion.get_json()["token"]
        headers = {"Authorization": "Bearer " + jeton}
        session = self.client.get("/api/session", headers=headers)
        self.assertEqual(session.status_code, 200)
        self.assertTrue(session.get_json()["administrateur"])
        self.assertEqual(session.get_json()["csrf_token"], "")

        creation = self.client.post(
            "/api/tickets",
            json={
                "titre": "Ticket via l’API",
                "description": "Jeton d’accès",
                "categorie": "question",
                "priorite": "moyenne",
            },
            headers=headers,
        )
        self.assertEqual(creation.status_code, 201)

        sans_jeton = self.client.get(
            "/api/tickets",
            headers={"Authorization": "Bearer invalide"},
        )
        self.assertEqual(sans_jeton.status_code, 401)

        with patch.object(application, "API_TOKEN_LIFETIME", -1):
            expire = self.client.get("/api/session", headers=headers)
        self.assertEqual(expire.status_code, 401)

    def test_api_registration_issues_private_user_token(self):
        inscription = self.client.post(
            "/api/auth/register",
            json={
                "identifier": "personne@example.com",
                "password": "un-mot-de-passe-valide",
                "confirm_password": "un-mot-de-passe-valide",
            },
        )

        self.assertEqual(inscription.status_code, 201)
        headers = {
            "Authorization": "Bearer " + inscription.get_json()["token"]
        }
        creation = self.client.post(
            "/api/tickets",
            json={
                "titre": "Ticket privé",
                "description": "Créé depuis GitHub Pages",
                "categorie": "bug",
                "priorite": "basse",
            },
            headers=headers,
        )

        self.assertEqual(creation.status_code, 201)
        ticket = creation.get_json()
        self.assertEqual(self.proprietaires[ticket["id"]], 1)
        modification_interdite = self.client.patch(
            f"/api/tickets/{ticket['id']}",
            json={"statut": "terminé"},
            headers=headers,
        )
        self.assertEqual(modification_interdite.status_code, 401)

    def test_api_cors_allows_only_the_configured_pages_origin(self):
        with patch.dict(
            os.environ,
            {"FRONTEND_ORIGINS": "https://mon-compte.github.io"},
        ):
            autorisee = self.client.options(
                "/api/auth/login",
                headers={
                    "Origin": "https://mon-compte.github.io",
                    "Access-Control-Request-Method": "POST",
                    "Access-Control-Request-Headers": "content-type",
                },
            )
            refusee = self.client.options(
                "/api/auth/login",
                headers={
                    "Origin": "https://autre-site.example",
                    "Access-Control-Request-Method": "POST",
                },
            )

        self.assertEqual(autorisee.status_code, 204)
        self.assertEqual(
            autorisee.headers.get("Access-Control-Allow-Origin"),
            "https://mon-compte.github.io",
        )
        self.assertNotIn(
            "Access-Control-Allow-Origin",
            refusee.headers,
        )
        self.assertNotIn(
            "Access-Control-Allow-Credentials",
            autorisee.headers,
        )

    def test_pages_build_creates_relative_static_pages_for_api(self):
        with tempfile.TemporaryDirectory() as dossier:
            build_pages("https://api.example.com", dossier)

            index = (Path(dossier) / "index.html").read_text(
                encoding="utf-8"
            )
            inscription = (Path(dossier) / "inscription.html").read_text(
                encoding="utf-8"
            )

            self.assertIn('href="tickets.html"', index)
            self.assertIn('src="static/api.js"', index)
            self.assertIn(
                'window.TIXORA_API_URL = "https://api.example.com"',
                index,
            )
            self.assertIn('data-auth-mode="inscription"', inscription)
            self.assertNotIn("{{", index)
            self.assertTrue((Path(dossier) / "static" / "auth.js").exists())
            self.assertTrue((Path(dossier) / ".nojekyll").exists())
            self.assertFalse((Path(dossier) / "static" / "attaque.py").exists())

    def test_pages_build_rejects_non_https_or_path_based_api_urls(self):
        for adresse in (
            "http://api.example.com",
            "https://api.example.com/backend",
        ):
            with self.subTest(adresse=adresse):
                with self.assertRaises(ValueError):
                    build_pages(adresse, "build/test-pages-invalid")

    def test_navigation_opens_distinct_ticket_pages(self):
        pages = ("/tickets", "/statistiques", "/tickets/nouveau")
        for chemin in pages:
            self.assertEqual(self.client.get(chemin).status_code, 302)

        self.connecter()

        tickets = self.client.get("/tickets")
        statistiques = self.client.get("/statistiques")
        nouveau_ticket = self.client.get("/tickets/nouveau")

        self.assertEqual(tickets.status_code, 200)
        self.assertIn(b'id="liste"', tickets.data)
        self.assertNotIn(b'id="graphique-statistiques"', tickets.data)

        self.assertEqual(statistiques.status_code, 200)
        self.assertIn(b'id="graphique-statistiques"', statistiques.data)
        self.assertIn(b'id="pourcentage-ouvert"', statistiques.data)
        self.assertIn(b'id="barre-ouvert"', statistiques.data)
        self.assertIn(b'role="progressbar"', statistiques.data)

        self.assertEqual(nouveau_ticket.status_code, 200)
        self.assertIn(b'id="formulaire"', nouveau_ticket.data)
        self.assertIn(b'id="compteur-titre"', nouveau_ticket.data)
        self.assertIn(b'id="compteur-description"', nouveau_ticket.data)
        self.assertIn(b'id="aide-priorite"', nouveau_ticket.data)
        self.assertIn(b"panneau-conseils", nouveau_ticket.data)
        self.assertNotIn(b'id="liste"', nouveau_ticket.data)

    def test_ticket_updates_require_valid_fields_and_csrf(self):
        jetons = self.connecter()
        ticket = {
            "titre": "Ticket de test",
            "description": "Description de test",
            "categorie": "bug",
            "priorite": "moyenne",
        }

        sans_jeton = self.client.post("/api/tickets", json=ticket)
        self.assertEqual(sans_jeton.status_code, 403)

        creation = self.client.post(
            "/api/tickets", json=ticket, headers=jetons
        )
        self.assertEqual(creation.status_code, 201)
        ticket_initial = creation.get_json()
        ticket_id = ticket_initial["id"]

        inconnu = self.client.patch(
            f"/api/tickets/{ticket_id}",
            json={"statuz": "terminé"},
            headers=jetons,
        )
        vide = self.client.patch(
            f"/api/tickets/{ticket_id}", json={}, headers=jetons
        )
        self.assertEqual(inconnu.status_code, 400)
        self.assertEqual(vide.status_code, 400)

        sans_changement = self.client.patch(
            f"/api/tickets/{ticket_id}",
            json={"titre": ticket_initial["titre"]},
            headers=jetons,
        )
        self.assertEqual(sans_changement.status_code, 200)
        self.assertEqual(
            sans_changement.get_json()["date_modification"],
            ticket_initial["date_modification"],
        )
        self.assertEqual(
            sans_changement.get_json()["historique"],
            ticket_initial["historique"],
        )

        modification = self.client.patch(
            f"/api/tickets/{ticket_id}",
            json={"statut": "en cours"},
            headers=jetons,
        )
        self.assertEqual(modification.status_code, 200)
        self.assertEqual(modification.get_json()["statut"], "en cours")


class DatabaseInitializationTests(unittest.TestCase):
    def test_imports_existing_json_tickets_once(self):
        class FakeCursor:
            def __init__(self):
                self.rows = []
                self.result = None

            def execute(self, query, parameters=None):
                compact_query = " ".join(query.split())
                if "SELECT migration_key FROM ticketflow_migrations" in compact_query:
                    self.result = None
                elif compact_query == "SELECT COUNT(*) FROM tickets":
                    self.result = (0,)
                elif compact_query.startswith("INSERT INTO tickets"):
                    self.rows.append(parameters)

            def fetchone(self):
                result = self.result
                self.result = None
                return result

            def close(self):
                pass

        class FakeConnection:
            def __init__(self):
                self.fake_cursor = FakeCursor()
                self.committed = False

            def cursor(self):
                return self.fake_cursor

            def commit(self):
                self.committed = True

            def rollback(self):
                pass

            def close(self):
                pass

        ticket = {
            "id": 7,
            "titre": "Ancien ticket",
            "description": "À conserver",
            "categorie": "bug",
            "priorite": "haute",
            "statut": "ouvert",
            "date_creation": "2026-01-01T10:00:00",
        }

        with tempfile.TemporaryDirectory() as dossier:
            fichier_json = Path(dossier) / "tickets.json"
            fichier_json.write_text(
                json.dumps([ticket]),
                encoding="utf-8",
            )
            connexion = FakeConnection()

            with patch.object(application, "FICHIER_JSON", fichier_json):
                with patch.object(
                    application,
                    "_connecter_mysql",
                    return_value=connexion,
                ):
                    with patch.object(application, "_base_initialisee", False):
                        application.initialiser_base()

            self.assertTrue(connexion.committed)
            self.assertEqual(len(connexion.fake_cursor.rows), 1)
            self.assertEqual(connexion.fake_cursor.rows[0][0], 7)
            self.assertEqual(
                json.loads(connexion.fake_cursor.rows[0][-1]),
                [],
            )


if __name__ == "__main__":
    unittest.main()
