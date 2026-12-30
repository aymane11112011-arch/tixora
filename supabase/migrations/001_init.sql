-- 1. Table des profils utilisateurs (rôle user / admin)
create table if not exists public.profiles (
  id uuid primary key references auth.users (id) on delete cascade,
  email text not null unique,
  role text not null default 'user' check (role in ('user', 'admin')),
  created_at timestamptz not null default now()
);

-- 2. Table des tickets
create table if not exists public.tickets (
  id bigint generated always as identity primary key,
  owner_id uuid references auth.users (id) on delete set null,
  titre text not null,
  description text not null default '',
  statut text not null default 'ouvert' check (statut in ('ouvert', 'en_cours', 'ferme')),
  priorite text not null default 'normale' check (priorite in ('basse', 'normale', 'haute')),
  created_at timestamptz not null default now(),
  updated_at timestamptz not null default now()
);

-- 3. Trigger : crée automatiquement un profil 'user' à chaque inscription
create or replace function public.handle_new_user()
returns trigger
language plpgsql
security definer set search_path = public
as $$
begin
  insert into public.profiles (id, email, role)
  values (new.id, new.email, 'user')
  on conflict (id) do nothing;
  return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
  after insert on auth.users
  for each row execute function public.handle_new_user();

-- 4. Fonction utilitaire anti-récursion pour vérifier le rôle admin
create or replace function public.is_admin()
returns boolean
language sql
stable
security definer set search_path = public
as $$
  select exists (
    select 1
    from public.profiles
    where id = auth.uid() and role = 'admin'
  );
$$;

-- 5. Activation de Row Level Security (RLS)
alter table public.profiles enable row level security;
alter table public.tickets enable row level security;

-- Policies sur profiles
drop policy if exists "profiles_select_own_or_admin" on public.profiles;
create policy "profiles_select_own_or_admin"
  on public.profiles for select
  using (id = auth.uid() or public.is_admin());

-- Policies sur tickets
drop policy if exists "tickets_select_own_or_admin" on public.tickets;
create policy "tickets_select_own_or_admin"
  on public.tickets for select
  using (owner_id = auth.uid() or public.is_admin());

drop policy if exists "tickets_insert_own" on public.tickets;
create policy "tickets_insert_own"
  on public.tickets for insert
  with check (owner_id = auth.uid());

drop policy if exists "tickets_update_own_or_admin" on public.tickets;
create policy "tickets_update_own_or_admin"
  on public.tickets for update
  using (owner_id = auth.uid() or public.is_admin())
  with check (owner_id = auth.uid() or public.is_admin());

drop policy if exists "tickets_delete_admin_only" on public.tickets;
create policy "tickets_delete_admin_only"
  on public.tickets for delete
  using (public.is_admin());