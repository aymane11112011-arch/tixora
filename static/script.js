const STATUTS = ["ouvert", "en cours", "terminé"];
const CHAMPS = ["titre", "description", "categorie", "priorite"];
const traduire = (texte, variables) =>
  window.tixoraI18n.traduire(texte, variables);
const AIDES_PRIORITE = {
  basse: "Demande non bloquante, sans impact important sur le travail.",
  moyenne: "Priorité standard, adaptée à la plupart des demandes.",
  haute: "Problème bloquant ou impactant fortement l’activité."
};

const formulaire = document.getElementById("formulaire");
const liste = document.getElementById("liste");
const filtre = document.getElementById("filtre");
const erreur = document.getElementById("erreur");
const graphiqueStatistiques = document.getElementById("graphique-statistiques");
const confirmation = document.getElementById("confirmation");

let jetonCSRF = "";
let estAdministrateur = false;

async function lireJson(reponse, messageErreur) {
  try {
    return await reponse.json();
  } catch {
    throw new Error(messageErreur);
  }
}

function signalerErreur(erreurRecue) {
  const messageSource = erreurRecue instanceof Error
    ? erreurRecue.message
    : "Erreur inattendue.";
  const message = traduire(messageSource);

  if (erreur) {
    erreur.dataset.i18nError = messageSource;
    erreur.textContent = message;
  } else {
    console.error(message);
  }
}

async function chargerSession() {
  const reponse = await window.tixoraApiFetch("/api/session");

  if (!reponse.ok) {
    if (reponse.status === 401) {
      window.location.assign(window.tixoraLoginUrl);
      return false;
    }
    throw new Error("Impossible de vérifier la session administrateur.");
  }

  const donnees = await lireJson(
    reponse,
    "Réponse de session invalide."
  );

  if (
    typeof donnees.csrf_token !== "string" ||
    (!window.tixoraApiToken() && !donnees.csrf_token)
  ) {
    throw new Error("Jeton de sécurité absent de la session.");
  }

  if (typeof donnees.administrateur !== "boolean") {
    throw new Error("Rôle utilisateur absent de la session.");
  }

  jetonCSRF = donnees.csrf_token || "";
  estAdministrateur = donnees.administrateur;

  const profil = document.querySelector(".profil-administrateur");
  if (profil) {
    profil.textContent = traduire(
      estAdministrateur ? "Administrateur" : "Mon compte"
    );
  }

  return true;
}

function entetesSecurisees() {
  const entetes = { "Content-Type": "application/json" };
  if (jetonCSRF) {
    entetes["X-CSRF-Token"] = jetonCSRF;
  }
  return entetes;
}

function calculerPourcentages(comptes, total) {
  if (total === 0) {
    return [0, 0, 0];
  }

  return comptes.map(compte => compte / total * 100);
}

function formaterPourcentage(valeur) {
  const locale = window.tixoraI18n.locale();
  return `${new Intl.NumberFormat(locale, {
    minimumFractionDigits: 2,
    maximumFractionDigits: 2
  }).format(valeur)} %`;
}

function actualiserCompteursCaracteres() {
  for (const champ of document.querySelectorAll("[data-compteur]")) {
    const compteur = document.getElementById(champ.dataset.compteur);
    if (compteur) {
      compteur.textContent = `${champ.value.length} / ${champ.maxLength}`;
    }
  }
}

function actualiserAidePriorite() {
  const priorite = document.getElementById("priorite");
  const aide = document.getElementById("aide-priorite");
  if (priorite && aide && AIDES_PRIORITE[priorite.value]) {
    aide.textContent = traduire(AIDES_PRIORITE[priorite.value]);
  }
}

function initialiserAidesFormulaire() {
  for (const champ of document.querySelectorAll("[data-compteur]")) {
    champ.addEventListener("input", actualiserCompteursCaracteres);
  }

  const priorite = document.getElementById("priorite");
  if (priorite) {
    priorite.addEventListener("change", actualiserAidePriorite);
  }

  actualiserCompteursCaracteres();
  actualiserAidePriorite();
}

