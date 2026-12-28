-- Rooms that several classes can use at the same time (e.g. a gym). Safe to re-run.
alter table rooms add column if not exists max_parallel_classes int not null default 1
    check (max_parallel_classes between 1 and 10);
