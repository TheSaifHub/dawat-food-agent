-- ════════════════════════════════════════════════════════════════════════════════════════
-- 0020 · Real dish ratings   (v1.1 feature 2B, D-117, Saif 2026-12-23)
--
-- A rating belongs to a DISH (dishes.dish_id), never to a restaurant or a branch: restaurant names are real, so a score
-- beside one would look like a real review. Which order it came from is kept only to prove the person received the dish.
--
-- The database itself refuses (the tools layer checks first; this is the second layer):
--   · a rating by anyone but the order's owner, by a demo account, or for a sample, unpaid or not-yet-delivered order;
--   · a dish that was not on that order; stars outside 1 to 5; a second rating of one dish on one order;
--   · a second edit, an edit after 24 hours, or an edit that changes anything but the stars;
--   · deleting a rating, except when its owner's account is being deleted (the same allowance as the wallet, 0018).
-- The average is never stored: it is computed from these rows, so a deleted account's stars leave it at once.
-- Additive: one new table, nothing existing changes. Local databases first; Supabase only after Saif approves.
-- ════════════════════════════════════════════════════════════════════════════════════════
create table if not exists public.dish_ratings (
  rating_id  uuid primary key default gen_random_uuid(),
  user_id    uuid not null references public.users (user_id) on delete cascade,
  order_id   uuid not null references public.orders (order_id) on delete cascade,
  dish_id    text not null references public.dishes (dish_id) on delete restrict,
  stars      smallint not null check (stars between 1 and 5),
  edits      smallint not null default 0 check (edits in (0, 1)),
  created_at timestamptz not null default now(),
  edited_at  timestamptz,
  check ((edits = 1) = (edited_at is not null)),
  unique (order_id, dish_id)
);
create index if not exists dish_ratings_dish_idx on public.dish_ratings (dish_id);
create index if not exists dish_ratings_user_idx on public.dish_ratings (user_id);

create or replace function public.dish_ratings_guard() returns trigger
language plpgsql set search_path = '' as $$
declare
  o record;
begin
  if tg_op = 'DELETE' then
    if not exists (select 1 from public.users where user_id = old.user_id)
       or current_setting('dawat.deleting_account', true) = old.user_id::text then
      return old;
    end if;
    raise exception 'rating refused: a rating goes only with its account' using errcode = 'check_violation';
  end if;

  if tg_op = 'UPDATE' then
    if (new.rating_id, new.user_id, new.order_id, new.dish_id, new.created_at)
       is distinct from (old.rating_id, old.user_id, old.order_id, old.dish_id, old.created_at) then
      raise exception 'rating refused: only the stars can change' using errcode = 'check_violation';
    end if;
    if old.edits <> 0 then
      raise exception 'rating refused: it was already changed once' using errcode = 'check_violation';
    end if;
    if clock_timestamp() >= old.created_at + interval '24 hours' then
      raise exception 'rating refused: it is locked after 24 hours' using errcode = 'check_violation';
    end if;
    new.edits := 1;
    new.edited_at := clock_timestamp();
    return new;
  end if;

  select ord.user_id, ord.status, ord.payment_status, ord.is_sample, (u.is_demo or u.demo_persona is not null) as demo
    into o
    from public.orders ord join public.users u on u.user_id = ord.user_id where ord.order_id = new.order_id;
  if not found or o.user_id <> new.user_id then
    raise exception 'rating refused: not this user''s order' using errcode = 'check_violation';
  end if;
  if o.demo then
    raise exception 'rating refused: demo accounts do not rate' using errcode = 'check_violation';
  end if;
  if o.status <> 'delivered' or o.payment_status <> 'paid' or o.is_sample then
    raise exception 'rating refused: the order is not a delivered order' using errcode = 'check_violation';
  end if;
  if not exists (select 1 from public.order_items i join public.menu_items m on m.item_id = i.item_id
                 where i.order_id = new.order_id and m.dish_id = new.dish_id) then
    raise exception 'rating refused: that dish was not on the order' using errcode = 'check_violation';
  end if;
  new.edits := 0;                 -- the clock and the edit count are the database's, whatever the insert says
  new.edited_at := null;
  new.created_at := now();
  return new;
end $$;
create or replace trigger dish_ratings_guard
  before insert or update or delete on public.dish_ratings for each row execute function public.dish_ratings_guard();

alter table public.dish_ratings enable row level security;
revoke all on public.dish_ratings from anon, authenticated;
revoke execute on function public.dish_ratings_guard() from public, anon, authenticated;
create policy dish_ratings_own_select on public.dish_ratings
  for select to authenticated using (user_id = (select auth.uid()));
