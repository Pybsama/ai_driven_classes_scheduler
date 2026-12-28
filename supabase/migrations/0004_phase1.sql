-- Phase 1 scheduling schema: teachers, rooms, classes_and_groups, requirements,
-- time_slots, constraint rules/profiles/proposals and solver_runs.
--
-- Additive and idempotent: the tables from 0001-0003 (professors, classes,
-- class_sessions, constraints, schedules, schedule_slots) are left untouched, and
-- their rows are copied into the new tables once. Apply with:
--   psql "$SUPABASE_DB_URL" -v ON_ERROR_STOP=1 --single-transaction -f supabase/migrations/0004_phase1.sql

alter table schools add column if not exists track_type text not null default 'MEN_TUNISIA'
    check (track_type in ('MEN_TUNISIA', 'INTERNATIONAL_IB_IGCSE', 'HYBRID'));
alter table schools add column if not exists slot_template_id text not null default 'tn_lycee';

create table if not exists teachers (
    id uuid primary key default gen_random_uuid(),
    school_id uuid not null references schools(id) on delete cascade,
    code text not null default '',
    full_name text not null,
    employment_type text not null default 'FULL_TIME'
        check (employment_type in ('FULL_TIME', 'VACATAIRE_PART_TIME')),
    max_weekly_slots int not null default 18 check (max_weekly_slots between 1 and 60),
    max_daily_slots int not null default 6 check (max_daily_slots between 1 and 12),
    max_gaps_per_day int check (max_gaps_per_day between 0 and 10),
    created_at timestamptz not null default now()
);

alter table rooms add column if not exists room_type text not null default 'STANDARD';
alter table rooms alter column capacity drop not null;
update rooms set room_type = 'LAB_PHYSICS' where is_lab and room_type = 'STANDARD';
alter table rooms drop constraint if exists rooms_room_type_check;
alter table rooms add constraint rooms_room_type_check
    check (room_type in ('STANDARD', 'LAB_PHYSICS', 'LAB_INFO', 'GYM'));

create table if not exists classes_and_groups (
    id uuid primary key default gen_random_uuid(),
    school_id uuid not null references schools(id) on delete cascade,
    grade_level text not null,
    track text not null default '',
    class_name text not null,
    subgroup text not null default 'FULL' check (subgroup in ('FULL', 'GRP_A', 'GRP_B')),
    student_count int not null check (student_count between 1 and 200),
    created_at timestamptz not null default now(),
    unique (school_id, class_name, subgroup) deferrable initially deferred
);

create table if not exists requirements (
    id uuid primary key default gen_random_uuid(),
    school_id uuid not null references schools(id) on delete cascade,
    class_group_id uuid not null references classes_and_groups(id) on delete cascade,
    subject_name text not null,
    teacher_id uuid not null references teachers(id) on delete cascade,
    required_room_type text not null default 'STANDARD'
        check (required_room_type in ('STANDARD', 'LAB_PHYSICS', 'LAB_INFO', 'GYM')),
    sessions_per_week int not null default 1 check (sessions_per_week between 1 and 20),
    duration_slots int not null default 1 check (duration_slots in (1, 2)),
    heavy_subject boolean not null default false,
    mode text check (mode in ('STANDARD', 'RAMADAN', 'EXAM')),
    created_at timestamptz not null default now()
);

create table if not exists time_slots (
    id uuid primary key default gen_random_uuid(),
    school_id uuid not null references schools(id) on delete cascade,
    mode text not null default 'STANDARD' check (mode in ('STANDARD', 'RAMADAN', 'EXAM')),
    day_of_week int not null check (day_of_week between 1 and 6),
    slot_index int not null check (slot_index between 0 and 20),
    start_time time not null,
    end_time time not null check (end_time > start_time),
    is_peak_morning boolean not null default false,
    unique (school_id, mode, day_of_week, slot_index) deferrable initially deferred
);

create table if not exists constraint_rules (
    id uuid primary key default gen_random_uuid(),
    school_id uuid not null references schools(id) on delete cascade,
    type text not null,
    mode text check (mode in ('STANDARD', 'RAMADAN', 'EXAM')),
    is_hard boolean not null default true,
    weight int,
    enabled boolean not null default true,
    source text not null default 'UI',
    note text not null default '',
    params jsonb not null,
    created_at timestamptz not null default now()
);

