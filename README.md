# Calculate emissions from business travel trip records

## Installation

Clone this repo, install dependencies in your environment and install the package:

```bash
pip install -r requirements.txt
pip install .
```

## How to run

```bash
python main.py
```

The following outputs will be created:

Must haves:
* Emissions calculated for each trip in the dataset, using the correct factor for the travel type and geography:
`./data/emissions.csv`
  
Should haves:
* Emissions aggregated by travel type: `./emissions_by_travel_type.csv` and `./emissions_by_travel_type.png`
* Emissions aggregated by calendar month: `./emissions_by_month.csv` and `./emissions_by_month.png`

I did not tackle the 'could haves' because I focused my time on a better quality solution to the above.

## Unit tests

```bash
pytest tests/ --cov=emissions

============================================ test session starts ============================================
platform win32 -- Python 3.9.7, pytest-6.2.5, py-1.11.0, pluggy-1.0.0
plugins: cov-3.0.0
collected 4 items

tests\test_calculator.py ....                                                                          [100%]

----------- coverage: platform win32, python 3.9.7-final-0 -----------
Name                      Stmts   Miss  Cover
---------------------------------------------
emissions\__init__.py         0      0   100%
emissions\calculator.py     114     18    84%
---------------------------------------------
TOTAL                       114     18    84%

============================================= 4 passed in 3.25s =============================================
```

## Static code analysis tools

```bash
pylint emissions/
mypy emissions/
```

## Corners cut

The following corners were cut in the interest of completing the challenge in a suitable amount of time:

### Location Resolution

I simply took the text in the departure and arrival columns and queried the OpenStreetMap API to return the most 
likely appropriate locations for the trip. 
I considered the 3-letter code for airports but there seemed to be some typos in this field e.g. 'LFK' (JFK) that 
could cause a very large error in distance estimation of the trip, or fail to resolve a location completely.  
This means that flight distances are approximate because the distance calculated will likely be between the two 
cities as opposed to the actual airport locations. 
However, this will be a small error especially for long haul flights.  
This is not a factor for the majority of taxi journeys because I only needed to know the country the trip was taking 
place in to identify the correct emission factor.
However, the method of extracting the country from an address string is potentially brittle depending on the 
consistency of the database behind the API.  
There was one outlier where a taxi trip was recorded without the fare amount and currency and so this trip would be 
calculated incorrectly. For cases like this the mean taxi fare for the given location could be imputed.  
With more time I would consider using Named Entity Resolution models for location identification, before passing the 
resolved location to the geo-locating API service.

### Currency exchange rates
I did not implement an API based solution or download historical data for exchange rate retrospectively.
Instead, I simply applied a recent value for the exchange rate retrospectively.
With more time I would consider incorporating an API solution.

### Could haves
I did not implement the 'could haves' of analysing by travel route or supplier in the interest of time.
Instead, I focused on a more complete solution to the must and should haves.
This was also partly de-prioritised because I noticed there was significant missing data in the supplier column and 
so the analysis would be less complete.

### Flight paths
I used the 'great circle' distance to calculate trip distances for flights and train journeys.
This is likely to be the shortest route that long haul flights would take 
[see here](https://gisgeography.com/great-circle-geodesic-line-shortest-flight-path).
However, I did not take into account any additional distance that would be required since landing and take-off mean 
that a route will never be the minimum distance exactly.
The great circle distance is ok for short journeys as well as it is approximately equal to the geodesic distance as 
shown by the below:

Long haul New York JFK to London LHR:
Great circle distance = 5549.85 Kms
Geodesic distance = 5564.79 Kms

Short trip London centre to LGW:
Great circle distance = 39.46 Kms
Geodesic distance = 39.48 Kms

Train journeys are unlikely to actually be the minimum distance between 2 points and so there will also be a small 
amount of underestimating here too.
With more time I would investigate if data is available for the real-world average flight distance between airports, 
and the real train journey distances.

### Generalisation of the solution
I designed my solution to be suitable for the given travel records provided and achievable within the guide timeline.
I added some functionality, such as the dataclass interface for the data schema and the ability to provide explicit 
recoding of data values, to allow for similar data inputs to be handled for the same emissions calculator class. 
I did not consider all forms of flexibility that could conceivably be required e.g. different calculation methods.

## Unit test coverage
Unit test coverage could be increased by separating the calling of the geo-location API and the processing of the 
resulting data, which could be tested with mocked input.  
If taking this project further I would also implement tests for all the internal helper functions to help diagnose 
issues faster when they arise. 

### Ouputs
Outputs are fairly basic but informative. csv files containing the results and basic plots for the 'should haves'.  

## References
https://gisgeography.com/great-circle-geodesic-line-shortest-flight-path/  
https://geopy.readthedocs.io/en/stable/#module-geopy.distance  

---
Author: Finn Hoolahan
