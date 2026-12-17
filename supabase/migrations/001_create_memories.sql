-- =============================================================================
-- AI Personal Memory Assistant - Supabase Database Migration
-- Migration: 001_create_memories
-- =============================================================================
-- Creates the `profiles` and `memories` tables matching the Python application
-- schema, enables Row Level Security, and creates per-operation policies.
--
-- IMPORTANT: Review and approve before executing.
--   * No DROP statements included.
--   * All CREATE statements use IF NOT EXISTS where supported.
--   * Policies use DO blocks for idempotency (PostgreSQL does not support
--     CREATE POLICY IF NOT EXISTS).
--   * Existing data is preserved.
-- =============================================================================

-- -----------------------------------------------------------------------------
-- 1. Create the profiles table (matches /api/auth/me usage in web_app.py)
--    Columns: id, email, created_at, updated_at
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.profiles (
    id         UUID        NOT NULL PRIMARY KEY REFERENCES auth.users(id) ON DELETE CASCADE,
    email      TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- -----------------------------------------------------------------------------
-- 2. Create the memories table (matches supabase_store.py _memory_to_row)
--    Columns: id, user_id, title, content, category, tags, keywords,
--             created_at, updated_at
-- -----------------------------------------------------------------------------
CREATE TABLE IF NOT EXISTS public.memories (
    id         UUID        NOT NULL PRIMARY KEY,
    user_id    UUID        NOT NULL REFERENCES auth.users(id) ON DELETE CASCADE,
    title      TEXT        NOT NULL,
    content    TEXT        NOT NULL,
    category   TEXT        NOT NULL DEFAULT 'General',
    tags       JSONB       NOT NULL DEFAULT '[]'::jsonb,
    keywords   JSONB       NOT NULL DEFAULT '[]'::jsonb,
    created_at TIMESTAMPTZ NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL
);

-- -----------------------------------------------------------------------------
-- 3. Enable Row Level Security on both tables
-- -----------------------------------------------------------------------------
ALTER TABLE public.profiles ENABLE ROW LEVEL SECURITY;
ALTER TABLE public.memories ENABLE ROW LEVEL SECURITY;

-- -----------------------------------------------------------------------------
-- 4. Profiles RLS policies (users access only their own profile: auth.uid() = id)
--
--    PostgreSQL does not support CREATE POLICY IF NOT EXISTS, so each policy
--    is wrapped in a DO block that checks pg_policy before creating.
-- -----------------------------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.profiles'::regclass
          AND polname = 'Users can select their own profile'
    ) THEN
        CREATE POLICY "Users can select their own profile"
        ON public.profiles
        FOR SELECT
        TO authenticated
        USING (auth.uid() = id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.profiles'::regclass
          AND polname = 'Users can insert their own profile'
    ) THEN
        CREATE POLICY "Users can insert their own profile"
        ON public.profiles
        FOR INSERT
        TO authenticated
        WITH CHECK (auth.uid() = id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.profiles'::regclass
          AND polname = 'Users can update their own profile'
    ) THEN
        CREATE POLICY "Users can update their own profile"
        ON public.profiles
        FOR UPDATE
        TO authenticated
        USING (auth.uid() = id)
        WITH CHECK (auth.uid() = id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.profiles'::regclass
          AND polname = 'Users can delete their own profile'
    ) THEN
        CREATE POLICY "Users can delete their own profile"
        ON public.profiles
        FOR DELETE
        TO authenticated
        USING (auth.uid() = id);
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 5. Memories RLS policies (users access only their own memories: auth.uid() = user_id)
-- -----------------------------------------------------------------------------

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.memories'::regclass
          AND polname = 'Users can select their own memories'
    ) THEN
        CREATE POLICY "Users can select their own memories"
        ON public.memories
        FOR SELECT
        TO authenticated
        USING (auth.uid() = user_id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.memories'::regclass
          AND polname = 'Users can insert their own memories'
    ) THEN
        CREATE POLICY "Users can insert their own memories"
        ON public.memories
        FOR INSERT
        TO authenticated
        WITH CHECK (auth.uid() = user_id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.memories'::regclass
          AND polname = 'Users can update their own memories'
    ) THEN
        CREATE POLICY "Users can update their own memories"
        ON public.memories
        FOR UPDATE
        TO authenticated
        USING (auth.uid() = user_id)
        WITH CHECK (auth.uid() = user_id);
    END IF;
END $$;

DO $$
BEGIN
    IF NOT EXISTS (
        SELECT 1 FROM pg_policy
        WHERE polrelid = 'public.memories'::regclass
          AND polname = 'Users can delete their own memories'
    ) THEN
        CREATE POLICY "Users can delete their own memories"
        ON public.memories
        FOR DELETE
        TO authenticated
        USING (auth.uid() = user_id);
    END IF;
END $$;

-- -----------------------------------------------------------------------------
-- 6. Grants and permissions for the authenticated role
-- -----------------------------------------------------------------------------
GRANT USAGE ON SCHEMA public TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.profiles TO authenticated;
GRANT SELECT, INSERT, UPDATE, DELETE ON public.memories TO authenticated;

-- -----------------------------------------------------------------------------
-- 7. Indexes
-- -----------------------------------------------------------------------------
-- Primary index for all user-scoped queries (every app operation filters by user_id)
CREATE INDEX IF NOT EXISTS idx_memories_user_id
ON public.memories (user_id);

-- Composite index for load query: WHERE user_id = ? ORDER BY created_at DESC
CREATE INDEX IF NOT EXISTS idx_memories_user_id_created_at_desc
ON public.memories (user_id, created_at DESC);

-- Index on created_at for potential listing/sorting
CREATE INDEX IF NOT EXISTS idx_memories_created_at
ON public.memories (created_at DESC);

-- -----------------------------------------------------------------------------
-- End of migration
-- -----------------------------------------------------------------------------
