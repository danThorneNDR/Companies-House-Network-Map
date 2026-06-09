# -*- coding: utf-8 -*-
"""
Companies House Network Mapper

Searches the Companies House API for a person by name, then builds a network
map showing:
  - The person and the companies they are associated with
  - Other officers within those companies
  - Companies those officers are associated with

Usage:
    python companies_house_network.py John Smith
    python companies_house_network.py DpBAo5ebPjnVNnAy1li4iCqVRK0
    python companies_house_network.py https://find-and-update.company-information.service.gov.uk/officers/DpBAo5ebPjnVNnAy1li4iCqVRK0/appointments

The API key must be provided via the COMPANIES_HOUSE_API_KEY environment
variable or in a .env file in the same directory.

@author: Dan Thorne
"""

import os
import sys
import time
import re
import csv
import argparse
from itertools import combinations
import requests
from requests.auth import HTTPBasicAuth
import networkx as nx
from pyvis.network import Network


# ---------------------------------------------------------------------------
# Configuration
# ---------------------------------------------------------------------------

API_BASE_URL = "https://api.company-information.service.gov.uk"

# Rate-limiting: Companies House allows 600 requests per 5 minutes.
REQUEST_DELAY = 0.5  # seconds between requests


def _normalise_api_key(value):
    """Strip whitespace and optional wrapping quotes from API keys."""
    return value.strip().strip('"').strip("'")


def load_api_key():
    """Load the API key from environment or a .env file."""
    key = os.environ.get("COMPANIES_HOUSE_API_KEY")
    if key:
        return _normalise_api_key(key)

    # Try loading from a .env file in the script directory
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip() == "COMPANIES_HOUSE_API_KEY":
                        return _normalise_api_key(v)

    print("Error: COMPANIES_HOUSE_API_KEY not set.")
    print("Set it as an environment variable or create a .env file.")
    print("See .env.example for the expected format.")
    sys.exit(1)


def extract_officer_id(value):
    """Extract an officer ID from raw ID input, API path, or website URL."""
    if not value:
        return ""
    cleaned = value.strip()
    if "/officers/" in cleaned:
        cleaned = cleaned.split("/officers/", 1)[1]
    elif cleaned.startswith("officers/"):
        cleaned = cleaned[len("officers/"):]
    cleaned = cleaned.split("?", 1)[0].split("#", 1)[0].strip("/")
    if "/" in cleaned:
        cleaned = cleaned.split("/", 1)[0]
    return cleaned


def looks_like_officer_input(value):
    """Heuristically detect officer-id style input."""
    if not value:
        return False
    candidate = value.strip()
    if "/officers/" in candidate or candidate.startswith("officers/"):
        return True
    if " " in candidate:
        return False
    return bool(re.fullmatch(r"[A-Za-z0-9_-]{20,}", candidate))


# ---------------------------------------------------------------------------
# Companies House API helpers
# ---------------------------------------------------------------------------

def _get(endpoint, api_key, params=None):
    """Make an authenticated GET request to the Companies House API."""
    url = f"{API_BASE_URL}{endpoint}"
    auth = HTTPBasicAuth(api_key, "")
    try:
        resp = requests.get(url, auth=auth, params=params, timeout=30)
    except requests.exceptions.ConnectionError:
        print(f"  Connection error reaching {url}")
        return None
    except requests.exceptions.Timeout:
        print(f"  Request timed out for {url}")
        return None
    time.sleep(REQUEST_DELAY)
    if resp.status_code == 200:
        return resp.json()
    if resp.status_code == 429:
        print("  Rate limited – waiting 60 s …")
        time.sleep(60)
        return _get(endpoint, api_key, params)
    if resp.status_code == 401:
        print("  Authentication failed – check your API key.")
        return None
    return None


def search_officers(name, api_key, max_results=5):
    """Search for officers by name. Returns a list of officer summaries."""
    data = _get("/search/officers", api_key, params={"q": name, "items_per_page": max_results})
    if data and "items" in data:
        return data["items"]
    return []


def get_officer_appointments(officer_id, api_key, max_results=20):
    """Get company appointments for a given officer ID."""
    data = _get(f"/officers/{officer_id}/appointments", api_key,
                params={"items_per_page": max_results})
    if data and "items" in data:
        return data["items"]
    return []


