"""Script to calcuate emissions from business travel trip records using the emissions package."""

import logging
from timeit import default_timer

import matplotlib.pyplot as plt
import pandas as pd

from emissions.calculator import TravelEmissionsCalculator

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)

# Constants
GBPUSD = 1.35
CHFUSD = 1.09

RATES = {"GBP": GBPUSD, "CHF": CHFUSD}

KM_PER_MILE = 1.609
TAXI_CHARGE = 1.75 / KM_PER_MILE
BUS_CHARGE = 0.75 / KM_PER_MILE

TRANSPORT_RATES = {"taxis": TAXI_CHARGE, "bus": BUS_CHARGE}


if __name__ == "__main__":
    start = default_timer()

    # Import data from spreadsheet
    file = "./data/SE (Data) - Working Together - Travel Data - Data .xlsx"

    travel_data = pd.read_excel(file, sheet_name="Data")
    factors = pd.read_excel(file, sheet_name="Emission Factors", skipfooter=3)
    logger.info("Data Imported")

    # initialise calculator
    calculator = TravelEmissionsCalculator(travel_data, factors, RATES, TRANSPORT_RATES)

    # pre-process trip records
    travel_type_recodes = {"Taxi": "taxis", "Bus": "bus", "Air": "flight", "Train": "train"}
    data_recodes = {calculator.schema.travel_type: travel_type_recodes}
    calculator.preprocess_data(data_recodes)

    # geocode departure and arrival locations
    logger.info("Begin geocoding locations")
    df_geocoded = calculator.geocode_locations(calculator.data)
    logger.info("Geocoding complete")

    # calculate emissions for all trips
    results = calculator.calculate_emissions(df_geocoded)
    logger.info(results.head())

    # aggregate emissions by travel type
    results_travel_type = (
        results
        .groupby(calculator.schema.travel_type)
        ["emissions_kgco2e"]
        .sum()
        .sort_values(ascending=False)
    )
    logger.info(results_travel_type.head())
    # plot results
    plt.style.use("ggplot")
    plt.figure(0)
    ax1 = results_travel_type.plot.bar("Air/Rail/Taxi", "emissions_kgco2e", rot=0)
    plt.title("Emissions by Travel Type")
    plt.ylabel("Travel Type")
    plt.ylabel("Emissions (KgCO2e)")
    plt.savefig("./emissions_by_travel_type.png")

    # aggregate emissions by month
    results_copy = results.copy()
    results_copy["travel_date_yymm"] = pd.to_datetime(results_copy[calculator.schema.travel_date]).dt.to_period("M")
    results_yymm = results_copy.groupby("travel_date_yymm")["emissions_kgco2e"].sum()
    logger.info(results_yymm.head())
    # plot results
    plt.figure(1)
    ax2 = results_yymm.plot.bar("emissions_kgco2e", rot=0)
    plt.xticks(rotation=90)
    plt.title("Travel Emissions by Month")
    plt.ylabel("Emissions (KgCO2e)")
    plt.savefig("./emissions_by_month.png")

    # write results to file
    results.to_csv("./data/emissions.csv", index=False)
    results_travel_type.to_csv("./emissions_by_travel_type.csv")
    results_yymm.to_csv("./emissions_by_month.csv")
    logger.info("Results written to file")

    end = default_timer()
    elapsed = end - start
    logger.info(f"Script completed in {elapsed:.1f}s")