function actualiserStatistiques(tickets) {
  const total = tickets.length;
  const comptes = STATUTS.map(
    statut => tickets.filter(ticket => ticket.statut === statut).length
  );
  const pourcentages = calculerPourcentages(comptes, total);

  const compteurs = [
    ["stat-ouvert", comptes[0]],
    ["stat-cours", comptes[1]],
    ["stat-termine", comptes[2]],
    ["nombre-ouvert", comptes[0]],
    ["nombre-cours", comptes[1]],
    ["nombre-termine", comptes[2]],
    ["total-statistiques", total],
    ["stat-total", total]
  ];

  for (const [id, valeur] of compteurs) {
    const element = document.getElementById(id);
    if (element) {
      element.textContent = new Intl.NumberFormat(
        window.tixoraI18n.locale()
      ).format(valeur);
    }
  }

  const elementsPourcentages = [
    ["pourcentage-ouvert", pourcentages[0]],
    ["pourcentage-cours", pourcentages[1]],
    ["pourcentage-termine", pourcentages[2]]
  ];

  for (const [id, valeur] of elementsPourcentages) {
    const element = document.getElementById(id);
    if (element) {
      element.textContent = formaterPourcentage(valeur);
    }
  }

  const barres = [
    ["barre-ouvert", "remplissage-ouvert", pourcentages[0]],
    ["barre-cours", "remplissage-cours", pourcentages[1]],
    ["barre-termine", "remplissage-termine", pourcentages[2]]
  ];

  for (const [idBarre, idRemplissage, valeur] of barres) {
    const barre = document.getElementById(idBarre);
    const remplissage = document.getElementById(idRemplissage);
    if (barre && remplissage) {
      remplissage.style.width = `${valeur}%`;
      barre.setAttribute("aria-valuenow", valeur.toFixed(2));
      barre.setAttribute("aria-valuetext", formaterPourcentage(valeur));
    }
  }

  const sansTickets = document.getElementById("statistiques-vides");
  if (sansTickets) {
    sansTickets.hidden = total !== 0;
  }

  if (graphiqueStatistiques) {
    if (total === 0) {
      graphiqueStatistiques.style.background = "conic-gradient(#e3e9f1 0 100%)";
      graphiqueStatistiques.setAttribute(
        "aria-label",
        traduire("Aucun ticket à analyser pour le moment.")
      );
      return;
    }

    const limiteOuverts = comptes[0] / total * 100;
    const limiteEnCours = limiteOuverts + comptes[1] / total * 100;
    graphiqueStatistiques.style.background =
      `conic-gradient(#315da8 0% ${limiteOuverts}%, ` +
      `#d3a24d ${limiteOuverts}% ${limiteEnCours}%, ` +
      `#4f9b85 ${limiteEnCours}% 100%)`;
    graphiqueStatistiques.setAttribute(
      "aria-label",
      `${traduire("Répartition par statut")}: ` +
      `${comptes[0]} ${traduire("Ouverts").toLowerCase()} (${formaterPourcentage(pourcentages[0])}), ` +
      `${comptes[1]} ${traduire("En cours").toLowerCase()} (${formaterPourcentage(pourcentages[1])}), ` +
      `${comptes[2]} ${traduire("Terminés").toLowerCase()} (${formaterPourcentage(pourcentages[2])}).`
    );
  }
}

function afficherTickets(tickets) {
  if (!liste) {
    return;
  }

  liste.innerHTML = "";

  if (tickets.length === 0) {
    const vide = document.createElement("li");
    vide.className = "vide";
    vide.textContent = traduire("Aucun ticket trouvé.");
    liste.appendChild(vide);
    return;
  }

  for (const ticket of [...tickets].reverse()) {
    const element = document.createElement("li");
    const entete = document.createElement("div");
    entete.className = "entete";

    const titre = document.createElement("span");
    titre.textContent = "#" + ticket.id + " " + ticket.titre;

    const priorite = document.createElement("span");
    priorite.className = "priorite " + ticket.priorite;
    priorite.textContent =
      traduire(ticket.categorie || "sans catégorie") +
      " · " +
      traduire(ticket.priorite);

    if (estAdministrateur) {
      const choixStatut = document.createElement("select");
      choixStatut.setAttribute(
        "aria-label",
        traduire("Statut du ticket {id}", { id: ticket.id })
      );

      for (const statut of STATUTS) {
        const option = document.createElement("option");
        option.value = statut;
        option.textContent = traduire(statut);
        choixStatut.appendChild(option);
      }

      choixStatut.value = ticket.statut;
      choixStatut.addEventListener("change", async () => {
        choixStatut.disabled = true;

        try {
          const reponse = await window.tixoraApiFetch("/api/tickets/" + ticket.id, {
            method: "PATCH",
            headers: entetesSecurisees(),
            body: JSON.stringify({ statut: choixStatut.value })
          });

          if (!reponse.ok) {
            throw new Error("Impossible de modifier le statut.");
          }

          await chargerTickets();
        } catch (erreurRecue) {
          await chargerTickets();
          signalerErreur(erreurRecue);
        } finally {
          choixStatut.disabled = false;
        }
      });

      const boutonSupprimer = document.createElement("button");
      boutonSupprimer.type = "button";
      boutonSupprimer.className = "supprimer-ticket";
      boutonSupprimer.textContent = traduire("Supprimer");
      boutonSupprimer.setAttribute(
        "aria-label",
        traduire("Supprimer le ticket {id}", { id: ticket.id })
      );
      boutonSupprimer.addEventListener("click", async () => {
        if (!window.confirm(
          traduire("Supprimer définitivement le ticket #{id} ?", { id: ticket.id })
        )) {
          return;
        }

        boutonSupprimer.disabled = true;
        try {
          const reponse = await window.tixoraApiFetch("/api/tickets/" + ticket.id, {
            method: "DELETE",
            headers: entetesSecurisees()
          });
          const donnees = await lireJson(
            reponse,
            "Réponse invalide lors de la suppression du ticket."
          );

          if (!reponse.ok) {
            throw new Error(traduire(
              donnees.erreur || "Impossible de supprimer le ticket."
            ));
          }

          await chargerTickets();
        } catch (erreurRecue) {
          signalerErreur(erreurRecue);
        } finally {
          boutonSupprimer.disabled = false;
        }
      });

      entete.append(titre, priorite, choixStatut, boutonSupprimer);
    } else {
      const statut = document.createElement("span");
      statut.className = "statut-ticket";
      statut.textContent = traduire(ticket.statut);
      entete.append(titre, priorite, statut);
    }

    element.appendChild(entete);

    if (ticket.description) {
      const description = document.createElement("p");
      description.className = "description";
      description.textContent = ticket.description;
      element.appendChild(description);
    }

    liste.appendChild(element);
  }
}