def get_company_officers(company_number, api_key, max_results=20):
    """Get officers for a given company number."""
    data = _get(f"/company/{company_number}/officers", api_key,
                params={"items_per_page": max_results})
    if data and "items" in data:
        return data["items"]
    return []


def _extract_officer_id_from_link(link):
    """Extract officer ID from appointment/self links where present."""
    if not link:
        return ""
    return extract_officer_id(link)


def _officer_key(officer_id):
    """Normalised node key for officer nodes."""
    return f"officer:{officer_id}"


def _company_key(company_number):
    """Normalised node key for company nodes."""
    return f"company:{company_number}"


def _upsert_node(G, node_meta, node_id, label, node_type, level, **extra):
    """Insert a node if missing, otherwise keep the strongest type and lowest level."""
    type_priority = {
        "person_primary": 5,
        "person_secondary": 4,
        "person_tertiary": 3,
        "company_primary": 5,
        "company_secondary": 4,
        "company_tertiary": 3,
    }

    if not G.has_node(node_id):
        G.add_node(node_id)
        node_meta[node_id] = {
            "label": label,
            "type": node_type,
            "level": level,
        }
        node_meta[node_id].update(extra)
        return True

    existing = node_meta.get(node_id, {})
    existing_type = existing.get("type", "")
    if type_priority.get(node_type, 0) > type_priority.get(existing_type, 0):
        existing["type"] = node_type
    existing["level"] = min(level, existing.get("level", level))
    if existing.get("label", "") in ("", "Unknown") and label:
        existing["label"] = label
    for key, value in extra.items():
        if key not in existing or existing[key] in ("", None):
            existing[key] = value
    node_meta[node_id] = existing
    return False


def _merge_edge(G, source, target, edge_type, role="", company_number=""):
    """Merge additional metadata onto an existing edge where needed."""
    if G.has_edge(source, target):
        data = G[source][target]
        edge_types = set(data.get("edge_types", []))
        edge_types.add(edge_type)
        data["edge_types"] = sorted(edge_types)

        if role:
            roles = set(data.get("roles", []))
            roles.add(role)
            data["roles"] = sorted(roles)

        if company_number:
            shared = set(data.get("shared_companies", []))
            shared.add(company_number)
            data["shared_companies"] = sorted(shared)
        return

    edge_data = {"edge_types": [edge_type]}
    if role:
        edge_data["roles"] = [role]
    if company_number:
        edge_data["shared_companies"] = [company_number]
    G.add_edge(source, target, **edge_data)


