"""Calculate emissions from business travel trip records."""

import dataclasses
import logging
from dataclasses import dataclass
from typing import Dict, Tuple

import numpy as np
import pandas as pd
from geopy import distance
from geopy.extra.rate_limiter import RateLimiter
from geopy.geocoders import Nominatim
from pandas import DataFrame

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class DataSchema:
    """Internal column names for the travel trip records data."""
    travel_type: str
    ticket_supplier: str
    departure: str
    arrival: str
    route: str
    currency: str
    price: str
    travel_date: str


class TravelEmissionsCalculator:
    """Calculate emissions from business travel trip records."""
    def __init__(self, data: DataFrame, factors: DataFrame, exchange_rates: Dict[str, float],
                 transport_fare_rates: Dict[str, float]):
        self.data = data
        self.schema = DataSchema(*data.columns)
        self.factors = factors
        self.exchange_rates = exchange_rates
        self.transport_fare_rates = transport_fare_rates
        self._preprocess_factors()

    def preprocess_data(self, data_mapping: Dict) -> None:
        """Pre-process trip records table.
        1. Strips leading and lagging whitespace from all string columns.
        2. Apply recoding of data values in the trip records to align with the emission factors table.
        :param data_mapping: Dict of format: {column: {old_value: new_value}"""

        df = self._strip_whitespace(self.data)

        travel_type_map = data_mapping[self.schema.travel_type]
        df[self.schema.travel_type] = (
            df[self.schema.travel_type]
            .map(travel_type_map)
            .fillna(df[self.schema.travel_type])
        )

        self.data = df

    def geocode_locations(self, df: DataFrame) -> DataFrame:
        """Call Nominatim (OpenStreetMap) geocoding web service to get approximate coordinate of the trip departure
        and arrival locations. Assign most likely country of the locations and add as columns to the DataFrame.
        https://geopy.readthedocs.io/en/stable/#

        :param df: DataFrame of trip record details.
        """
        # extract unique locations in the dataset
        unique_locations = set(df[self.schema.departure]).union(df[self.schema.arrival])
        logger.info(unique_locations)

        # initialise geo-locator
        geolocator = Nominatim(user_agent="travel_emissions_calculator")
        geocode = RateLimiter(geolocator.geocode, min_delay_seconds=1/2, max_retries=5)

        # apply geocoder
        locations = {}
        n_locations = len(unique_locations)
        for i, loc in enumerate(unique_locations):
            logger.info("Geocoding location: %s : %s/%s", loc, i + 1, n_locations)
            locations.update({loc: geocode(loc)})

        # map geo-located location to each trip record, both start and end
        df_ = df.copy()
        df_["departure_geocoded"] = df_[self.schema.departure].map(locations)
        df_["arrival_geocoded"] = df_[self.schema.arrival].map(locations)

        # Extract country from end of the address string for each location
        df_["departure_country"] = df_["departure_geocoded"].apply(lambda x: str(x.address).rsplit(",", maxsplit=1)[-1])
        df_["arrival_country"] = df_["arrival_geocoded"].apply(lambda x: str(x.address).rsplit(",", maxsplit=1)[-1])
        # TODO: upgrade brittle country resolution

        # Extract lat lon from location strings
        df_["departure_latlon"] = df_["departure_geocoded"].apply(lambda x: (x.latitude, x.longitude))
        df_["arrival_latlon"] = df_["arrival_geocoded"].apply(lambda x: (x.latitude, x.longitude))

        return df_

    def calculate_emissions(self, df: DataFrame) -> DataFrame:
        """Main method for calculating emissions (KgC02e) for each trip record.
        :param df: DataFrame of trip details, after geocoding.
        """
        # Split trip records by whether currency column is populated
        df_currency, df_nocurrency = self._split_dataframe(df)
        logger.info("Data split")

        # Calculation method for where currency present
        # 1. Convert to USD
        df_currency = self._convert_price_to_usd(df_currency)
        # 2. Convert USD to km using transport rates
        df_currency = self._calculate_distance_from_price(df_currency)
        # 3. Multiply by emissions factor
        df_currency = self._apply_emissions_factor(df_currency)
        logger.info("Currency method complete")

        # Calculation method for where NO currency present
        # 1. Calculate distance of the trip in km
        df_nocurrency = self._calculate_distance_from_latlon(df_nocurrency)
        # 2. Multiply by emissions factor
        df_nocurrency = self._apply_emissions_factor(df_nocurrency)
        logger.info("No currency method complete")

        # re-select original columns, dropping intermediate columns
        cols = list(dataclasses.asdict(self.schema).values())
        df_currency = df_currency[cols + ["emissions_kgco2e"]]
        df_nocurrency = df_nocurrency[cols + ["emissions_kgco2e"]]

        # re-combine results
        df_ = pd.concat([df_currency, df_nocurrency], ignore_index=True)
        logger.info("Data re-combined")
        return df_

    def _preprocess_factors(self) -> None:
        """Pre-process emission factors table.
        Strips leading and lagging whitespace from all string columns.
        """
        df = self._strip_whitespace(self.factors)
        df["factor_id"] = df.index + 1
        self.factors = df

    @staticmethod
    def _strip_whitespace(df: DataFrame) -> DataFrame:
        """Strips leading and lagging whitespace from all string columns."""
        df_ = df.apply(lambda col: col.str.strip() if col.dtype == "object" else col)
        return df_

    def _split_dataframe(self, df: DataFrame) -> Tuple[DataFrame, DataFrame]:
        """Split data by whether currency is populated."""
        df_yes = df[~df[self.schema.currency].isna()].reset_index(drop=True)
        df_no = df[df[self.schema.currency].isna()].reset_index(drop=True)
        return df_yes, df_no

    def _apply_emissions_factor(self, df: DataFrame) -> DataFrame:
        """Identify correct emission factor for each trip, merge the factors, and multiply by distance travelled."""
        df_ = self._identify_emission_factor(df)

        cols = ["factor_id", "value"]
        factors = self.factors[cols]
        df_ = df_.merge(factors, on="factor_id")

        df_["emissions_kgco2e"] = df_["distance_kms"] * df_["value"]
        return df_

    def _convert_price_to_usd(self, df: DataFrame) -> DataFrame:
        """Convert price of trip to USD using correct exchange rate."""
        df["exchange_rate"] = df[self.schema.currency].map(self.exchange_rates)
        df["price_usd"] = df[self.schema.price] * df["exchange_rate"]
        return df

    def _calculate_distance_from_price(self, df: DataFrame) -> DataFrame:
        """Calculate distance of trip from price and correct transport fare rate."""
        df["transport_rate"] = df[self.schema.travel_type].map(self.transport_fare_rates)
        df["distance_kms"] = df["price_usd"] / df["transport_rate"]
        return df

    def _identify_emission_factor(self, df: DataFrame) -> DataFrame:
        """Assign factor_id to each trip so that the correct emissions factor can be applied by the
        :method _apply_emissions_factor():
        """
        is_gbr_domestic = ((df["departure_country"] == "United Kingdom") & (df["arrival_country"] == "United Kingdom"))
        is_uber = (df[self.schema.ticket_supplier] == "UBER")
        is_taxi = (df[self.schema.travel_type] == "taxis")
        is_flight = (df[self.schema.travel_type] == "flight")
        is_train = (df[self.schema.travel_type] == "train")
        is_bus = (df[self.schema.travel_type] == "bus")

        conditions = [
            (is_taxi & is_gbr_domestic & ~is_uber),  # factor_id = 1
            (is_taxi & is_gbr_domestic & is_uber),  # factor_id = 2
            (is_taxi & ~is_gbr_domestic),  # ...
            (is_flight & is_gbr_domestic),
            (is_flight & ~is_gbr_domestic),
            is_train,
            is_bus  # factor_id = 7
        ]
        values = list(range(1, 8))

        df["factor_id"] = np.select(conditions, values)
        return df

    @staticmethod
    def _calculate_distance_from_latlon(df: DataFrame) -> DataFrame:
        """Calculate great circle distance of the trip (appropriate for long haul flights).
        See README.md and https://gisgeography.com/great-circle-geodesic-line-shortest-flight-path/
        """
        df["distance_kms"] = (
            df.apply(lambda row: distance.great_circle(row["departure_latlon"], row["arrival_latlon"]).km, axis=1)
        )
        return df