create table if not exists constraint_profiles (
    school_id uuid not null references schools(id) on delete cascade,
    mode text not null check (mode in ('STANDARD', 'RAMADAN', 'EXAM')),
    weights jsonb not null,
    updated_at timestamptz not null default now(),
    primary key (school_id, mode)
);

create table if not exists constraint_proposals (
    id uuid primary key default gen_random_uuid(),
    school_id uuid not null references schools(id) on delete cascade,
    mode text not null,
    request_text text not null,
    provider text not null,
    state text not null default 'PENDING' check (state in ('PENDING', 'APPROVED', 'REJECTED')),
    operations jsonb not null default '[]'::jsonb,
    diff jsonb not null default '[]'::jsonb,
    clarification text not null default '',
    warnings jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now(),
    decided_at timestamptz
);

create table if not exists solver_runs (
    id uuid primary key default gen_random_uuid(),
    school_id uuid not null references schools(id) on delete cascade,
    mode text not null check (mode in ('STANDARD', 'RAMADAN', 'EXAM')),
    state text not null default 'QUEUED' check (state in ('QUEUED', 'RUNNING', 'SUCCEEDED', 'FAILED')),
    status text check (status in ('OPTIMAL', 'FEASIBLE', 'INFEASIBLE', 'UNKNOWN', 'MODEL_INVALID')),
    message text not null default '',
    solve_time_ms int,
    objective_score double precision,
    time_limit_seconds double precision not null default 30,
    base_run_id uuid references solver_runs(id) on delete set null,
    request_json jsonb,
    result_json jsonb,
    pinned_assignments_json jsonb not null default '[]'::jsonb,
    created_at timestamptz not null default now(),
    started_at timestamptz,
    finished_at timestamptz
);

create index if not exists idx_teachers_school on teachers(school_id);
create index if not exists idx_groups_school on classes_and_groups(school_id);
create index if not exists idx_requirements_school on requirements(school_id);
create index if not exists idx_requirements_group on requirements(class_group_id);
create index if not exists idx_requirements_teacher on requirements(teacher_id);
create index if not exists idx_time_slots_school on time_slots(school_id, mode);
create index if not exists idx_rules_school on constraint_rules(school_id);
create index if not exists idx_proposals_school on constraint_proposals(school_id);
create index if not exists idx_runs_school on solver_runs(school_id, created_at desc);
create index if not exists idx_runs_queue on solver_runs(created_at) where state = 'QUEUED';

-- Defence in depth: direct client access is limited to the school's own rows.
do $$
declare t text;
begin
    foreach t in array array['teachers', 'classes_and_groups', 'requirements', 'time_slots',
                             'constraint_rules', 'constraint_profiles', 'constraint_proposals', 'solver_runs']
    loop
        execute format('alter table %I enable row level security', t);
        execute format('drop policy if exists school_scoped_access on %I', t);
        execute format('create policy school_scoped_access on %I for all '
                       'using (auth.uid() = school_id) with check (auth.uid() = school_id)', t);
    end loop;
end $$;

-- One-time copy of data entered through the previous version. Ids are preserved and
-- existing rows are never overwritten.
insert into teachers (id, school_id, full_name)
select id, school_id, name from professors where school_id is not null
on conflict (id) do nothing;

insert into classes_and_groups (id, school_id, grade_level, class_name, subgroup, student_count)
select distinct on (c.school_id, c.name) c.id, c.school_id, c.level, c.name, 'FULL',
       least(200, greatest(1, c.student_count))
from classes c
where c.school_id is not null
  and not exists (select 1 from classes_and_groups g
                  where g.school_id = c.school_id and g.class_name = c.name and g.subgroup = 'FULL')
order by c.school_id, c.name, c.id
on conflict (id) do nothing;

-- Previous lessons were measured in minutes; one slot is one hour, at most two.
insert into requirements (id, school_id, class_group_id, subject_name, teacher_id, required_room_type,
                          sessions_per_week, duration_slots)
select cs.id, cs.school_id, cs.class_id, cs.subject, cs.professor_id,
       case when cs.is_sports then 'GYM' when cs.requires_lab then 'LAB_PHYSICS' else 'STANDARD' end,
       least(20, greatest(1, cs.sessions_per_week)),
       least(2, greatest(1, ceil(cs.duration_minutes / 60.0)::int))
from class_sessions cs
where exists (select 1 from classes_and_groups g where g.id = cs.class_id)
  and exists (select 1 from teachers t where t.id = cs.professor_id)
on conflict (id) do nothing;
