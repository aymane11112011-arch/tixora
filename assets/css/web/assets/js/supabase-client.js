(function () {
  const url = window.TIXORA_SUPABASE_URL || "";
  const anonKey = window.TIXORA_SUPABASE_ANON_KEY || "";

  if (!url || !anonKey || !window.supabase?.createClient) {
    console.warn("Supabase non configuré : renseignez SUPABASE_URL et SUPABASE_ANON_KEY.");
    window.tixoraClient = null;
    window.tixoraAuth = {
      async getCurrentUser() { return null; },
      async requireAuth() { return null; },
      async logout() { window.location.href = "login.html"; },
    };
    return;
  }

  const client = window.supabase.createClient(url, anonKey);
  window.tixoraClient = client;

  window.tixoraAuth = {
    async getCurrentUser() {
      const { data, error } = await client.auth.getUser();
      if (error || !data?.user) return null;
      const { data: profile } = await client
        .from("profiles")
        .select("role, email")
        .eq("id", data.user.id)
        .maybeSingle();
      const role = profile?.role || "user";
      return {
        id: data.user.id,
        email: data.user.email,
        role,
        isAdmin: role === "admin",
      };
    },
    async requireAuth() {
      const user = await this.getCurrentUser();
      if (!user) {
        window.location.href = "login.html";
        return null;
      }
      return user;
    },
    async logout() {
      await client.auth.signOut();
      window.location.href = "login.html";
    },
  };
})();