def _expand_network_from_seed_officers(seed_officers, api_key):
    """Build a layered officer-company network from one or more seed officers."""
    G = nx.Graph()
    node_meta = {}

    seen_secondary = set()
    officer_to_companies = {}
    company_to_officers = {}

    for officer_id, officer_name in seed_officers:
        if not officer_id:
            continue

        primary_officer_key = _officer_key(officer_id)
        _upsert_node(
            G,
            node_meta,
            primary_officer_key,
            officer_name or f"Officer {officer_id}",
            "person_primary",
            level=0,
        )
        print(f"  Found officer: {officer_name or officer_id}")

        primary_appointments = get_officer_appointments(officer_id, api_key)
        for appt in primary_appointments:
            company = appt.get("appointed_to", {})
            company_number = company.get("company_number", "")
            company_name = company.get("company_name", appt.get("name", "Unknown"))
            officer_role = appt.get("officer_role", "")
            if not company_number:
                continue

            primary_company_key = _company_key(company_number)
            is_new_company = _upsert_node(
                G,
                node_meta,
                primary_company_key,
                company_name,
                "company_primary",
                level=1,
                company_number=company_number,
            )
            if is_new_company:
                print(f"    Company: {company_name} ({company_number})")

            _merge_edge(
                G,
                primary_officer_key,
                primary_company_key,
                "appointment_primary",
                role=officer_role,
                company_number=company_number,
            )
            officer_to_companies.setdefault(primary_officer_key, set()).add(primary_company_key)
            company_to_officers.setdefault(primary_company_key, set()).add(primary_officer_key)

            co_officers = get_company_officers(company_number, api_key)
            for co in co_officers:
                co_name = co.get("name", "Unknown")
                co_link = co.get("links", {}).get("officer", {}).get("appointments", "")
                co_role = co.get("officer_role", "")
                co_id = _extract_officer_id_from_link(co_link)
                if not co_id:
                    continue

                secondary_officer_key = _officer_key(co_id)
                is_new_secondary = _upsert_node(
                    G,
                    node_meta,
                    secondary_officer_key,
                    co_name,
                    "person_secondary",
                    level=2,
                )
                if is_new_secondary:
                    print(f"      Officer: {co_name}")

                _merge_edge(
                    G,
                    secondary_officer_key,
                    primary_company_key,
                    "appointment_secondary",
                    role=co_role,
                    company_number=company_number,
                )
                company_to_officers.setdefault(primary_company_key, set()).add(secondary_officer_key)
                officer_to_companies.setdefault(secondary_officer_key, set()).add(primary_company_key)

                if secondary_officer_key != primary_officer_key:
                    _merge_edge(
                        G,
                        secondary_officer_key,
                        primary_officer_key,
                        "co_officer",
                        company_number=company_number,
                    )

                if secondary_officer_key in seen_secondary:
                    continue
                seen_secondary.add(secondary_officer_key)

                secondary_appointments = get_officer_appointments(co_id, api_key)
                for co_appt in secondary_appointments:
                    co_company = co_appt.get("appointed_to", {})
                    co_company_number = co_company.get("company_number", "")
                    co_company_name = co_company.get("company_name", co_appt.get("name", "Unknown"))
                    co_appt_role = co_appt.get("officer_role", "")
                    if not co_company_number:
                        continue

                    secondary_company_key = _company_key(co_company_number)
                    is_new_secondary_company = _upsert_node(
                        G,
                        node_meta,
                        secondary_company_key,
                        co_company_name,
                        "company_secondary",
                        level=3,
                        company_number=co_company_number,
                    )
                    if is_new_secondary_company:
                        print(f"        Company: {co_company_name} ({co_company_number})")

                    _merge_edge(
                        G,
                        secondary_officer_key,
                        secondary_company_key,
                        "appointment_secondary_expanded",
                        role=co_appt_role,
                        company_number=co_company_number,
                    )
                    officer_to_companies.setdefault(secondary_officer_key, set()).add(secondary_company_key)
                    company_to_officers.setdefault(secondary_company_key, set()).add(secondary_officer_key)

                    tertiary_officers = get_company_officers(co_company_number, api_key)
                    for tertiary in tertiary_officers:
                        tertiary_name = tertiary.get("name", "Unknown")
                        tertiary_link = tertiary.get("links", {}).get("officer", {}).get("appointments", "")
                        tertiary_role = tertiary.get("officer_role", "")
                        tertiary_id = _extract_officer_id_from_link(tertiary_link)
                        if not tertiary_id:
                            continue

                        tertiary_officer_key = _officer_key(tertiary_id)
                        _upsert_node(
                            G,
                            node_meta,
                            tertiary_officer_key,
                            tertiary_name,
                            "person_tertiary",
                            level=4,
                        )
                        _merge_edge(
                            G,
                            tertiary_officer_key,
                            secondary_company_key,
                            "appointment_tertiary",
                            role=tertiary_role,
                            company_number=co_company_number,
                        )

                        company_to_officers.setdefault(secondary_company_key, set()).add(tertiary_officer_key)
                        officer_to_companies.setdefault(tertiary_officer_key, set()).add(secondary_company_key)

                        if tertiary_officer_key != secondary_officer_key:
                            _merge_edge(
                                G,
                                tertiary_officer_key,
                                secondary_officer_key,
                                "co_officer",
                                company_number=co_company_number,
                            )

    for company_key, officers in company_to_officers.items():
        company_number = node_meta.get(company_key, {}).get("company_number", "")
        for officer_a, officer_b in combinations(sorted(officers), 2):
            _merge_edge(
                G,
                officer_a,
                officer_b,
                "shared_company",
                company_number=company_number,
            )

    for officer_key, companies in officer_to_companies.items():
        for company_a, company_b in combinations(sorted(companies), 2):
            _merge_edge(
                G,
                company_a,
                company_b,
                "shared_officer",
                company_number=node_meta.get(officer_key, {}).get("label", ""),
            )

    return G, node_meta


