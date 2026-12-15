# Tixora

Application Flask de gestion de tickets.

## Pages de l’application

- `/` : vue d’ensemble et compteurs des tickets.
- `/tickets` : liste des tickets et filtre par statut.
- `/statistiques` : graphique circulaire et pourcentages calculés depuis les tickets.
- `/tickets/nouveau` : formulaire de création d’un ticket.
- `/inscription` : création d’un compte utilisateur.

L’interface peut être affichée en français, anglais, espagnol, arabe, allemand,
italien, portugais, chinois simplifié, hindi, japonais, russe ou turc. Le choix
est conservé dans le navigateur. Les textes saisis dans les tickets ne sont pas
traduits et aucune donnée n’est envoyée à un service externe de traduction.

L’administrateur conserve ses identifiants configurés dans `.env`. Les autres
utilisateurs peuvent créer un compte avec une adresse e-mail ou un numéro de
téléphone et un mot de passe d’au moins 12 caractères. Les mots de passe sont
stockés sous forme hachée. Aucun code de vérification e-mail/SMS n’est envoyé.
Chaque utilisateur ne voit que ses propres tickets ; l’administrateur voit
tous les tickets et peut modifier leur statut ou les supprimer. Les tickets
déjà présents avant la création des comptes restent visibles par
l’administrateur uniquement.

Les tables `users` et `ticket_owners` sont créées automatiquement au démarrage.

## Installation

1. Installez Python.
2. Créez un environnement virtuel et installez les dépendances :

   ```powershell
   py -m venv .venv
   .venv\Scripts\Activate.ps1
   py -m pip install -r requirements.txt
   ```

3. Copiez `.env.example` vers `.env` et définissez les variables. Générez une
   clé secrète avec `py -c "import secrets; print(secrets.token_hex(32))"`.
   Le fichier `.env` est ignoré par Git : ne le partagez pas et ne le publiez
   pas. En production HTTPS, utilisez `COOKIE_SECURE=true`.
4. Dans MySQL, créez un compte applicatif (remplacez le texte entre guillemets
   par un mot de passe que vous choisissez) et donnez-lui accès à la base.
   Dans la console MySQL, après `USE ticketflow;`, exécutez :

   ```sql
   CREATE USER 'ticketflow_app'@'localhost'
     IDENTIFIED BY 'REMPLACER_PAR_UN_MOT_DE_PASSE_LONG';
   GRANT SELECT, INSERT, UPDATE, DELETE, CREATE
     ON ticketflow.* TO 'ticketflow_app'@'localhost';
   ```

   Reportez le même mot de passe dans `MYSQL_PASSWORD` du fichier `.env`, avec
   `MYSQL_USER=ticketflow_app` et `MYSQL_DATABASE=ticketflow`.
   L'application crée automatiquement sa table et importe les tickets de
   `data/tickets.json` une seule fois si la base est vide.
5. Lancez l'application avec `py app.py` ou `lancer.bat`, puis ouvrez
   `http://127.0.0.1:5000/login`.

Le mode debug est désactivé par défaut. Pour le développement local seulement,
définissez `FLASK_DEBUG=true`.

## Tests

Depuis la racine du projet, exécutez :

```powershell
py -m unittest discover -s tests
```

## Déploiement GitHub Pages et Railway

GitHub Pages héberge uniquement l’interface statique. L’API Flask et la base
MySQL doivent rester sur Railway ; les identifiants MySQL ne sont jamais
envoyés au navigateur. Les jetons d’accès API expirent après 30 minutes et
sont conservés dans l’onglet du navigateur jusqu’à sa fermeture.

1. Publiez le dépôt sur GitHub et créez un projet Railway depuis ce dépôt.
   Ajoutez un service MySQL au même projet et reliez-le au service Flask.
2. Dans le service Flask Railway, définissez `SECRET_KEY`,
   `ADMIN_USERNAME`, `ADMIN_PASSWORD`, `COOKIE_SECURE=true` et
   `FRONTEND_ORIGINS`. Générez une clé secrète distincte de celle du
   développement. Pour `FRONTEND_ORIGINS`,
   indiquez l’origine Pages, par exemple `https://mon-compte.github.io`
   (sans le nom du dépôt ni `/` final). Ne mettez pas ces secrets dans GitHub.
3. Configurez les variables du service Flask avec celles du service MySQL :
   `MYSQLHOST`, `MYSQLPORT`, `MYSQLUSER`, `MYSQLPASSWORD` et `MYSQLDATABASE`.
   L’application reconnaît ces noms Railway, ou les noms `MYSQL_HOST`,
   `MYSQL_PORT`, `MYSQL_USER`, `MYSQL_PASSWORD` et `MYSQL_DATABASE` utilisés
   en local. Activez un domaine public HTTPS pour le service Flask.
4. Dans GitHub, ajoutez la variable de dépôt `API_BASE_URL` contenant l’URL
   HTTPS publique de Flask, par exemple `https://mon-api.up.railway.app`.
   Ce n’est pas un secret. Dans **Settings > Pages**, choisissez **GitHub
   Actions** comme source de déploiement.
5. Poussez les changements sur la branche `main` ou `master` (ou adaptez
   `.github/workflows/deploy-pages.yml` à votre branche). Le workflow construit
   les pages HTML depuis les modèles Flask puis les publie. Le serveur local
   Windows peut toujours être lancé avec `lancer.bat`.

Les appels du navigateur utilisent l’API Railway avec un jeton Bearer ; aucune
session cookie inter-domaines n’est requise. En cas d’expiration du jeton,
l’utilisateur est renvoyé vers la page de connexion.