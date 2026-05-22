"""TextToSQL task — natural-language questions to SQL over the Chinook DB.

This is CACR's heterogeneous task: an easy single-table SELECT is well
within a tiny model's reach, while a hard multi-join / window-function
query needs a stronger one — so routing has a real decision to make.

DATA
    The Chinook sample database (tasks/chinook.db) — a public, freely
    redistributable SQLite database modelling a digital music store
    (https://github.com/lerocha/chinook-database). The natural-language
    questions and gold SQL in EXAMPLES were authored independently against
    the public Chinook schema for this benchmark.

EVALUATION — execution match (denotation accuracy)
    The standard text-to-SQL metric: run the model's SQL and the gold SQL
    against the database and compare the result sets. Score 1.0 if the rows
    match (order-insensitive, floats rounded to 2dp), else 0.0 — including
    0.0 when the model's SQL fails to execute. The database is opened
    read-only so a malformed query cannot mutate it.

DIFFICULTY TIERS
    easy   — single-table SELECT / COUNT / ORDER BY / LIMIT
    medium — two-table JOIN, GROUP BY, HAVING
    hard   — subqueries, 3+ table joins, window functions
"""

import os
import re
import sqlite3
from typing import Any

from tasks.base import Task

_DB_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "chinook.db")

# Compact schema handed to the model in the prompt.
SCHEMA = """Tables (SQLite — the "Chinook" digital music store):
Artist(ArtistId, Name)
Album(AlbumId, Title, ArtistId)
Track(TrackId, Name, AlbumId, MediaTypeId, GenreId, Composer, Milliseconds, Bytes, UnitPrice)
Genre(GenreId, Name)
MediaType(MediaTypeId, Name)
Playlist(PlaylistId, Name)
PlaylistTrack(PlaylistId, TrackId)
Invoice(InvoiceId, CustomerId, InvoiceDate, BillingAddress, BillingCity, BillingState, BillingCountry, BillingPostalCode, Total)
InvoiceLine(InvoiceLineId, InvoiceId, TrackId, UnitPrice, Quantity)
Customer(CustomerId, FirstName, LastName, Company, Address, City, State, Country, PostalCode, Phone, Fax, Email, SupportRepId)
Employee(EmployeeId, LastName, FirstName, Title, ReportsTo, BirthDate, HireDate, Address, City, State, Country, PostalCode, Phone, Fax, Email)
"""

