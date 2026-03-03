"""
Enable Row Level Security (RLS) on all public tables in Supabase.

This ensures that only authenticated service_role and postgres users
can access the data - anonymous/public access is denied.

Usage:
    uv run python -m data_pipeline.scripts.enable_rls
"""

from sqlalchemy import text

from data_pipeline.pipeline.utils.db import get_engine


def enable_rls() -> None:
    """Enable RLS on all public tables and create restrictive policies."""
    engine = get_engine()

    with engine.connect() as conn:
        # Get all tables in the public schema
        result = conn.execute(text(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'public'"
        ))
        tables = [row[0] for row in result]

        if not tables:
            print("No tables found in public schema.")
            return

        print(f"Found {len(tables)} tables: {', '.join(tables)}")

        for table in tables:
            print(f"\nConfiguring RLS for: {table}")

            # Enable RLS
            conn.execute(text(f'ALTER TABLE public."{table}" ENABLE ROW LEVEL SECURITY'))
            print(f"  - RLS enabled")

            # Force RLS even for table owner (prevents bypassing)
            conn.execute(text(
                f'ALTER TABLE public."{table}" FORCE ROW LEVEL SECURITY'
            ))
            print(f"  - RLS forced for table owner")

            # Drop existing policies to avoid conflicts
            policy_name = f"service_role_full_access_{table}"
            conn.execute(text(
                f'DROP POLICY IF EXISTS "{policy_name}" ON public."{table}"'
            ))

            # Create policy: only service_role and postgres can access
            conn.execute(text(
                f'CREATE POLICY "{policy_name}" ON public."{table}" '
                f'FOR ALL '
                f'TO service_role, postgres '
                f'USING (true) '
                f'WITH CHECK (true)'
            ))
            print(f"  - Policy created: {policy_name}")

        conn.commit()
        print(f"\nRLS enabled on all {len(tables)} tables.")


if __name__ == "__main__":
    enable_rls()
