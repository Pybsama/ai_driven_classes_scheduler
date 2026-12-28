-- "Subjects per class": the recurring teaching sessions a class needs each week.
-- This is what actually feeds the CP-SAT solver, expanded by sessions_per_week
-- into one SessionRequest per occurrence (see backend/app/school_data.py).

create table if not exists class_sessions (
    id uuid primary key default uuid_generate_v4(),
    school_id uuid not null references schools(id) on delete cascade,
    class_id uuid not null references classes(id) on delete cascade,
    professor_id uuid not null references professors(id) on delete cascade,
    subject text not null,
    duration_minutes int not null default 60,
    requires_lab boolean not null default false,
    is_sports boolean not null default false,
    sessions_per_week int not null default 1,
    created_at timestamptz default now()
);

create index if not exists idx_class_sessions_school on class_sessions(school_id);
create index if not exists idx_class_sessions_class on class_sessions(class_id);
create index if not exists idx_class_sessions_professor on class_sessions(professor_id);

alter table class_sessions enable row level security;

drop policy if exists school_scoped_access on class_sessions;
create policy school_scoped_access on class_sessions
    for all using (auth.uid() = school_id) with check (auth.uid() = school_id);
