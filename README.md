# Companies House Network Mapper

A Python script that uses the [Companies House API](https://developer.company-information.service.gov.uk/) to build an interactive network map showing the relationships between people and companies.

## How It Works

1. You provide a person's name, an officer ID, or an officer URL as input.
2. The script searches the Companies House officer database for matching names.
3. For each match it retrieves the companies they are appointed to.
4. For each company it retrieves the other officers.
5. For each of those officers it retrieves their other company appointments.
6. The result is rendered as an interactive HTML network graph.

### Node Types

| Colour | Shape  | Meaning                       |
|--------|--------|-------------------------------|
| Red    | Circle | Searched person               |
| Blue   | Circle | Associated person (secondary) |
| Green  | Square | Company                       |

## Setup

### 1. Install Dependencies

```bash
pip install -r requirements.txt
```

### 2. Set Your API Key

Get a free API key from the [Companies House Developer Hub](https://developer.company-information.service.gov.uk/).

**Option A – Environment variable:**

```bash
export COMPANIES_HOUSE_API_KEY="your_api_key_here"
```

**Option B – `.env` file:**

Copy the example and fill in your key:

```bash
cp .env.example .env
# Edit .env and replace your_api_key_here with your real key
```

> **Note:** Never commit your `.env` file. It is already listed in `.gitignore`.

## Usage

```bash
python companies_house_network.py John Smith
```

### Options

| Flag            | Description                                  | Default         |
|-----------------|----------------------------------------------|-----------------|
| `--officer-id`  | Search directly from an officer ID or URL    | Not set         |
| `-i`, `--interactive` | Prompt for input in guided mode       | `False`         |
| `-o`, `--output`| Output HTML file path                        | `network.html`  |
| `-r`, `--results`| Max number of initial search results to use | `5`             |
| `--csv`         | Optional CSV edge-list output file           | Not set         |

### Examples

```bash
# Basic search
python companies_house_network.py Jane Doe

# Search by officer ID
python companies_house_network.py DpBAo5ebPjnVNnAy1li4iCqVRK0

# Search by full officer URL
python companies_house_network.py https://find-and-update.company-information.service.gov.uk/officers/DpBAo5ebPjnVNnAy1li4iCqVRK0/appointments

# Force officer mode explicitly
python companies_house_network.py --officer-id DpBAo5ebPjnVNnAy1li4iCqVRK0

# Guided mode
python companies_house_network.py --interactive

# Save to a custom file
python companies_house_network.py Jane Doe -o jane_network.html

# Also export relationships to CSV
python companies_house_network.py Jane Doe --csv jane_network.csv

# Limit to top 3 search results
python companies_house_network.py Jane Doe -r 3
```

## Output

The script produces an interactive HTML file (`network.html` by default) that you can open in any web browser. Hover over nodes to see details; drag nodes to rearrange the layout.
