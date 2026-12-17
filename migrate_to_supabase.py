"""Migration script: Move existing memories.json data to Supabase.

Usage:
    python migrate_to_supabase.py

Environment variables required:
    SUPABASE_URL      - Your Supabase project URL
    SUPABASE_ANON_KEY - Your Supabase anon key
    MIGRATE_USER_ID   - User ID to assign existing memories to

The script reads existing memories.json and inserts each memory into Supabase
associated with the specified user_id.

Existing memories.json is NOT deleted - you should manually verify migration
success before deleting it.

Duplicate prevention: existing records in Supabase are skipped based on
(id, user_id) pairs to prevent duplicate migration runs.
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from supabase import create_client

PROJECT_ROOT = Path(__file__).resolve().parent


def main():
    load_dotenv(PROJECT_ROOT / ".env")

    supabase_url = os.getenv("SUPABASE_URL")
    supabase_key = os.getenv("SUPABASE_ANON_KEY")
    target_user_id = os.getenv("MIGRATE_USER_ID")

    if not supabase_url or not supabase_key:
        print("ERROR: SUPABASE_URL and SUPABASE_ANON_KEY must be set in .env")
        sys.exit(1)

    if not target_user_id:
        target_user_id = input("Enter the user_id to assign migrated memories to: ").strip()
        if not target_user_id:
            print("ERROR: user_id is required")
            sys.exit(1)

    # Validate that the target user_id exists in Supabase auth.users
    client = create_client(supabase_url, supabase_key)
    try:
        result = client.auth.admin.list_users()
        existing_user_ids = {u.id for u in result.users}
        if target_user_id not in existing_user_ids:
            print(f"ERROR: User ID '{target_user_id}' does not exist in Supabase auth.users.")
            print(f"Existing user IDs: {', '.join(existing_user_ids) if existing_user_ids else '(none)'}")
            sys.exit(1)
    except Exception as exc:
        print(f"WARNING: Could not validate user existence: {exc}")
        print("Proceeding anyway - migration may fail if user_id is invalid.")

    # Load existing memories
    memories_path = PROJECT_ROOT / "memories.json"
    if not memories_path.exists():
        print("No memories.json found - nothing to migrate")
        return

    with open(memories_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    memories = data.get("memories", data if isinstance(data, list) else [])
    if not memories:
        print("No memories found in memories.json")
        return

    print(f"Found {len(memories)} memory(ies) to migrate")

    # Check for existing memories for this user to prevent duplicates
    try:
        existing = (
            client.table("memories")
            .select("id")
            .eq("user_id", target_user_id)
            .execute()
        )
        existing_ids = {row["id"] for row in (existing.data or [])}
    except Exception as exc:
        print(f"WARNING: Could not check existing memories: {exc}")
        existing_ids = set()

    # Insert each memory
    success_count = 0
    fail_count = 0
    skip_count = 0
    for mem in memories:
        mem_id = mem.get("id")
        if mem_id in existing_ids:
            skip_count += 1
            print(f"  Skipping duplicate: {mem.get('title', 'unknown')}")
            continue
        try:
            result = client.table("memories").insert({
                "id": mem_id,
                "user_id": target_user_id,
                "title": mem.get("title", ""),
                "content": mem.get("content", ""),
                "category": mem.get("category", "General"),
                "tags": mem.get("tags", []),
                "keywords": mem.get("keywords", []),
                "created_at": mem.get("created_at"),
                "updated_at": mem.get("created_at"),
            }).execute()

            if result.data:
                success_count += 1
                existing_ids.add(mem_id)
            else:
                fail_count += 1
                print(f"  Failed to insert: {mem.get('title', 'unknown')}")
        except Exception as exc:
            fail_count += 1
            print(f"  Failed to insert {mem.get('title', 'unknown')}: {exc}")

    print(f"\nMigration complete: {success_count} succeeded, {skip_count} skipped (duplicates), {fail_count} failed")
    print(f"All memories assigned to user_id: {target_user_id}")
    print(f"\nmemories.json has NOT been deleted. Review and delete manually after verifying migration success.")


if __name__ == "__main__":
    main()