async function chargerTickets() {
  try {
    const reponse = await window.tixoraApiFetch("/api/tickets");

    if (!reponse.ok) {
      if (reponse.status === 401) {
        window.location.assign(window.tixoraLoginUrl);
        return;
      }
      throw new Error("Impossible de charger les tickets.");
    }

    const tickets = await lireJson(
      reponse,
      "Réponse invalide lors du chargement des tickets."
    );

    if (!Array.isArray(tickets)) {
      throw new Error("Le serveur a renvoyé une liste de tickets invalide.");
    }

    actualiserStatistiques(tickets);

    if (liste) {
      const ticketsAffiches = filtre && filtre.value
        ? tickets.filter(ticket => ticket.statut === filtre.value)
        : tickets;
      afficherTickets(ticketsAffiches);
    }
  } catch (erreurRecue) {
    signalerErreur(erreurRecue);
  }
}

if (filtre) {
  filtre.addEventListener("change", chargerTickets);
}

function effacerErreurs() {
  if (erreur) {
    delete erreur.dataset.i18nError;
    erreur.textContent = "";
  }

  for (const champ of CHAMPS) {
    const element = document.getElementById("erreur-" + champ);
    if (element) {
      delete element.dataset.i18nError;
      element.textContent = "";
    }
  }

  if (confirmation) {
    confirmation.hidden = true;
  }
}

if (formulaire) {
  formulaire.addEventListener("submit", async (evenement) => {
    evenement.preventDefault();
    effacerErreurs();

    const bouton = formulaire.querySelector('button[type="submit"]');
    bouton.disabled = true;
    bouton.textContent = "Création en cours...";

    try {
      const reponse = await window.tixoraApiFetch("/api/tickets", {
        method: "POST",
        headers: entetesSecurisees(),
        body: JSON.stringify({
          titre: document.getElementById("titre").value,
          description: document.getElementById("description").value,
          categorie: document.getElementById("categorie").value,
          priorite: document.getElementById("priorite").value
        })
      });

      const donnees = await lireJson(
        reponse,
        "Réponse invalide lors de la création du ticket."
      );

      if (!reponse.ok) {
        if (donnees.erreurs) {
          for (const champ of CHAMPS) {
            const element = document.getElementById("erreur-" + champ);
            if (element && donnees.erreurs[champ]) {
              element.dataset.i18nError = donnees.erreurs[champ];
              element.textContent = traduire(element.dataset.i18nError);
            }
          }
        } else if (erreur) {
          erreur.dataset.i18nError =
            donnees.erreur || "Erreur lors de la création.";
          erreur.textContent = traduire(erreur.dataset.i18nError);
        }
        return;
      }

      formulaire.reset();
      actualiserCompteursCaracteres();
      actualiserAidePriorite();
      if (confirmation) {
        confirmation.hidden = false;
      }
      if (liste || document.getElementById("stat-total") || graphiqueStatistiques) {
        await chargerTickets();
      }
    } catch (erreurRecue) {
      signalerErreur(erreurRecue);
    } finally {
      bouton.disabled = false;
      bouton.textContent = traduire("Créer le ticket");
    }
  });
}

initialiserAidesFormulaire();

document.addEventListener("tixora:languagechange", () => {
  actualiserCompteursCaracteres();
  actualiserAidePriorite();
  if (liste || document.getElementById("stat-total") || graphiqueStatistiques) {
    chargerTickets();
  }
});

async function initialiserPage() {
  if (!await chargerSession()) {
    return;
  }

  if (liste || document.getElementById("stat-total") || graphiqueStatistiques) {
    await chargerTickets();
  }
}

initialiserPage().catch(signalerErreur);
