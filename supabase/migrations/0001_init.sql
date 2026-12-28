-- Initial schema for the hybrid AI-driven university scheduler
-- Run via the Supabase SQL editor or: psql "$SUPABASE_DB_URL" -f supabase/migrations/0001_init.sql

create extension if not exists "uuid-ossp";

create table if not exists professors (
    id uuid primary key default uuid_generate_v4(),
    name text not null,
    attributes jsonb default '{}'::jsonb, -- e.g., {"is_elderly": true, "max_hours_per_day": 4}
    created_at timestamptz default now()
);

create table if not exists rooms (
    id uuid primary key default uuid_generate_v4(),
    name text not null,
    capacity int not null,
    is_lab boolean default false,
    is_active boolean default true
);

create table if not exists classes (
    id uuid primary key default uuid_generate_v4(),
    name text not null,
    level text not null, -- e.g., "Freshman", "Senior"
    student_count int not null
);

create table if not exists constraints (
    id uuid primary key default uuid_generate_v4(),
    entity_type text not null, -- 'class', 'lab', 'sports', 'professor'
    entity_id uuid not null,
    is_hard boolean default true, -- Hard constraints cannot be violated
    rule_payload jsonb not null   -- e.g., {"rule": "max_start_time", "value": "16:00"}
);

create table if not exists schedules (
    id uuid primary key default uuid_generate_v4(),
    version int not null,
    status text default 'draft', -- 'draft', 'optimal', 'infeasible'
    metadata jsonb,
    created_at timestamptz default now()
);

create table if not exists schedule_slots (
    id uuid primary key default uuid_generate_v4(),
    schedule_id uuid references schedules(id) on delete cascade,
    class_id uuid references classes(id),
    room_id uuid references rooms(id),
    professor_id uuid references professors(id),
    day_of_week int not null, -- 1 to 7
    start_time time not null,
    end_time time not null
);

create index if not exists idx_schedule_slots_schedule_id on schedule_slots(schedule_id);
create index if not exists idx_schedule_slots_class_id on schedule_slots(class_id);
create index if not exists idx_schedule_slots_professor_id on schedule_slots(professor_id);
create index if not exists idx_schedule_slots_room_id on schedule_slots(room_id);
create index if not exists idx_constraints_entity on constraints(entity_type, entity_id);
