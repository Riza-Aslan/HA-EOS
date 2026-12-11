from ha_eos import eos_config as c

BATTERY = {"capacity_kwh": 9.6, "max_charge_w": 4000, "max_discharge_w": 4500,
           "ac_charge_w": 3000, "min_soc": 10, "max_soc": 95, "soc_entity": "sensor.soc"}
PLANES = [{"name": "Süd", "peakpower": 5.2, "azimuth": 180, "tilt": 35, "inverter_paco": 5000},
          {"name": "", "peakpower": 0.8, "azimuth": 90, "tilt": 80, "inverter_paco": 800}]
FULL = {"plant": {"has_pv": True, "has_battery": True}, "pv": {"planes": PLANES}, "battery": BATTERY}


def as_dict(writes):
    return dict(writes)


def test_battery_and_inverter():
    writes = c.device_writes(FULL)
    assert [path for path, _ in writes] == ["devices/batteries", "devices/inverters"]
    battery = writes[0][1]["battery1"]
    assert battery["profile_adjustment"] == {
        "nominal_capacity_wh": 9600, "max_charge_power_w": 4000, "max_discharge_power_w": 4500}
    assert (battery["min_soc_percentage"], battery["max_soc_percentage"]) == (10, 95)
    inverter = writes[1][1]["inverter1"]
    assert inverter["battery_id"] == "battery1"
    assert inverter["profile_adjustment"] == {"nominal_power_w": 5800, "max_ac_charge_power_w": 3000}


def test_removing_battery_detaches_it_first():
    answers = {**FULL, "plant": {"has_pv": True, "has_battery": False}}
    writes = c.device_writes(answers)
    assert [path for path, _ in writes] == ["devices/inverters", "devices/batteries"]
    assert "battery_id" not in writes[0][1]["inverter1"]
    assert writes[1][1] == {}


def test_no_pv_gets_zero_plane():
    answers = {"plant": {"has_pv": False, "has_battery": False}}
    planes = as_dict(c.pv_writes(answers))["pvforecast/planes"]
    assert len(planes) == 1 and planes[0]["peakpower"] == 0.0


def test_planes_and_local_backend():
    writes = as_dict(c.pv_writes(FULL))
    assert writes["pvforecast/akkudoktor/backend"] == "local"
    assert writes["pvforecast/planes"][0] == {
        "peakpower": 5.2, "surface_tilt": 35.0, "surface_azimuth": 180.0,
        "inverter_paco": 5000, "name": "Süd"}
    assert "name" not in writes["pvforecast/planes"][1]


def test_fixed_price_has_no_extra_fees():
    writes = as_dict(c.price_writes({"price": {"source": "fixed", "fixed_price": 0.31, "feed_in": 0.08}}))
    assert writes["elecprice/provider"] == "ElecPriceFixed"
    assert writes["elecfee/provider"] is None
    window = writes["elecprice/elecpricefixed/elecprice_marketprice_amt_kwh"]["windows"][0]
    assert window["value"] == 0.31


def test_dynamic_price_adds_fees_and_vat():
    writes = as_dict(c.price_writes({"price": {
        "source": "energycharts", "bidding_zone": "AT", "fee_per_kwh": 0.16,
        "vat_percent": 20, "feed_in": 0.0}}))
    assert writes["elecprice/provider"] == "ElecPriceEnergyCharts"
    assert writes["elecprice/energycharts/bidding_zone"] == "AT"
    assert writes["elecfee/provider"] == "ElecFeeFixed"
    assert writes["elecfee/elecfeefixed/consumption_amt_kwh"]["windows"][0]["value"] == 0.16
    assert writes["elecfee/elecfeefixed/consumption_percent_amt"]["windows"][0]["value"] == 20


def test_load_meter_switches_provider():
    without = as_dict(c.load_writes({"load": {"annual_kwh": 4000, "load_meter_entities": []}}))
    assert without["load/provider"] == "LoadAkkudoktor"
    with_meter = as_dict(c.load_writes(
        {"load": {"annual_kwh": 4000, "load_meter_entities": ["sensor.haus_gesamt"]}}))
    assert with_meter["load/provider"] == "LoadAkkudoktorAdjusted"
    assert with_meter["measurement/load_emr_keys"] == ["ha_sensor_haus_gesamt"]


def test_plant_step_waits_for_missing_details():
    answers = {"plant": {"has_pv": True, "has_battery": True}}
    # nothing about PV or battery yet; only "no car" is already certain
    assert c.writes_for_step("plant", answers) == [("devices/electric_vehicles", {})]
    assert c.writes_for_step("battery", {**answers, "battery": BATTERY}) == []  # planes unknown
    paths = [p for p, _ in c.writes_for_step("pv", {**answers, "pv": {"planes": PLANES}})]
    assert "devices/batteries" not in paths and "pvforecast/planes" in paths
    assert [p for p, _ in c.writes_for_step("battery", FULL)] == ["devices/batteries", "devices/inverters"]


def test_plant_without_anything_writes_everything():
    paths = [p for p, _ in c.writes_for_step("plant", {"plant": {"has_pv": False, "has_battery": False}})]
    assert paths[-3:] == ["devices/inverters", "devices/batteries", "devices/electric_vehicles"]
    assert "pvforecast/planes" in paths
