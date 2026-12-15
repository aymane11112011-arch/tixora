(() => {
  const apiBase = String(window.TIXORA_API_URL || "").replace(/\/+$/, "");

  window.tixoraApiToken = () =>
    window.sessionStorage.getItem("tixora_access_token") || "";

  window.tixoraClearApiToken = () => {
    window.sessionStorage.removeItem("tixora_access_token");
  };

  window.tixoraLoginUrl = window.TIXORA_LOGIN_URL || "/login";

  window.tixoraApiFetch = async (path, options = {}) => {
    const headers = new Headers(options.headers || {});
    const token = window.tixoraApiToken();

    if (token) {
      headers.set("Authorization", `Bearer ${token}`);
    }

    const reponse = await fetch(`${apiBase}${path}`, {
      ...options,
      headers,
      credentials: apiBase ? "omit" : "same-origin"
    });

    if (reponse.status === 401 && token) {
      window.tixoraClearApiToken();
      window.location.assign(window.tixoraLoginUrl);
    }

    return reponse;
  };
})();
