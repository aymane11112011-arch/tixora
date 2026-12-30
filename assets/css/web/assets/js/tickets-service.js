(function () {
  async function listTickets(statutFilter = "") {
    const sb = window.tixoraClient;
    if (!sb) return [];
    let query = sb.from("tickets").select("*").order("created_at", { ascending: false });
    if (statutFilter) {
      query = query.eq("statut", statutFilter);
    }
    const { data, error } = await query;
    if (error) throw error;
    return data || [];
  }

  async function createTicket({ titre, description, priorite }) {
    const sb = window.tixoraClient;
    if (!sb) throw new Error("Supabase non configuré.");
    const user = await window.tixoraAuth.requireAuth();
    if (!user) return null;
    const { data, error } = await sb
      .from("tickets")
      .insert({
        owner_id: user.id,
        titre: titre.trim(),
        description: (description || "").trim(),
        statut: "ouvert",
        priorite: priorite || "normale",
      })
      .select()
      .single();
    if (error) throw error;
    return data;
  }

  async function updateTicketStatus(id, statut) {
    const sb = window.tixoraClient;
    const { data, error } = await sb
      .from("tickets")
      .update({ statut, updated_at: new Date().toISOString() })
      .eq("id", id)
      .select()
      .single();
    if (error) throw error;
    return data;
  }

  async function deleteTicket(id) {
    const sb = window.tixoraClient;
    const { error } = await sb.from("tickets").delete().eq("id", id);
    if (error) throw error;
  }

  async function getStats() {
    const tickets = await listTickets();
    const total = tickets.length;
    const ouverts = tickets.filter((t) => t.statut === "ouvert").length;
    const en_cours = tickets.filter((t) => t.statut === "en_cours").length;
    const fermes = tickets.filter((t) => t.statut === "ferme").length;
    return { total, ouverts, en_cours, fermes };
  }

  window.tixoraTickets = {
    listTickets,
    createTicket,
    updateTicketStatus,
    deleteTicket,
    getStats,
  };
})();