# Tixora (Static + Supabase)

Application de gestion de tickets 100 % statique, hébergée sur **GitHub Pages** et connectée à **Supabase** (Auth + PostgreSQL + RLS).

## Architecture

- `web/` : pages HTML statiques (`login.html`, `inscription.html`, `index.html`, `tickets.html`, `statistiques.html`, `nouveau_ticket.html`)
- `web/assets/js/config.js` : configuration injectée par le build (`SUPABASE_URL`, `SUPABASE_ANON_KEY`)
- `web/assets/js/supabase-client.js` : client Supabase unique + garde d'authentification
- `web/assets/js/auth-page.js` : connexion / inscription (aucun `POST` natif vers `.html`, donc zéro erreur 405)
- `web/assets/js/tickets-service.js` : CRUD tickets et calcul des statistiques
- `web/assets/css/style.css` : styles Tixora (vous pouvez remplacer par votre `static/style.css` existant)
- `supabase/migrations/001_init.sql` : schéma `profiles` + `tickets`, trigger et politiques RLS
- `scripts/build_pages.py` : build statique vers `build/pages/`
- `.github/workflows/deploy-pages.yml` : déploiement GitHub Pages (`upload-pages-artifact@v4`)

## Mise en place

1. **Supabase**
   - Créez un projet Supabase.
   - Ouvrez **SQL Editor** et exécutez `supabase/migrations/001_init.sql`.
   - Récupérez `Project URL` et `anon public key` dans **Project Settings > API**.
2. **GitHub**
   - Dans **Settings > Secrets and variables > Actions > Variables**, ajoutez :
     - `SUPABASE_URL`
     - `SUPABASE_ANON_KEY`
   - Dans **Settings > Pages > Build and deployment > Source**, choisissez **GitHub Actions**.
3. **Passer un compte en administrateur**
   - Inscrivez-vous depuis `inscription.html`, puis exécutez dans SQL Editor :
   ```sql
   update public.profiles
   set role = 'admin'
   where email = 'votre-email@exemple.com';