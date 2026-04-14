# -*- coding: utf-8 -*-
"""
Companies House Network Mapper

Searches the Companies House API for a person by name, then builds a network
map showing:
  - The person and the companies they are associated with
  - Other officers within those companies
  - Companies those officers are associated with

Usage:
    python companies_house_network.py "John Smith"

The API key must be provided via the COMPANIES_HOUSE_API_KEY environment
variable or in a .env file in the same directory.

@author: Dan Thorne
"""

import os
import sys
import time
import argparse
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


def load_api_key():
    """Load the API key from environment or a .env file."""
    key = os.environ.get("COMPANIES_HOUSE_API_KEY")
    if key:
        return key

    # Try loading from a .env file in the script directory
    env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), ".env")
    if os.path.exists(env_path):
        with open(env_path, encoding="utf-8") as fh:
            for line in fh:
                line = line.strip()
                if line and not line.startswith("#") and "=" in line:
                    k, v = line.split("=", 1)
                    if k.strip() == "COMPANIES_HOUSE_API_KEY":
                        return v.strip()

    print("Error: COMPANIES_HOUSE_API_KEY not set.")
    print("Set it as an environment variable or create a .env file.")
    print("See .env.example for the expected format.")
    sys.exit(1)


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


# ---------------------------------------------------------------------------
# Network building
# ---------------------------------------------------------------------------

def build_network(search_name, api_key, max_results=5):
    """
    Build a two-level network graph:

    Level 0 – The searched person(s)
    Level 1 – Companies associated with the searched person(s)
    Level 2 – Other officers of those companies
    Level 3 – Companies associated with those officers

    Returns a networkx.Graph and a dict of node metadata.
    """
    G = nx.Graph()
    node_meta = {}  # node_id -> {label, type, ...}
    seen_officers = set()
    seen_companies = set()

    # ---- Level 0: Search for the person ----
    print(f"Searching for officers matching '{search_name}' …")
    officers = search_officers(search_name, api_key, max_results=max_results)

    if not officers:
        print("No officers found for that name.")
        return G, node_meta

    # Take the top result(s)
    for officer in officers:
        officer_name = officer.get("title") or officer.get("name", "Unknown")
        officer_id = officer.get("links", {}).get("self", "")
        if not officer_id:
            continue
        # Extract the officer ID from the self link (e.g. /officers/abc123)
        officer_id = officer_id.rstrip("/appointments").rstrip("/")
        officer_key = f"officer:{officer_id}"

        if officer_key in seen_officers:
            continue
        seen_officers.add(officer_key)

        G.add_node(officer_key)
        node_meta[officer_key] = {
            "label": officer_name,
            "type": "person_primary",
        }
        print(f"  Found officer: {officer_name}")

        # ---- Level 1: Get companies for this officer ----
        appointments = get_officer_appointments(
            officer_id.split("/officers/")[-1], api_key
        )
        for appt in appointments:
            company = appt.get("appointed_to", {})
            company_number = company.get("company_number", "")
            company_name = company.get("company_name", appt.get("name", "Unknown"))
            officer_role = appt.get("officer_role", "")
            if not company_number:
                continue

            company_key = f"company:{company_number}"
            if company_key not in seen_companies:
                seen_companies.add(company_key)
                G.add_node(company_key)
                node_meta[company_key] = {
                    "label": company_name,
                    "type": "company",
                    "company_number": company_number,
                }
                print(f"    Company: {company_name} ({company_number})")

            G.add_edge(officer_key, company_key, role=officer_role)

            # ---- Level 2: Get other officers of this company ----
            co_officers = get_company_officers(company_number, api_key)
            for co in co_officers:
                co_name = co.get("name", "Unknown")
                co_link = co.get("links", {}).get("officer", {}).get("appointments", "")
                co_role = co.get("officer_role", "")
                # Extract officer id from link like /officers/{id}/appointments
                co_id = ""
                if "/officers/" in co_link:
                    parts = co_link.split("/officers/")
                    if len(parts) > 1:
                        co_id = parts[1].split("/")[0]
                if not co_id:
                    continue

                co_officer_key = f"officer:/officers/{co_id}"
                if co_officer_key not in seen_officers:
                    seen_officers.add(co_officer_key)
                    G.add_node(co_officer_key)
                    node_meta[co_officer_key] = {
                        "label": co_name,
                        "type": "person_secondary",
                    }
                    print(f"      Officer: {co_name}")

                    # ---- Level 3: Companies for the secondary officer ----
                    co_appointments = get_officer_appointments(co_id, api_key)
                    for co_appt in co_appointments:
                        co_company = co_appt.get("appointed_to", {})
                        co_company_number = co_company.get("company_number", "")
                        co_company_name = co_company.get("company_name",
                                                         co_appt.get("name", "Unknown"))
                        co_appt_role = co_appt.get("officer_role", "")
                        if not co_company_number:
                            continue

                        co_company_key = f"company:{co_company_number}"
                        if co_company_key not in seen_companies:
                            seen_companies.add(co_company_key)
                            G.add_node(co_company_key)
                            node_meta[co_company_key] = {
                                "label": co_company_name,
                                "type": "company",
                                "company_number": co_company_number,
                            }
                            print(f"        Company: {co_company_name} ({co_company_number})")

                        G.add_edge(co_officer_key, co_company_key, role=co_appt_role)

                # Always add edge from this co-officer to the company
                if G.has_node(co_officer_key):
                    G.add_edge(co_officer_key, company_key, role=co_role)

    return G, node_meta


# ---------------------------------------------------------------------------
# Visualisation
# ---------------------------------------------------------------------------

COLOURS = {
    "person_primary": "#e74c3c",   # red – searched person
    "person_secondary": "#3498db", # blue – associated person
    "company": "#2ecc71",          # green – company
}

SIZES = {
    "person_primary": 30,
    "person_secondary": 20,
    "company": 25,
}

SHAPES = {
    "person_primary": "dot",
    "person_secondary": "dot",
    "company": "square",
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
        ntype = meta.get("type", "company")
        title = label
        if ntype == "company":
            title = f"{label}\n({meta.get('company_number', '')})"
        net.add_node(
            node_id,
            label=label,
            title=title,
            color=COLOURS.get(ntype, "#aaaaaa"),
            size=SIZES.get(ntype, 20),
            shape=SHAPES.get(ntype, "dot"),
        )

    for u, v, data in G.edges(data=True):
        role = data.get("role", "")
        net.add_edge(u, v, title=role)

    net.write_html(output_file)
    print(f"\nNetwork map saved to {output_file}")
    print(f"  Nodes: {G.number_of_nodes()}  Edges: {G.number_of_edges()}")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------

def main():
    parser = argparse.ArgumentParser(
        description="Build a Companies House network map for a person."
    )
    parser.add_argument(
        "name",
        help="Full name of the person to search for (e.g. 'John Smith')",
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
    args = parser.parse_args()

    api_key = load_api_key()

    G, node_meta = build_network(args.name, api_key, max_results=args.results)

    if G.number_of_nodes() == 0:
        print("No network data to visualise.")
        sys.exit(0)

    visualise(G, node_meta, output_file=args.output)


if __name__ == "__main__":
    main()
