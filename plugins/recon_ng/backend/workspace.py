"""Reading a recon-ng workspace (data.db) and turning new rows into graph data."""
import sqlite3
from contextlib import closing
from pathlib import Path

from app.sdk import EdgeOut, EntityOut, InputEntity

TABLES = ("domains", "hosts", "contacts", "netblocks", "ports", "profiles", "companies")


def _connect(db_path: Path) -> sqlite3.Connection:
    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    conn.row_factory = sqlite3.Row
    return conn


def _tables(conn: sqlite3.Connection) -> set[str]:
    return {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table'")}


def snapshot(db_path: Path) -> dict[str, int]:
    """Highest rowid per table now (0 if the workspace or table does not exist yet)."""
    if not db_path.exists():
        return {t: 0 for t in TABLES}
    with closing(_connect(db_path)) as conn:
        present = _tables(conn)
        return {t: (conn.execute(f"SELECT COALESCE(MAX(rowid), 0) FROM {t}").fetchone()[0] if t in present else 0)
                for t in TABLES}


def new_rows(db_path: Path, before: dict[str, int]) -> dict[str, list[dict]]:
    """Rows added since `before` (table names come from TABLES, never from input)."""
    if not db_path.exists():
        return {t: [] for t in TABLES}
    with closing(_connect(db_path)) as conn:
        present = _tables(conn)
        return {t: ([dict(r) for r in conn.execute(f"SELECT * FROM {t} WHERE rowid > ?", (before.get(t, 0),))]
                    if t in present else []) for t in TABLES}


def _v(row: dict, key: str) -> str:
    return str(row.get(key) or "").strip()


def to_graph(rows: dict[str, list[dict]], inputs: list[InputEntity]) -> list[EntityOut | EdgeOut]:
    """Map recon-ng rows to entities/edges and link them to the inputs where the link is clear."""
    out: list[EntityOut | EdgeOut] = []
    made: list[tuple[str, str]] = []

    def ent(type_: str, value: str, label: str | None = None, attrs: dict | None = None) -> None:
        out.append(EntityOut(type_, value, label, {k: v for k, v in (attrs or {}).items() if v}))
        made.append((type_, value))

    for r in rows["domains"]:
        if d := _v(r, "domain"):
            ent("domain", d)
    for r in rows["hosts"]:
        host, ip = _v(r, "host"), _v(r, "ip_address")
        if host:
            ent("host", host, attrs={"region": _v(r, "region"), "country": _v(r, "country")})
        if ip:
            ent("ip", ip)
        if host and ip:
            out.append(EdgeOut("host", host, "ip", ip, "resolves_to"))
    for r in rows["contacts"]:
        email = _v(r, "email")
        name = " ".join(filter(None, (_v(r, "first_name"), _v(r, "middle_name"), _v(r, "last_name"))))
        if email:
            ent("email", email)
        if name:
            ent("person", name, attrs={"title": _v(r, "title"), "region": _v(r, "region"), "phone": _v(r, "phone")})
        if email and name:
            out.append(EdgeOut("person", name, "email", email, "has_email"))
    for r in rows["netblocks"]:
        if nb := _v(r, "netblock"):
            ent("netblock", nb)
    for r in rows["ports"]:
        ip, port = _v(r, "ip_address"), _v(r, "port")
        if ip and port:
            value = f"{ip}:{port}/{_v(r, 'protocol') or 'tcp'}"
            ent("ip", ip)
            ent("port", value, attrs={"banner": _v(r, "banner"), "host": _v(r, "host")})
            out.append(EdgeOut("ip", ip, "port", value, "has_port"))
    for r in rows["profiles"]:
        user, url = _v(r, "username"), _v(r, "url")
        if user:
            ent("username", user)
        if url:
            ent("url", url, attrs={"resource": _v(r, "resource"), "category": _v(r, "category")})
        if user and url:
            out.append(EdgeOut("username", user, "url", url, "has_profile"))
    for r in rows["companies"]:
        if c := _v(r, "company"):
            ent("company", c, attrs={"description": _v(r, "description")})

    linked: set[tuple[str, str]] = set()
    for e in inputs:  # hosts/domains under an input domain belong to it
        if e.type in {"domain", "host"}:
            for t, v in made:
                if t in {"host", "domain"} and v.lower().endswith("." + e.value.lower()):
                    out.append(EdgeOut(e.type, e.value, t, v, "has_subdomain" if t == "domain" else "has_host"))
                    linked.add((t, v))
    if len(inputs) == 1:  # one input: everything else was found from it
        src = inputs[0]
        for t, v in dict.fromkeys(made):
            if (t, v) not in linked and (t, v.lower()) != (src.type, src.value.lower()) and t not in {"port"}:
                out.append(EdgeOut(src.type, src.value, t, v, "recon"))
    return out