EXAMPLES = [
    # ===================================================================
    # EASY (10) — single-table SELECT / COUNT / ORDER BY / LIMIT
    # ===================================================================
    {
        "complexity": "easy",
        "question": "List the names of all artists.",
        "gold_sql": "SELECT Name FROM Artist",
    },
    {
        "complexity": "easy",
        "question": "How many tracks are in the database?",
        "gold_sql": "SELECT COUNT(*) FROM Track",
    },
    {
        "complexity": "easy",
        "question": "What are the names of all music genres?",
        "gold_sql": "SELECT Name FROM Genre",
    },
    {
        "complexity": "easy",
        "question": "List the titles of all albums.",
        "gold_sql": "SELECT Title FROM Album",
    },
    {
        "complexity": "easy",
        "question": "How many customers are in the database?",
        "gold_sql": "SELECT COUNT(*) FROM Customer",
    },
    {
        "complexity": "easy",
        "question": "Show the first and last name of every employee.",
        "gold_sql": "SELECT FirstName, LastName FROM Employee",
    },
    {
        "complexity": "easy",
        "question": "What are the names of the five longest tracks by duration in milliseconds?",
        "gold_sql": "SELECT Name FROM Track ORDER BY Milliseconds DESC LIMIT 5",
    },
    {
        "complexity": "easy",
        "question": "List every distinct billing country that appears in the invoices.",
        "gold_sql": "SELECT DISTINCT BillingCountry FROM Invoice",
    },
    {
        "complexity": "easy",
        "question": "How many playlists are there?",
        "gold_sql": "SELECT COUNT(*) FROM Playlist",
    },
    {
        "complexity": "easy",
        "question": "List the names of all media types.",
        "gold_sql": "SELECT Name FROM MediaType",
    },

    # ===================================================================
    # MEDIUM (10) — two-table JOIN, GROUP BY, HAVING
    # ===================================================================
    {
        "complexity": "medium",
        "question": "List each album title together with the name of its artist.",
        "gold_sql": "SELECT Album.Title, Artist.Name FROM Album "
                    "JOIN Artist ON Album.ArtistId = Artist.ArtistId",
    },
    {
        "complexity": "medium",
        "question": "How many tracks belong to each genre? Show the genre name and the count.",
        "gold_sql": "SELECT Genre.Name, COUNT(*) FROM Track "
                    "JOIN Genre ON Track.GenreId = Genre.GenreId GROUP BY Genre.Name",
    },
    {
        "complexity": "medium",
        "question": "What is the total invoice amount for each billing country?",
        "gold_sql": "SELECT BillingCountry, SUM(Total) FROM Invoice GROUP BY BillingCountry",
    },
    {
        "complexity": "medium",
        "question": "List the names of all tracks on the album titled 'Let There Be Rock'.",
        "gold_sql": "SELECT Track.Name FROM Track "
                    "JOIN Album ON Track.AlbumId = Album.AlbumId "
                    "WHERE Album.Title = 'Let There Be Rock'",
    },
    {
        "complexity": "medium",
        "question": "How many albums does each artist have? Show the artist name and album count.",
        "gold_sql": "SELECT Artist.Name, COUNT(*) FROM Album "
                    "JOIN Artist ON Album.ArtistId = Artist.ArtistId GROUP BY Artist.Name",
    },
    {
        "complexity": "medium",
        "question": "Which five customers have spent the most in total? Show first name, "
                    "last name, and total spent.",
        "gold_sql": "SELECT Customer.FirstName, Customer.LastName, SUM(Invoice.Total) "
                    "FROM Customer JOIN Invoice ON Customer.CustomerId = Invoice.CustomerId "
                    "GROUP BY Customer.CustomerId ORDER BY SUM(Invoice.Total) DESC LIMIT 5",
    },
    {
        "complexity": "medium",
        "question": "Which genres have more than 100 tracks? List the genre names.",
        "gold_sql": "SELECT Genre.Name FROM Track "
                    "JOIN Genre ON Track.GenreId = Genre.GenreId "
                    "GROUP BY Genre.Name HAVING COUNT(*) > 100",
    },
    {
        "complexity": "medium",
        "question": "What is the average track duration in milliseconds for each genre?",
        "gold_sql": "SELECT Genre.Name, AVG(Track.Milliseconds) FROM Track "
                    "JOIN Genre ON Track.GenreId = Genre.GenreId GROUP BY Genre.Name",
    },
    {
        "complexity": "medium",
        "question": "How many invoices does each customer have? Show first name, last name, "
                    "and invoice count.",
        "gold_sql": "SELECT Customer.FirstName, Customer.LastName, COUNT(*) "
                    "FROM Customer JOIN Invoice ON Customer.CustomerId = Invoice.CustomerId "
                    "GROUP BY Customer.CustomerId",
    },
    {
        "complexity": "medium",
        "question": "List each employee's first and last name together with the first and "
                    "last name of the employee they report to.",
        "gold_sql": "SELECT e.FirstName, e.LastName, m.FirstName, m.LastName "
                    "FROM Employee e JOIN Employee m ON e.ReportsTo = m.EmployeeId",
    },

    # ===================================================================
    # HARD (10) — subqueries, 3+ table joins, window functions
    # ===================================================================
    {
        "complexity": "hard",
        "question": "Show the track name, album title, and artist name for the five longest "
                    "tracks by duration.",
        "gold_sql": "SELECT Track.Name, Album.Title, Artist.Name FROM Track "
                    "JOIN Album ON Track.AlbumId = Album.AlbumId "
                    "JOIN Artist ON Album.ArtistId = Artist.ArtistId "
                    "ORDER BY Track.Milliseconds DESC LIMIT 5",
    },
    {
        "complexity": "hard",
        "question": "What is the total revenue (unit price times quantity) for each genre?",
        "gold_sql": "SELECT Genre.Name, SUM(InvoiceLine.UnitPrice * InvoiceLine.Quantity) "
                    "FROM InvoiceLine JOIN Track ON InvoiceLine.TrackId = Track.TrackId "
                    "JOIN Genre ON Track.GenreId = Genre.GenreId GROUP BY Genre.Name",
    },
    {
        "complexity": "hard",
        "question": "List the customers whose total spending is greater than the average "
                    "total spending across all customers. Show first name, last name, and total.",
        "gold_sql": "SELECT Customer.FirstName, Customer.LastName, SUM(Invoice.Total) AS t "
                    "FROM Customer JOIN Invoice ON Customer.CustomerId = Invoice.CustomerId "
                    "GROUP BY Customer.CustomerId "
                    "HAVING t > (SELECT AVG(ct) FROM "
                    "(SELECT SUM(Total) AS ct FROM Invoice GROUP BY CustomerId))",
    },
    {
        "complexity": "hard",
        "question": "For each media type, find the longest track by duration. Show the media "
                    "type name, the track name, and the duration in milliseconds.",
        "gold_sql": "SELECT mt, tn, ms FROM ("
                    "SELECT MediaType.Name AS mt, Track.Name AS tn, Track.Milliseconds AS ms, "
                    "RANK() OVER (PARTITION BY Track.MediaTypeId "
                    "ORDER BY Track.Milliseconds DESC) AS rk "
                    "FROM Track JOIN MediaType ON Track.MediaTypeId = MediaType.MediaTypeId"
                    ") WHERE rk = 1",
    },
    {
        "complexity": "hard",
        "question": "Rank the genres by total revenue. Show genre name, total revenue, and rank.",
        "gold_sql": "SELECT Genre.Name, "
                    "SUM(InvoiceLine.UnitPrice * InvoiceLine.Quantity) AS rev, "
                    "RANK() OVER (ORDER BY SUM(InvoiceLine.UnitPrice * InvoiceLine.Quantity) DESC) "
                    "FROM InvoiceLine JOIN Track ON InvoiceLine.TrackId = Track.TrackId "
                    "JOIN Genre ON Track.GenreId = Genre.GenreId GROUP BY Genre.GenreId",
    },
    {
        "complexity": "hard",
        "question": "Which artists have no albums? List their names.",
        "gold_sql": "SELECT Name FROM Artist WHERE ArtistId NOT IN "
                    "(SELECT ArtistId FROM Album WHERE ArtistId IS NOT NULL)",
    },
    {
        "complexity": "hard",
        "question": "Show each invoice's date and total, plus the running total of all invoice "
                    "amounts ordered by date.",
        "gold_sql": "SELECT InvoiceDate, Total, "
                    "SUM(Total) OVER (ORDER BY InvoiceDate, InvoiceId) FROM Invoice",
    },
    {
        "complexity": "hard",
        "question": "For each playlist, show its name and the number of distinct genres "
                    "among its tracks.",
        "gold_sql": "SELECT Playlist.Name, COUNT(DISTINCT Track.GenreId) "
                    "FROM Playlist "
                    "JOIN PlaylistTrack ON Playlist.PlaylistId = PlaylistTrack.PlaylistId "
                    "JOIN Track ON PlaylistTrack.TrackId = Track.TrackId "
                    "GROUP BY Playlist.PlaylistId",
    },
    {
        "complexity": "hard",
        "question": "List the names of tracks whose duration is longer than the average "
                    "duration of all tracks in their own genre.",
        "gold_sql": "SELECT Name FROM Track t WHERE Milliseconds > "
                    "(SELECT AVG(Milliseconds) FROM Track t2 WHERE t2.GenreId = t.GenreId)",
    },
    {
        "complexity": "hard",
        "question": "Show the album title and the total duration of its tracks, for albums "
                    "whose total track duration exceeds the average total duration across all albums.",
        "gold_sql": "SELECT Album.Title, SUM(Track.Milliseconds) AS d "
                    "FROM Album JOIN Track ON Album.AlbumId = Track.AlbumId "
                    "GROUP BY Album.AlbumId HAVING d > "
                    "(SELECT AVG(td) FROM (SELECT SUM(Milliseconds) AS td FROM Track "
                    "GROUP BY AlbumId))",
    },
]


