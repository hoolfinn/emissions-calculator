"""Travel calculator test suite."""
import dataclasses
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_series_equal

from emissions.calculator import TravelEmissionsCalculator

TEST_FILE = Path(__file__).resolve().parent.joinpath("../data/SE (Data) - Working Together - Travel Data - Data .xlsx")

GBPUSD = 1.35
CHFUSD = 1.09

KM_PER_MILE = 1.609
TAXI_CHARGE = 1.75 / KM_PER_MILE
BUS_CHARGE = 0.75 / KM_PER_MILE


@pytest.fixture(scope="module")
def exchange_rates():
    return {"GBP": GBPUSD, "CHF": CHFUSD}


@pytest.fixture(scope="module")
def transport_rates():
    return {"taxis": TAXI_CHARGE, "bus": BUS_CHARGE}


@pytest.fixture(scope="module")
def data():
    names = ["travel_type", "ticket_supplier", "departure", "arrival", "route", "currency", "price", "travel_date"]
    return pd.read_excel(TEST_FILE, sheet_name="Data", names=names)


@pytest.fixture(scope="module")
def factors():
    return pd.read_excel(TEST_FILE, sheet_name="Emission Factors", skipfooter=3)


@pytest.fixture(scope="function")
def travel_emissions_calculator(data, factors, exchange_rates, transport_rates, data_recodes):
    calculator = TravelEmissionsCalculator(data, factors, exchange_rates, transport_rates)
    calculator.preprocess_data(data_recodes)
    return calculator


@pytest.fixture(scope="module")
def data_recodes():
    travel_type_recodes = {"Taxi": "taxis", "Bus": "bus", "Air": "flight", "Train": "train"}
    return {"travel_type": travel_type_recodes}


@pytest.fixture(scope="function")
def data_geocoded(travel_emissions_calculator):
    n_rows = 2
    df = travel_emissions_calculator.data.head(n_rows).reset_index(drop=True)

    df["departure_geocoded"] = pd.Series([None] * n_rows)
    df["arrival_geocoded"] = pd.Series([None] * n_rows)

    df["departure_country"] = pd.Series(["Schweiz/Suisee/Svizzera/Svizra", "United States"])
    df["arrival_country"] = pd.Series(["United Kingdom", "United States"])

    df["departure_latlon"] = pd.Series([(46.202, 6.147), (40.713, -74.006)])
    df["arrival_latlon"] = pd.Series([(51.507, -0.128), (40.713, -74.006)])

    return df


class TestTravelEmissions:
    def test_init(self, data, factors, exchange_rates, transport_rates):
        calculator = TravelEmissionsCalculator(data, factors, exchange_rates, transport_rates)

        actual_factors = calculator.factors

        assert actual_factors.shape == (7, 6), "Factors incorrect shape"

        actual_data = calculator.data
        assert actual_data.shape == (91, 8), "Data incorrect shape"

        actual_schema = list(dataclasses.asdict(calculator.schema).keys())
        names = ["travel_type", "ticket_supplier", "departure", "arrival", "route", "currency", "price", "travel_date"]
        assert actual_schema == names, "Schema does not match"

    def test_preprocess_factors(self, data, factors, travel_emissions_calculator):
        actual = travel_emissions_calculator.factors

        assert actual.shape == (7, 6), "Factors incorrect shape"
        assert np.mean(actual["factor_id"]) == 4, "Factor IDs incorrect"

    def test_preprocess_data(self, data, factors, exchange_rates, transport_rates):
        travel_type_recodes = {"Taxi": "taxis", "Bus": "bus", "Air": "flight", "Train": "train"}
        data_recodes = {"travel_type": travel_type_recodes}

        calculator = TravelEmissionsCalculator(data, factors, exchange_rates, transport_rates)
        calculator.preprocess_data(data_recodes)
        actual = calculator.data
        assert actual.shape == (91, 8), "Data wrong shape"
        assert np.sum(actual.price) == 1076.90, "Price column wrong"

        travel_type_counts = actual.value_counts("travel_type")
        assert len(travel_type_counts) == 4, "incorrect number of categories in travel_type column"

    def test_emission_calculator(self, data, factors, travel_emissions_calculator, data_geocoded):
        results = travel_emissions_calculator.calculate_emissions(data_geocoded)
        actual = results["emissions_kgco2e"]

        expected = pd.Series([4.273, 135.941])
        expected.name = "emissions_kgco2e"
        assert_series_equal(actual, expected, atol=0.01), "Emissions calculated incorrectly"