# ---------------------------------------------------------------------------
# Network building
# ---------------------------------------------------------------------------

def build_network(search_name, api_key, max_results=5):
    """
    Build a layered network graph:

    Level 0 – The searched person(s)
    Level 1 – Companies associated with the searched person(s)
    Level 2 – Other officers of those companies
    Level 3 – Companies associated with those officers

    Returns a networkx.Graph and a dict of node metadata.
    """
    # ---- Level 0: Search for the person ----
    print(f"Searching for officers matching '{search_name}' …")
    officers = search_officers(search_name, api_key, max_results=max_results)

    if not officers:
        print("No officers found for that name.")
        return nx.Graph(), {}

    seed_officers = []
    for officer in officers:
        officer_name = officer.get("title") or officer.get("name", "Unknown")
        self_link = officer.get("links", {}).get("self", "")
        officer_id = _extract_officer_id_from_link(self_link)
        if officer_id:
            seed_officers.append((officer_id, officer_name))

    if not seed_officers:
        return nx.Graph(), {}

    return _expand_network_from_seed_officers(seed_officers, api_key)


def build_network_from_officer_id(officer_id, api_key, max_results=20):
    """
    Build the same network starting from a known officer ID.

    Returns a networkx.Graph and a dict of node metadata.
    """
    cleaned_id = extract_officer_id(officer_id)
    if not cleaned_id:
        print("No valid officer ID supplied.")
        return nx.Graph(), {}

    print(f"Building network for officer ID '{cleaned_id}' …")
    appointments = get_officer_appointments(cleaned_id, api_key, max_results=max_results)
    if not appointments:
        print("No appointments found for that officer ID.")
        return nx.Graph(), {}

    officer_name = appointments[0].get("name", f"Officer {cleaned_id}")

    return _expand_network_from_seed_officers([(cleaned_id, officer_name)], api_key)


# ---------------------------------------------------------------------------
# Visualisation
# ---------------------------------------------------------------------------

COLOURS = {
    "person_primary": "#e74c3c",   # red – searched person
    "person_secondary": "#3498db", # blue – associated person
    "person_tertiary": "#95a5a6",  # grey – extended network person
    "company_primary": "#2ecc71",  # green – first layer company
    "company_secondary": "#27ae60",# darker green – second layer company
    "company_tertiary": "#16a085", # teal – third layer company
}

SIZES = {
    "person_primary": 30,
    "person_secondary": 20,
    "person_tertiary": 14,
    "company_primary": 25,
    "company_secondary": 21,
    "company_tertiary": 18,
}

SHAPES = {
    "person_primary": "dot",
    "person_secondary": "dot",
    "person_tertiary": "dot",
    "company_primary": "square",
    "company_secondary": "square",
    "company_tertiary": "square",
}

EDGE_STYLES = {
    "appointment_primary": {"color": "#f1c40f", "width": 3, "dashes": False},
    "appointment_secondary": {"color": "#1abc9c", "width": 2, "dashes": False},
    "appointment_secondary_expanded": {"color": "#16a085", "width": 2, "dashes": False},
    "appointment_tertiary": {"color": "#7f8c8d", "width": 1, "dashes": False},
    "co_officer": {"color": "#95a5a6", "width": 1, "dashes": True},
    "shared_company": {"color": "#bdc3c7", "width": 1, "dashes": True},
    "shared_officer": {"color": "#e67e22", "width": 2, "dashes": True},
}


