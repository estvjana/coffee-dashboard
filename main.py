# ==========================================================
# Project 4 – Data Collection & Streamlit App
# Author: Ana J. Abreu Estevez
# Course: DTSX 3601-002
# Date: 2025-10-02
# ==========================================================
import os
from dotenv import load_dotenv
from supabase import create_client, Client

from streamlit_run import collect_raw_blob, structure_blob, load_to_supabase


def get_client() -> Client:
    """Create and return a Supabase client using .env values."""
    load_dotenv()
    url = os.getenv("SUPABASE_URL")
    key = os.getenv("SUPABASE_KEY")
    if not url or not key:
        raise RuntimeError("Missing SUPABASE_URL or SUPABASE_KEY in .env")
    return create_client(url, key)


def show_sample_rows(limit: int = 5) -> None:
    """Print a few rows from the products table to confirm inserts."""
    sb = get_client()
    response = sb.table("products").select("*").limit(limit).execute()
    print("Rows returned:", len(response.data))
    for row in response.data:
        print(row)


if __name__ == "__main__":
    # scrape -> data/raw_blob.txt
    print(collect_raw_blob())

    # LLM -> JSON -> data/structured.json
    print("RUNNING: Structurer")
    print(structure_blob())

    # JSON -> Supabase 
    print("RUNNING: Loader (Supabase!)")
    print(load_to_supabase())

    # pull a few rows back from Supabase
    show_sample_rows(limit=5)
