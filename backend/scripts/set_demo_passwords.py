#!/usr/bin/env python3
"""Safely set password Password@123 for the KNOWN demo accounts only.
Unlike hash_seed_passwords.py it never touches any other user. Run from backend/."""
import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from app.core.database import init_db_pool, execute_write
from app.core.security import hash_password
EMAILS = ["owner@shayancricket.pk","manager.gulshan@shayancricket.pk","manager.dha@shayancricket.pk",
 "coach.asif@shayancricket.pk","accounts.gulshan@shayancricket.pk","player.ahmed@email.com",
 "player.ali@email.com","parent.hassan@email.com","parent.nadia@email.com"]
init_db_pool(); h = hash_password("Password@123")
for e in EMAILS:
    n = execute_write("UPDATE users SET password_hash=%s, failed_login_count=0, locked_until=NULL WHERE email=%s", (h, e))
    print(("updated " if n else "not found ") + e)
