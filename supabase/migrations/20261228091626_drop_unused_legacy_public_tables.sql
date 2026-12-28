-- Remove the empty legacy social-app tables that are not used by NodePilot.
-- Keep public.profiles and public.handle_new_user(): the auth.users trigger
-- still inserts a profile row for Supabase Auth users.
DROP TABLE IF EXISTS
    public.snap_likes,
    public.notifications,
    public.messages,
    public.snaps;
