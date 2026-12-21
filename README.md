# Companies House lookup

The [public website](https://danthornendr.github.io/webscrape/) opens name
searches and company profiles directly on the official register. No sign-in
or API key is needed for that route. For a formatted API report, repository
contributors can use the separate **Run workflow** form below.

## Website deployment

In **Settings → Pages**, select **GitHub Actions** as the source. After checks
pass on `main`, the website workflow publishes only `site/`. No API credentials
or search results are included in the deployment.

## Set up API reports

1. Get a REST API key from the [Companies House Developer Hub](https://developer.company-information.service.gov.uk/).
2. In the repository, open **Settings → Secrets and variables → Actions → New repository secret**.
   Name it `COMPANIES_HOUSE_API_KEY` and paste the key as its value.
3. Enable Actions and merge `.github/workflows/company-lookup.yml` and the Python files
   into the default branch. Reports work independently of Pages.

## Look up a company

1. Open **Actions → Company lookup → Run workflow** and select the default branch.
2. Choose **Company name** for up to ten matches, or **Company number** for a
   registered profile, address, SIC codes, register link and up to 20 officers.
3. Enter the details in the empty field and click **Run workflow**.
4. Open the new run and scroll to **Summary**. To inspect a particular match,
   copy its number and run the form again by number. If the run fails, open
   the failed step for the error message.

**Access and privacy:** Running the form requires repository write access.
Inputs and results may be visible to anyone who can read the run, including
the public in public repositories. Use a private repository for private searches.
Never enter the API key in the search form.

## Local use

With Python 3.12, install the dependencies and copy the configuration template:

```sh
python -m pip install -r requirements.txt
cp .env.example .env
```

Set `COMPANIES_HOUSE_API_KEY` in the ignored `.env` file or in your environment.
To print the same report locally:

```sh
read -r -p 'Company name: ' query
SEARCH_BY='Company name' COMPANY_QUERY="$query" python company_lookup.py
```

Run `python -m unittest` for offline tests.

### Officer network mapper

Run `python companies_house_network.py --interactive` and enter a person's name,
officer ID or officer URL. The mapper follows appointments to companies, their
other officers and those officers' appointments. Open `network.html` in a browser
to explore the graph. Hover for details or drag nodes to rearrange them.

Use `--officer-id` to force ID mode, `-r` to limit initial matches (default 5),
`-o` to change the HTML filename and `--csv` to save an edge list.
