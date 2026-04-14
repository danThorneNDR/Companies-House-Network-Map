# Companies House Network Mapper

A Python script that uses the [Companies House API](https://developer.company-information.service.gov.uk/) to build an interactive network map showing the relationships between people and companies.

## How It Works

1. You provide a person's name as input.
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
python companies_house_network.py "John Smith"
```

### Options

| Flag            | Description                                  | Default         |
|-----------------|----------------------------------------------|-----------------|
| `-o`, `--output`| Output HTML file path                        | `network.html`  |
| `-r`, `--results`| Max number of initial search results to use | `5`             |

### Examples

```bash
# Basic search
python companies_house_network.py "Jane Doe"

# Save to a custom file
python companies_house_network.py "Jane Doe" -o jane_network.html

# Limit to top 3 search results
python companies_house_network.py "Jane Doe" -r 3
```

## Output

The script produces an interactive HTML file (`network.html` by default) that you can open in any web browser. Hover over nodes to see details; drag nodes to rearrange the layout.
