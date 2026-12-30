(function () {
  const form = document.getElementById("auth-form");
  const errorBox = document.getElementById("auth-error");
  const successBox = document.getElementById("auth-success");

  function showError(msg) {
    if (!errorBox) return alert(msg);
    errorBox.textContent = msg;
    errorBox.hidden = false;
    if (successBox) successBox.hidden = true;
  }

  function showSuccess(msg) {
    if (!successBox) return;
    successBox.textContent = msg;
    successBox.hidden = false;
    if (errorBox) errorBox.hidden = true;
  }

  if (!form) return;

  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    if (errorBox) errorBox.hidden = true;
    if (successBox) successBox.hidden = true;

    const sb = window.tixoraClient;
    if (!sb) {
      showError("Configuration Supabase manquante. Vérifiez SUPABASE_URL et SUPABASE_ANON_KEY.");
      return;
    }

    const mode = form.dataset.authMode === "inscription" ? "inscription" : "connexion";
    const email = (form.querySelector('input[name="identifier"]')?.value || "").trim();
    const password = form.querySelector('input[name="password"]')?.value || "";

    if (!email || !password) {
      showError("Veuillez renseigner l'adresse e-mail et le mot de passe.");
      return;
    }

    if (mode === "inscription" && password.length < 12) {
      showError("Le mot de passe doit contenir au moins 12 caractères.");
      return;
    }

    const btn = form.querySelector('button[type="submit"]');
    if (btn) btn.disabled = true;

    try {
      if (mode === "inscription") {
        const { error } = await sb.auth.signUp({ email, password });
        if (error) throw error;
        showSuccess("Compte créé. Vous pouvez maintenant vous connecter.");
        form.reset();
      } else {
        const { error } = await sb.auth.signInWithPassword({ email, password });
        if (error) throw error;
        window.location.href = "index.html";
      }
    } catch (err) {
      showError(err?.message || "Erreur d'authentification.");
    } finally {
      if (btn) btn.disabled = false;
    }
  });
})();