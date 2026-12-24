import os
import psycopg2
from dotenv import load_dotenv

# Read local settings before looking up the database address.
load_dotenv()
DATABASE_URL = os.getenv("DATABASE_URL")

def get_connection():
    # Stop here if we do not know which database to open.
    if not DATABASE_URL:
        raise ValueError("DATABASE_URL is not set in environment variables")

    # The caller closes this connection when it finishes reading or writing.
    conn = psycopg2.connect(DATABASE_URL)
    
    return conn