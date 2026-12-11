"""PostgreSQL Row-Level Security (RLS) SQL helpers for tenant-isolated tables."""


def build_enable_rls_sql(table_name: str) -> str:
    return f"""
    ALTER TABLE {table_name} ENABLE ROW LEVEL SECURITY;
    ALTER TABLE {table_name} FORCE ROW LEVEL SECURITY;
    DROP POLICY IF EXISTS {table_name}_tenant_isolation ON {table_name};
    CREATE POLICY {table_name}_tenant_isolation ON {table_name}
        USING (
            current_setting('app.current_school_id', true) IS NOT NULL
            AND current_setting('app.current_school_id', true) <> ''
            AND school_id = current_setting('app.current_school_id', true)::uuid
        )
        WITH CHECK (
            current_setting('app.current_school_id', true) IS NOT NULL
            AND current_setting('app.current_school_id', true) <> ''
            AND school_id = current_setting('app.current_school_id', true)::uuid
        );
    """
