# -*- coding: utf-8 -*-
"""
Created on Mon Apr 17 10:37:25 2023

@author: Dan Thorne
"""
# Import necessary packages
import requests
from bs4 import BeautifulSoup
import pandas as pd

# Define the URL to scrape
url = "https://www.scrapethissite.com/pages/simple/"

# Send a request to the URL and get the response
response = requests.get(url)

# Use BeautifulSoup to parse the HTML content of the response
soup = BeautifulSoup(response.text, "html.parser")

# Find all the div elements with class "country"
countries = soup.find_all("div", {"class": "country"})

# Create an empty list to store the data for each country
data = []

# Loop through each country div and extract the relevant data
for country in countries:
    # Find the h3 element with class "country-name" and get the text (country name)
    name = country.find("h3", {"class": "country-name"}).text.strip()
    
    # Find the span element with class "country-capital" and get the text (capital city)
    capital = country.find("span", {"class": "country-capital"}).text.strip()
    
    # Find the span element with class "country-population" and get the text (population)
    # Convert the population string to an integer and remove any commas
    population = int(country.find("span", {"class": "country-population"}).text.strip().replace(",", ""))
    
    # Find the span element with class "country-area" and get the text (area)
    # Convert the area string to a float and remove any commas
    area = float(country.find("span", {"class": "country-area"}).text.strip().replace(",", ""))
    
    # Append the country data to the list "data"
    data.append([name, capital, population, area])

# Create a Pandas DataFrame from the data list
df = pd.DataFrame(data, columns=["Country", "Capital", "Population", "Area"])

# Print the DataFrame to the console
print(df)

# Save the DataFrame to a CSV file for further analysis
df.to_csv("countries.csv", index=False)
print("\nData saved to countries.csv")