def visualise(G, node_meta, output_file="network.html"):
    """Render the network graph to an interactive HTML file using pyvis."""
    net = Network(
        height="900px",
        width="100%",
        bgcolor="#222222",
        font_color="white",
        directed=False,
    )
    net.barnes_hut(gravity=-5000, central_gravity=0.3, spring_length=150)

    for node_id in G.nodes:
        meta = node_meta.get(node_id, {})
        label = meta.get("label", node_id)
        ntype = meta.get("type", "company_primary")
        title = label
        if ntype.startswith("company"):
            title = f"{label}\n({meta.get('company_number', '')})"
        net.add_node(
            node_id,
            label=label,
            title=title,
            color=COLOURS.get(ntype, "#aaaaaa"),
            size=SIZES.get(ntype, 20),
            shape=SHAPES.get(ntype, "dot"),
            level=meta.get("level", 0),
        )

    for u, v, data in G.edges(data=True):
        edge_types = data.get("edge_types", [])
        roles = data.get("roles", [])
        shared_companies = data.get("shared_companies", [])

        primary_type = edge_types[0] if edge_types else "shared_company"
        style = EDGE_STYLES.get(primary_type, {"color": "#888888", "width": 1, "dashes": False})

        title_parts = []
        if edge_types:
            title_parts.append(f"Types: {', '.join(edge_types)}")
        if roles:
            title_parts.append(f"Roles: {', '.join(roles)}")
        if shared_companies:
            title_parts.append(f"Shared: {', '.join(shared_companies)}")

        net.add_edge(
            u,
            v,
            title="\n".join(title_parts),
            color=style["color"],
            width=style["width"],
            dashes=style["dashes"],
        )

    net.write_html(output_file)
    print(f"\nNetwork map saved to {output_file}")
    print(f"  Nodes: {G.number_of_nodes()}  Edges: {G.number_of_edges()}")


def export_edges_csv(G, node_meta, output_file):
    """Export graph edges to CSV for easy downstream analysis."""
    with open(output_file, "w", newline="", encoding="utf-8") as fh:
        writer = csv.writer(fh)
        writer.writerow([
            "source_id",
            "source_label",
            "source_type",
            "target_id",
            "target_label",
            "target_type",
            "edge_types",
            "roles",
            "shared_context",
        ])
        for source, target, data in G.edges(data=True):
            source_meta = node_meta.get(source, {})
            target_meta = node_meta.get(target, {})
            writer.writerow([
                source,
                source_meta.get("label", source),
                source_meta.get("type", ""),
                target,
                target_meta.get("label", target),
                target_meta.get("type", ""),
                ";".join(data.get("edge_types", [])),
                ";".join(data.get("roles", [])),
                ";".join(data.get("shared_companies", [])),
            ])

    print(f"CSV edge list saved to {output_file}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Build a Companies House network map from a name or officer ID."
    )
    parser.add_argument(
        "query",
        nargs="*",
        help="Person name, officer ID, or full officer URL.",
    )
    parser.add_argument(
        "--officer-id",
        help="Explicit officer ID (or officer URL) to search from.",
    )
    parser.add_argument(
        "-i", "--interactive",
        action="store_true",
        help="Prompt for input in guided mode.",
    )
    parser.add_argument(
        "-o", "--output",
        default="network.html",
        help="Output HTML file (default: network.html)",
    )
    parser.add_argument(
        "-r", "--results",
        type=int,
        default=5,
        help="Max initial search results to process (default: 5)",
    )
    parser.add_argument(
        "--csv",
        help="Optional CSV output file path for edge list export.",
    )
    args = parser.parse_args()

    api_key = load_api_key()

    query = " ".join(args.query).strip()

    if args.interactive or (not query and not args.officer_id):
        print("Enter a full name, officer ID, or Companies House officer URL:")
        query = input("> ").strip()

    if not query and not args.officer_id:
        print("No input provided. Nothing to do.")
        sys.exit(1)

    officer_input = args.officer_id or ""
    if officer_input:
        officer_id = extract_officer_id(officer_input)
        G, node_meta = build_network_from_officer_id(officer_id, api_key, max_results=20)
    elif looks_like_officer_input(query):
        officer_id = extract_officer_id(query)
        G, node_meta = build_network_from_officer_id(officer_id, api_key, max_results=20)
    else:
        G, node_meta = build_network(query, api_key, max_results=args.results)

    if G.number_of_nodes() == 0:
        print("No network data to visualise.")
        sys.exit(0)

    visualise(G, node_meta, output_file=args.output)
    if args.csv:
        export_edges_csv(G, node_meta, args.csv)


if __name__ == "__main__":
    main()
