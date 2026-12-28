-- Multi-tenancy: one Supabase Auth account per school, with Row Level Security
-- isolating every table to its owning school.

create table if not exists schools (
    id uuid primary key references auth.users(id) on delete cascade,
    name text not null,
    created_at timestamptz default now()
);

alter table professors  add column if not exists school_id uuid references schools(id) on delete cascade;
alter table rooms       add column if not exists school_id uuid references schools(id) on delete cascade;
alter table classes     add column if not exists school_id uuid references schools(id) on delete cascade;
alter table constraints add column if not exists school_id uuid references schools(id) on delete cascade;
alter table schedules   add column if not exists school_id uuid references schools(id) on delete cascade;
-- Denormalized onto schedule_slots too so its RLS policy doesn't need a join on every row.
alter table schedule_slots add column if not exists school_id uuid references schools(id) on delete cascade;

create index if not exists idx_professors_school  on professors(school_id);
create index if not exists idx_rooms_school        on rooms(school_id);
create index if not exists idx_classes_school       on classes(school_id);
create index if not exists idx_constraints_school   on constraints(school_id);
create index if not exists idx_schedules_school      on schedules(school_id);
create index if not exists idx_schedule_slots_school on schedule_slots(school_id);

-- Auto-provision a `schools` row whenever someone signs up via Supabase Auth.
-- Pass { "school_name": "..." } as signup options.data to set the name.
create or replace function public.handle_new_school_signup()
returns trigger
language plpgsql
security definer
set search_path = public
as $$
begin
    insert into public.schools (id, name)
    values (new.id, coalesce(new.raw_user_meta_data->>'school_name', 'Unnamed School'));
    return new;
end;
$$;

drop trigger if exists on_auth_user_created on auth.users;
create trigger on_auth_user_created
    after insert on auth.users
    for each row execute procedure public.handle_new_school_signup();

-- Row Level Security: every table scoped to the authenticated school.
alter table schools         enable row level security;
alter table professors      enable row level security;
alter table rooms           enable row level security;
alter table classes         enable row level security;
alter table constraints     enable row level security;
alter table schedules       enable row level security;
alter table schedule_slots  enable row level security;

drop policy if exists school_self_access on schools;
create policy school_self_access on schools
    for all using (auth.uid() = id) with check (auth.uid() = id);

drop policy if exists school_scoped_access on professors;
create policy school_scoped_access on professors
    for all using (auth.uid() = school_id) with check (auth.uid() = school_id);

drop policy if exists school_scoped_access on rooms;
create policy school_scoped_access on rooms
    for all using (auth.uid() = school_id) with check (auth.uid() = school_id);

drop policy if exists school_scoped_access on classes;
create policy school_scoped_access on classes
    for all using (auth.uid() = school_id) with check (auth.uid() = school_id);

drop policy if exists school_scoped_access on constraints;
create policy school_scoped_access on constraints
    for all using (auth.uid() = school_id) with check (auth.uid() = school_id);

drop policy if exists school_scoped_access on schedules;
create policy school_scoped_access on schedules
    for all using (auth.uid() = school_id) with check (auth.uid() = school_id);

drop policy if exists school_scoped_access on schedule_slots;
create policy school_scoped_access on schedule_slots
    for all using (auth.uid() = school_id) with check (auth.uid() = school_id);
