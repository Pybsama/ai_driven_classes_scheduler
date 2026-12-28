-- Fortnightly labs (groups A and B take turns), paired labs, subject-dedicated rooms
-- and two more lab types. Safe to re-run.
alter table rooms add column if not exists subject text not null default '';
alter table requirements add column if not exists fortnightly boolean not null default false;
alter table requirements add column if not exists pair_label text not null default '';

alter table rooms drop constraint if exists rooms_room_type_check;
alter table rooms add constraint rooms_room_type_check check (room_type in ('STANDARD', 'LAB_PHYSICS', 'LAB_SCIENCE', 'LAB_INFO', 'LAB_TECH', 'GYM'));
alter table requirements drop constraint if exists requirements_required_room_type_check;
alter table requirements add constraint requirements_required_room_type_check
    check (required_room_type in ('STANDARD', 'LAB_PHYSICS', 'LAB_SCIENCE', 'LAB_INFO', 'LAB_TECH', 'GYM'));