# ── Evaluation: execution match against the Chinook DB ──────────────────

def _run_sql(sql: str) -> list | None:
    """Execute SQL read-only against Chinook. Returns rows, or None on any
    error (so a non-executing model query scores 0.0)."""
    try:
        conn = sqlite3.connect(f"file:{_DB_PATH}?mode=ro", uri=True)
        try:
            rows = conn.execute(sql).fetchall()
        finally:
            conn.close()
        return rows
    except Exception:  # noqa: BLE001
        return None


def _normalize(rows: list) -> list:
    """Order-insensitive, float-rounded form for comparing result sets."""
    norm = []
    for row in rows:
        norm.append(tuple(
            round(v, 2) if isinstance(v, float) else v for v in row
        ))
    # Total ordering across mixed types via (type-name, str-value) key.
    return sorted(norm, key=lambda r: tuple((type(v).__name__, str(v)) for v in r))


def _extract_sql(output: str) -> str:
    """Pull the SQL out of a model response — strip ``` fences and a
    leading 'SQL:' label, keep the first statement."""
    text = (output or "").strip()
    fence = re.search(r"```(?:sql)?\s*(.+?)```", text, re.S | re.I)
    if fence:
        text = fence.group(1).strip()
    text = re.sub(r"^\s*sql\s*:?\s*", "", text, flags=re.I)
    return text.split(";")[0].strip()


class TextToSQL(Task):
    family = "generation"
    complexity = "mixed"
    threshold = 0.7

    def examples(self) -> list[dict[str, Any]]:
        return EXAMPLES

    def prompt(self, example: dict[str, Any]) -> str:
        return (
            "You are a SQL expert. Given this SQLite schema:\n\n"
            f"{SCHEMA}\n"
            "Write a single SQL query that answers this question:\n"
            f"{example['question']}\n\n"
            "Respond with ONLY the SQL query — no explanation, no markdown."
        )

    def eval(self, example: dict[str, Any], output: str) -> float:
        candidate = _extract_sql(output)
        if not candidate:
            return 0.0
        gold_rows = _run_sql(example["gold_sql"])
        cand_rows = _run_sql(candidate)
        if gold_rows is None or cand_rows is None:
            return 0.0
        return 1.0 if _normalize(gold_rows) == _normalize(cand_rows) else 0.0
