(() => {
  const formulaire = document.getElementById("auth-form");

  function afficherErreur(message) {
    const element = document.getElementById("auth-error");
    if (!element) {
      return;
    }

    element.dataset.i18nError = message;
    element.textContent = window.tixoraI18n.traduire(message);
    element.hidden = false;
  }

  if (formulaire) {
    formulaire.addEventListener("submit", async evenement => {
      evenement.preventDefault();

      const bouton = formulaire.querySelector('button[type="submit"]');
      const mode = formulaire.dataset.authMode;
      const inscription = mode === "inscription";
      const identifiant = formulaire.elements.identifier.value;
      const motDePasse = formulaire.elements.password.value;
      const donnees = {
        identifier: identifiant,
        password: motDePasse
      };

      if (inscription) {
        donnees.confirm_password =
          formulaire.elements.confirm_password.value;
      }

      bouton.disabled = true;
      try {
        const reponse = await window.tixoraApiFetch(
          inscription ? "/api/auth/register" : "/api/auth/login",
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(donnees)
          }
        );
        let resultat;
        try {
          resultat = await reponse.json();
        } catch {
          throw new Error("Réponse invalide du serveur.");
        }

        if (!reponse.ok) {
          throw new Error(resultat.erreur || "Connexion impossible.");
        }

        if (typeof resultat.token !== "string" || !resultat.token) {
          throw new Error("Jeton d’accès absent de la réponse.");
        }

        window.sessionStorage.setItem(
          "tixora_access_token",
          resultat.token
        );
        window.location.assign("index.html");
      } catch (erreur) {
        afficherErreur(
          erreur instanceof Error
            ? erreur.message
            : "Erreur inattendue."
        );
      } finally {
        bouton.disabled = false;
      }
    });
  }

  const formulaireDeconnexion = document.querySelector("form.deconnexion");
  if (formulaireDeconnexion) {
    formulaireDeconnexion.addEventListener("submit", evenement => {
      evenement.preventDefault();
      window.tixoraClearApiToken();
      window.location.assign("login.html");
    });
  }
})();
