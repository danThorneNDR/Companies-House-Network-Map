"""Render a Companies House lookup in the GitHub Actions run summary."""

from html import escape
import os
import re

import requests

from companies_house_api import load_api_key, request


class LookupFailure(Exception):
    pass


def fetch(endpoint, key, **params):
    try:
        response = request(endpoint, key, params)
        if response.status_code in (401, 403):
            raise LookupFailure("Access denied. Check the Companies House REST API key.")
        if response.status_code == 429:
            raise LookupFailure("Registry request limit reached. Try again in five minutes.")
        if response.status_code == 404 and re.fullmatch(r"/company/[A-Z0-9]+", endpoint):
            return None
        response.raise_for_status()
        data = response.json()
    except requests.RequestException as exc:
        raise LookupFailure("Could not retrieve registry data. Try again later.") from exc
    if not isinstance(data, dict):
        raise LookupFailure("Unexpected registry response.")
    return data


def items(data):
    rows = data.get("items")
    if not isinstance(rows, list) or not all(isinstance(row, dict) for row in rows):
        raise LookupFailure("Unexpected registry results.")
    return rows


def table(headers, rows):
    headings = "".join(f"<th>{header}</th>" for header in headers)
    body = []
    for row in rows:
        cells = "".join(
            f"<td>{escape(' '.join(str(value or 'Not supplied').splitlines()))}</td>"
            for value in row
        )
        body.append(f"<tr>{cells}</tr>")
    return f"<table><tr>{headings}</tr>{''.join(body)}</table>"


def lookup(search_by, query, key):
    query = query.strip()
    if not query or len(query) > 200:
        raise LookupFailure("Enter between 1 and 200 characters.")
    if search_by == "Company name":
        matches = items(fetch("/search/companies", key, q=query, items_per_page=10))
        if not matches:
            return "No companies matched that name. Try a shorter name or a company number."
        return "### Top matches\n\n" + table(
            ["Company", "Number", "Status", "Incorporated", "Address"],
            [(m.get("title"), m.get("company_number"), m.get("company_status"),
              m.get("date_of_creation"), m.get("address_snippet")) for m in matches],
        ) + "\n\nRun again by company number for the full profile and officers."

    if search_by != "Company number" or not re.fullmatch(r"[a-zA-Z0-9]{1,8}", query):
        raise LookupFailure("Enter a company number of up to eight letters or digits.")
    number = query.upper()
    if number.isdigit():
        number = number.zfill(8)
    profile = fetch(f"/company/{number}", key)
    if profile is None:
        return "No company found with that number."
    if not profile.get("company_name"):
        raise LookupFailure("The registry returned an incomplete company profile.")
    address = profile.get("registered_office_address") or {}
    fields = ("care_of", "po_box", "premises", "address_line_1", "address_line_2",
              "locality", "region", "postal_code", "country")
    report = table(["Company profile", "Details"], [
        ("Registered name", profile["company_name"]),
        ("Number", number),
        ("Status", profile.get("company_status")),
        ("Type", profile.get("type")),
        ("Incorporated", profile.get("date_of_creation")),
        ("Registered office", ", ".join(address[f] for f in fields if address.get(f))),
        ("SIC codes", ", ".join(profile.get("sic_codes") or [])),
    ])
    report += f"\n\n[View register entry](https://find-and-update.company-information.service.gov.uk/company/{number})"
    officers = items(fetch(f"/company/{number}/officers", key, items_per_page=20))
    report += "\n\n### Officers (up to 20)\n\n"
    if not officers:
        return report + "No officers listed."
    return report + table(
        ["Name", "Role", "Appointed", "Resigned"],
        [(o.get("name"), o.get("officer_role"), o.get("appointed_on"),
          o.get("resigned_on", "-")) for o in officers],
    )


def main():
    try:
        report = lookup(os.environ["SEARCH_BY"], os.environ["COMPANY_QUERY"], load_api_key())
    except LookupFailure as exc:
        raise SystemExit(str(exc)) from exc
    summary = "## Companies House\n\n" + report
    if "GITHUB_STEP_SUMMARY" in os.environ:
        with open(os.environ["GITHUB_STEP_SUMMARY"], "a", encoding="utf-8") as output:
            print(summary, file=output)
    else:
        print(summary)


if __name__ == "__main__":
    main()
