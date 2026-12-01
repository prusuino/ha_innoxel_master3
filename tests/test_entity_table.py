"""Entity ids, unique ids, friendly names, device and icon of every entity.

Automations and dashboards of existing installations rely on these.

`TABLE_1_10_3` was taken from version 1.10.3, the last one that built the
names and icons in code, with the faked master of `common.py` (it produces
every kind of entity). Version 1.10.3 used the German labels in every
language. A German Home Assistant must still give exactly this table,
character for character; the only difference allowed is listed in
`NOW_DISABLED_BY_DEFAULT`.

In English, French and Italian the fixed names are translated now. Home
Assistant derives the entity id of a NEW entity from the name in the language
of the instance, so a new installation in one of these languages gets the
names and ids of `TRANSLATED`. Unique ids, device and icons are the same in
every language, and an entity that exists already keeps its entity id.
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr, entity_registry as er

from custom_components.innoxel.const import DOMAIN

from .common import ENTRY_ID, faked_master, make_entry, setup_master

COMPONENT = Path(__file__).parent.parent / "custom_components" / "innoxel"
LANGUAGES = ("en", "de", "fr", "it")
# Icons were an attribute of the state; now Home Assistant takes them from icons.json
ICONS = json.loads((COMPONENT / "icons.json").read_text(encoding="utf-8"))["entity"]

# entity id | unique id | friendly name | device | enabled on a new installation | icon
TABLE_1_10_3 = """
binary_sensor.innoxel_master_3_diagnose_can1_versorgung | innoxel_innoxeltestentry_diag_supply_can1 | INNOXEL Master 3 Diagnose CAN1 Versorgung | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnose_can2_versorgung | innoxel_innoxeltestentry_diag_supply_can2 | INNOXEL Master 3 Diagnose CAN2 Versorgung | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnose_com1_intern | innoxel_innoxeltestentry_diag_supply_com1_int | INNOXEL Master 3 Diagnose Com1 intern | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnose_com2_intern | innoxel_innoxeltestentry_diag_supply_com2_int | INNOXEL Master 3 Diagnose Com2 intern | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnose_com3_extern | innoxel_innoxeltestentry_diag_supply_com3_ext | INNOXEL Master 3 Diagnose Com3 extern | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnose_com3_intern | innoxel_innoxeltestentry_diag_supply_com3_int | INNOXEL Master 3 Diagnose Com3 intern | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_o12_0_led_eingang | innoxel_innoxeltestentry_binary_12_0 | INNOXEL Master 3 [o12-0] LED Eingang | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_o50_3_meldung_garage | innoxel_innoxeltestentry_binary_50_3 | INNOXEL Master 3 [o50-3] Meldung Garage | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_raumklima_1_alarm | innoxel_innoxeltestentry_rc_0_alarm | INNOXEL Master 3 Raumklima 1 Alarm | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_raumklima_1_ventil | innoxel_innoxeltestentry_rc_0_valve | INNOXEL Master 3 Raumklima 1 Ventil | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_raumklima_2_alarm | innoxel_innoxeltestentry_rc_1_alarm | INNOXEL Master 3 Raumklima 2 Alarm | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_raumklima_2_ventil | innoxel_innoxeltestentry_rc_1_valve | INNOXEL Master 3 Raumklima 2 Ventil | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_wetterstation_dammerung | innoxel_innoxeltestentry_weather_civil_twilight | INNOXEL Master 3 Wetterstation Dämmerung | INNOXEL Master 3 | enabled | mdi:weather-night
binary_sensor.innoxel_master_3_wetterstation_regen | innoxel_innoxeltestentry_weather_rain | INNOXEL Master 3 Wetterstation Regen | INNOXEL Master 3 | enabled | mdi:weather-rainy
binary_sensor.innoxel_master_3_wetterstation_sensor_fehler | innoxel_innoxeltestentry_weather_sensor_error | INNOXEL Master 3 Wetterstation Sensor Fehler | INNOXEL Master 3 | enabled | mdi:alert-circle
climate.innoxel_master_3_raumklima_1 | innoxel_innoxeltestentry_rc_0_climate | INNOXEL Master 3 Raumklima 1 | INNOXEL Master 3 | enabled | -
climate.innoxel_master_3_raumklima_2 | innoxel_innoxeltestentry_rc_1_climate | INNOXEL Master 3 Raumklima 2 | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_b03_0_lamellen_buro | innoxel_innoxeltestentry_blind_3_0 | INNOXEL Master 3 [b03-0] Lamellen Büro | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k0_stube_sud | innoxel_innoxeltestentry_cover_2_0 | INNOXEL Master 3 [o02-k0] Stube Süd | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k1_kuche | innoxel_innoxeltestentry_cover_2_1 | INNOXEL Master 3 [o02-k1] Küche | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_0_esstisch | innoxel_innoxeltestentry_light_1_0 | INNOXEL Master 3 [d01-0] Esstisch | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_2_stube | innoxel_innoxeltestentry_light_1_2 | INNOXEL Master 3 [d01-2] Stube | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_buro_licht_fuhler_kalibrierung | innoxel_innoxeltestentry_in_54_room_temperature_calibration | INNOXEL Master 3 Büro Licht Fühler-Kalibrierung | INNOXEL Master 3 | enabled | mdi:thermometer-check
number.innoxel_master_3_raumklima_1_abwesenheit | innoxel_innoxeltestentry_rc_0_absence_setback_heating | INNOXEL Master 3 Raumklima 1 Abwesenheit | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_1_abwesenheit_kuhlen | innoxel_innoxeltestentry_rc_0_absence_setback_cooling | INNOXEL Master 3 Raumklima 1 Abwesenheit Kühlen | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_1_nachtabsenkung | innoxel_innoxeltestentry_rc_0_night_setback_heating | INNOXEL Master 3 Raumklima 1 Nachtabsenkung | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_1_nachtabsenkung_kuhlen | innoxel_innoxeltestentry_rc_0_night_setback_cooling | INNOXEL Master 3 Raumklima 1 Nachtabsenkung Kühlen | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_1_sollwert_kuhlen | innoxel_innoxeltestentry_rc_0_set_temp_cooling | INNOXEL Master 3 Raumklima 1 Sollwert Kühlen | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_2_abwesenheit | innoxel_innoxeltestentry_rc_1_absence_setback_heating | INNOXEL Master 3 Raumklima 2 Abwesenheit | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_2_abwesenheit_kuhlen | innoxel_innoxeltestentry_rc_1_absence_setback_cooling | INNOXEL Master 3 Raumklima 2 Abwesenheit Kühlen | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_2_nachtabsenkung | innoxel_innoxeltestentry_rc_1_night_setback_heating | INNOXEL Master 3 Raumklima 2 Nachtabsenkung | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_2_nachtabsenkung_kuhlen | innoxel_innoxeltestentry_rc_1_night_setback_cooling | INNOXEL Master 3 Raumklima 2 Nachtabsenkung Kühlen | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_raumklima_2_sollwert_kuhlen | innoxel_innoxeltestentry_rc_1_set_temp_cooling | INNOXEL Master 3 Raumklima 2 Sollwert Kühlen | INNOXEL Master 3 | enabled | -
sensor.innoxel_master_3_diagnose_can_serielle_fehler | innoxel_innoxeltestentry_diag_serial_errors | INNOXEL Master 3 Diagnose CAN Serielle Fehler | INNOXEL Master 3 | enabled | mdi:alert-circle-check
sensor.innoxel_master_3_diagnose_gerateinfo | innoxel_innoxeltestentry_diag_device_identity | INNOXEL Master 3 Diagnose Geräteinfo | INNOXEL Master 3 | enabled | mdi:information-outline
sensor.innoxel_master_3_diagnose_spannung_backup_batterie | innoxel_innoxeltestentry_diag_voltage_backup | INNOXEL Master 3 Diagnose Spannung Backup-Batterie | INNOXEL Master 3 | enabled | mdi:battery-heart-variant
sensor.innoxel_master_3_diagnose_spannung_cpu | innoxel_innoxeltestentry_diag_voltage_cpu | INNOXEL Master 3 Diagnose Spannung CPU | INNOXEL Master 3 | enabled | mdi:chip
sensor.innoxel_master_3_diagnose_spannung_tastenmatrix | innoxel_innoxeltestentry_diag_voltage_keymatrix | INNOXEL Master 3 Diagnose Spannung Tastenmatrix | INNOXEL Master 3 | enabled | mdi:gesture-tap-button
sensor.innoxel_master_3_diagnose_speisung | innoxel_innoxeltestentry_diag_voltage_main | INNOXEL Master 3 Diagnose Speisung | INNOXEL Master 3 | enabled | mdi:flash
sensor.innoxel_master_3_diagnose_temperatur_basis_cpu | innoxel_innoxeltestentry_diag_temp_cpu_base | INNOXEL Master 3 Diagnose Temperatur Basis-CPU | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_diagnose_temperatur_host_cpu | innoxel_innoxeltestentry_diag_temp_cpu_host | INNOXEL Master 3 Diagnose Temperatur Host-CPU | INNOXEL Master 3 | enabled | mdi:thermometer-alert
sensor.innoxel_master_3_diagnose_uptime | innoxel_innoxeltestentry_diag_uptime_days | INNOXEL Master 3 Diagnose Uptime | INNOXEL Master 3 | enabled | mdi:timer-outline
sensor.innoxel_master_3_raumklima_1_ist_temp | innoxel_innoxeltestentry_rc_0_actual_temp | INNOXEL Master 3 Raumklima 1 Ist-Temp | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_raumklima_1_soll_temp | innoxel_innoxeltestentry_rc_0_set_temp | INNOXEL Master 3 Raumklima 1 Soll-Temp | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_raumklima_2_ist_temp | innoxel_innoxeltestentry_rc_1_actual_temp | INNOXEL Master 3 Raumklima 2 Ist-Temp | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_raumklima_2_soll_temp | innoxel_innoxeltestentry_rc_1_set_temp | INNOXEL Master 3 Raumklima 2 Soll-Temp | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_wetterstation_dammerung_lux | innoxel_innoxeltestentry_weather_twilight | INNOXEL Master 3 Wetterstation Dämmerung Lux | INNOXEL Master 3 | enabled | mdi:weather-sunset
sensor.innoxel_master_3_wetterstation_gefuhlte_temperatur | innoxel_innoxeltestentry_weather_temperature_felt | INNOXEL Master 3 Wetterstation Gefühlte Temperatur | INNOXEL Master 3 | enabled | mdi:thermometer-lines
sensor.innoxel_master_3_wetterstation_sonne_ost | innoxel_innoxeltestentry_weather_sun_east | INNOXEL Master 3 Wetterstation Sonne Ost | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_wetterstation_sonne_sud | innoxel_innoxeltestentry_weather_sun_south | INNOXEL Master 3 Wetterstation Sonne Süd | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_wetterstation_sonne_west | innoxel_innoxeltestentry_weather_sun_west | INNOXEL Master 3 Wetterstation Sonne West | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_wetterstation_temperatur | innoxel_innoxeltestentry_weather_temperature | INNOXEL Master 3 Wetterstation Temperatur | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_wetterstation_wind | innoxel_innoxeltestentry_weather_wind_ms | INNOXEL Master 3 Wetterstation Wind | INNOXEL Master 3 | enabled | mdi:weather-windy
switch.innoxel_master_3_o10_0_licht_kuche | innoxel_innoxeltestentry_switch_10_0 | INNOXEL Master 3 [o10-0] Licht Küche | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o10_2_steckdose_buro | innoxel_innoxeltestentry_switch_10_2 | INNOXEL Master 3 [o10-2] Steckdose Büro | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o21_0_szene_abend | innoxel_innoxeltestentry_switch_21_0 | INNOXEL Master 3 [o21-0] Szene Abend | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o47_0_pumpe | innoxel_innoxeltestentry_switch_47_0 | INNOXEL Master 3 [o47-0] Pumpe | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s1_garten | innoxel_innoxeltestentry_ts_0 | INNOXEL Master 3 S1: Garten | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s2_zeitschaltuhr | innoxel_innoxeltestentry_ts_1 | INNOXEL Master 3 S2: Zeitschaltuhr | INNOXEL Master 3 | enabled | -
"""

# Internal readings of the master's electronics: not enabled on a NEW installation any more
NOW_DISABLED_BY_DEFAULT = {
    "sensor.innoxel_master_3_diagnose_spannung_cpu",
    "sensor.innoxel_master_3_diagnose_spannung_tastenmatrix",
    "sensor.innoxel_master_3_diagnose_temperatur_basis_cpu",
    "sensor.innoxel_master_3_diagnose_temperatur_host_cpu",
}

# A new installation in English, French or Italian: same columns as above
TRANSLATED = {
    "en": """
binary_sensor.innoxel_master_3_diagnostics_can1_supply | innoxel_innoxeltestentry_diag_supply_can1 | INNOXEL Master 3 Diagnostics CAN1 supply | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostics_can2_supply | innoxel_innoxeltestentry_diag_supply_can2 | INNOXEL Master 3 Diagnostics CAN2 supply | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostics_com1_internal | innoxel_innoxeltestentry_diag_supply_com1_int | INNOXEL Master 3 Diagnostics Com1 internal | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostics_com2_internal | innoxel_innoxeltestentry_diag_supply_com2_int | INNOXEL Master 3 Diagnostics Com2 internal | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostics_com3_external | innoxel_innoxeltestentry_diag_supply_com3_ext | INNOXEL Master 3 Diagnostics Com3 external | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostics_com3_internal | innoxel_innoxeltestentry_diag_supply_com3_int | INNOXEL Master 3 Diagnostics Com3 internal | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_o12_0_led_eingang | innoxel_innoxeltestentry_binary_12_0 | INNOXEL Master 3 [o12-0] LED Eingang | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_o50_3_meldung_garage | innoxel_innoxeltestentry_binary_50_3 | INNOXEL Master 3 [o50-3] Meldung Garage | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_room_climate_1_alarm | innoxel_innoxeltestentry_rc_0_alarm | INNOXEL Master 3 Room climate 1 alarm | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_room_climate_1_valve | innoxel_innoxeltestentry_rc_0_valve | INNOXEL Master 3 Room climate 1 valve | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_room_climate_2_alarm | innoxel_innoxeltestentry_rc_1_alarm | INNOXEL Master 3 Room climate 2 alarm | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_room_climate_2_valve | innoxel_innoxeltestentry_rc_1_valve | INNOXEL Master 3 Room climate 2 valve | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_weather_station_rain | innoxel_innoxeltestentry_weather_rain | INNOXEL Master 3 Weather station rain | INNOXEL Master 3 | enabled | mdi:weather-rainy
binary_sensor.innoxel_master_3_weather_station_sensor_error | innoxel_innoxeltestentry_weather_sensor_error | INNOXEL Master 3 Weather station sensor error | INNOXEL Master 3 | enabled | mdi:alert-circle
binary_sensor.innoxel_master_3_weather_station_twilight | innoxel_innoxeltestentry_weather_civil_twilight | INNOXEL Master 3 Weather station twilight | INNOXEL Master 3 | enabled | mdi:weather-night
climate.innoxel_master_3_room_climate_1 | innoxel_innoxeltestentry_rc_0_climate | INNOXEL Master 3 Room climate 1 | INNOXEL Master 3 | enabled | -
climate.innoxel_master_3_room_climate_2 | innoxel_innoxeltestentry_rc_1_climate | INNOXEL Master 3 Room climate 2 | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_b03_0_lamellen_buro | innoxel_innoxeltestentry_blind_3_0 | INNOXEL Master 3 [b03-0] Lamellen Büro | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k0_stube_sud | innoxel_innoxeltestentry_cover_2_0 | INNOXEL Master 3 [o02-k0] Stube Süd | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k1_kuche | innoxel_innoxeltestentry_cover_2_1 | INNOXEL Master 3 [o02-k1] Küche | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_0_esstisch | innoxel_innoxeltestentry_light_1_0 | INNOXEL Master 3 [d01-0] Esstisch | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_2_stube | innoxel_innoxeltestentry_light_1_2 | INNOXEL Master 3 [d01-2] Stube | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_buro_licht_sensor_calibration | innoxel_innoxeltestentry_in_54_room_temperature_calibration | INNOXEL Master 3 Büro Licht sensor calibration | INNOXEL Master 3 | enabled | mdi:thermometer-check
number.innoxel_master_3_room_climate_1_absence_setback | innoxel_innoxeltestentry_rc_0_absence_setback_heating | INNOXEL Master 3 Room climate 1 absence setback | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_1_absence_setback_cooling | innoxel_innoxeltestentry_rc_0_absence_setback_cooling | INNOXEL Master 3 Room climate 1 absence setback cooling | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_1_cooling_setpoint | innoxel_innoxeltestentry_rc_0_set_temp_cooling | INNOXEL Master 3 Room climate 1 cooling setpoint | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_1_night_setback | innoxel_innoxeltestentry_rc_0_night_setback_heating | INNOXEL Master 3 Room climate 1 night setback | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_1_night_setback_cooling | innoxel_innoxeltestentry_rc_0_night_setback_cooling | INNOXEL Master 3 Room climate 1 night setback cooling | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_2_absence_setback | innoxel_innoxeltestentry_rc_1_absence_setback_heating | INNOXEL Master 3 Room climate 2 absence setback | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_2_absence_setback_cooling | innoxel_innoxeltestentry_rc_1_absence_setback_cooling | INNOXEL Master 3 Room climate 2 absence setback cooling | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_2_cooling_setpoint | innoxel_innoxeltestentry_rc_1_set_temp_cooling | INNOXEL Master 3 Room climate 2 cooling setpoint | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_2_night_setback | innoxel_innoxeltestentry_rc_1_night_setback_heating | INNOXEL Master 3 Room climate 2 night setback | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_room_climate_2_night_setback_cooling | innoxel_innoxeltestentry_rc_1_night_setback_cooling | INNOXEL Master 3 Room climate 2 night setback cooling | INNOXEL Master 3 | enabled | -
sensor.innoxel_master_3_diagnostics_backup_battery_voltage | innoxel_innoxeltestentry_diag_voltage_backup | INNOXEL Master 3 Diagnostics backup battery voltage | INNOXEL Master 3 | enabled | mdi:battery-heart-variant
sensor.innoxel_master_3_diagnostics_base_cpu_temperature | innoxel_innoxeltestentry_diag_temp_cpu_base | INNOXEL Master 3 Diagnostics base CPU temperature | INNOXEL Master 3 | disabled | mdi:thermometer
sensor.innoxel_master_3_diagnostics_can_serial_errors | innoxel_innoxeltestentry_diag_serial_errors | INNOXEL Master 3 Diagnostics CAN serial errors | INNOXEL Master 3 | enabled | mdi:alert-circle-check
sensor.innoxel_master_3_diagnostics_cpu_voltage | innoxel_innoxeltestentry_diag_voltage_cpu | INNOXEL Master 3 Diagnostics CPU voltage | INNOXEL Master 3 | disabled | mdi:chip
sensor.innoxel_master_3_diagnostics_device_info | innoxel_innoxeltestentry_diag_device_identity | INNOXEL Master 3 Diagnostics device info | INNOXEL Master 3 | enabled | mdi:information-outline
sensor.innoxel_master_3_diagnostics_host_cpu_temperature | innoxel_innoxeltestentry_diag_temp_cpu_host | INNOXEL Master 3 Diagnostics host CPU temperature | INNOXEL Master 3 | disabled | mdi:thermometer-alert
sensor.innoxel_master_3_diagnostics_key_matrix_voltage | innoxel_innoxeltestentry_diag_voltage_keymatrix | INNOXEL Master 3 Diagnostics key matrix voltage | INNOXEL Master 3 | disabled | mdi:gesture-tap-button
sensor.innoxel_master_3_diagnostics_supply_voltage | innoxel_innoxeltestentry_diag_voltage_main | INNOXEL Master 3 Diagnostics supply voltage | INNOXEL Master 3 | enabled | mdi:flash
sensor.innoxel_master_3_diagnostics_uptime | innoxel_innoxeltestentry_diag_uptime_days | INNOXEL Master 3 Diagnostics uptime | INNOXEL Master 3 | enabled | mdi:timer-outline
sensor.innoxel_master_3_room_climate_1_actual_temperature | innoxel_innoxeltestentry_rc_0_actual_temp | INNOXEL Master 3 Room climate 1 actual temperature | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_room_climate_1_target_temperature | innoxel_innoxeltestentry_rc_0_set_temp | INNOXEL Master 3 Room climate 1 target temperature | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_room_climate_2_actual_temperature | innoxel_innoxeltestentry_rc_1_actual_temp | INNOXEL Master 3 Room climate 2 actual temperature | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_room_climate_2_target_temperature | innoxel_innoxeltestentry_rc_1_set_temp | INNOXEL Master 3 Room climate 2 target temperature | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_weather_station_feels_like_temperature | innoxel_innoxeltestentry_weather_temperature_felt | INNOXEL Master 3 Weather station feels-like temperature | INNOXEL Master 3 | enabled | mdi:thermometer-lines
sensor.innoxel_master_3_weather_station_sun_east | innoxel_innoxeltestentry_weather_sun_east | INNOXEL Master 3 Weather station sun east | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_weather_station_sun_south | innoxel_innoxeltestentry_weather_sun_south | INNOXEL Master 3 Weather station sun south | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_weather_station_sun_west | innoxel_innoxeltestentry_weather_sun_west | INNOXEL Master 3 Weather station sun west | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_weather_station_temperature | innoxel_innoxeltestentry_weather_temperature | INNOXEL Master 3 Weather station temperature | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_weather_station_twilight_lux | innoxel_innoxeltestentry_weather_twilight | INNOXEL Master 3 Weather station twilight lux | INNOXEL Master 3 | enabled | mdi:weather-sunset
sensor.innoxel_master_3_weather_station_wind | innoxel_innoxeltestentry_weather_wind_ms | INNOXEL Master 3 Weather station wind | INNOXEL Master 3 | enabled | mdi:weather-windy
switch.innoxel_master_3_o10_0_licht_kuche | innoxel_innoxeltestentry_switch_10_0 | INNOXEL Master 3 [o10-0] Licht Küche | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o10_2_steckdose_buro | innoxel_innoxeltestentry_switch_10_2 | INNOXEL Master 3 [o10-2] Steckdose Büro | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o21_0_szene_abend | innoxel_innoxeltestentry_switch_21_0 | INNOXEL Master 3 [o21-0] Szene Abend | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o47_0_pumpe | innoxel_innoxeltestentry_switch_47_0 | INNOXEL Master 3 [o47-0] Pumpe | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s1_garten | innoxel_innoxeltestentry_ts_0 | INNOXEL Master 3 S1: Garten | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s2_zeitschaltuhr | innoxel_innoxeltestentry_ts_1 | INNOXEL Master 3 S2: Zeitschaltuhr | INNOXEL Master 3 | enabled | -
""",
    "fr": """
binary_sensor.innoxel_master_3_climat_ambiant_1_alarme | innoxel_innoxeltestentry_rc_0_alarm | INNOXEL Master 3 Climat ambiant 1 alarme | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_climat_ambiant_1_vanne | innoxel_innoxeltestentry_rc_0_valve | INNOXEL Master 3 Climat ambiant 1 vanne | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_climat_ambiant_2_alarme | innoxel_innoxeltestentry_rc_1_alarm | INNOXEL Master 3 Climat ambiant 2 alarme | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_climat_ambiant_2_vanne | innoxel_innoxeltestentry_rc_1_valve | INNOXEL Master 3 Climat ambiant 2 vanne | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_diagnostic_alimentation_can1 | innoxel_innoxeltestentry_diag_supply_can1 | INNOXEL Master 3 Diagnostic alimentation CAN1 | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostic_alimentation_can2 | innoxel_innoxeltestentry_diag_supply_can2 | INNOXEL Master 3 Diagnostic alimentation CAN2 | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostic_com1_interne | innoxel_innoxeltestentry_diag_supply_com1_int | INNOXEL Master 3 Diagnostic Com1 interne | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostic_com2_interne | innoxel_innoxeltestentry_diag_supply_com2_int | INNOXEL Master 3 Diagnostic Com2 interne | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostic_com3_externe | innoxel_innoxeltestentry_diag_supply_com3_ext | INNOXEL Master 3 Diagnostic Com3 externe | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostic_com3_interne | innoxel_innoxeltestentry_diag_supply_com3_int | INNOXEL Master 3 Diagnostic Com3 interne | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_o12_0_led_eingang | innoxel_innoxeltestentry_binary_12_0 | INNOXEL Master 3 [o12-0] LED Eingang | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_o50_3_meldung_garage | innoxel_innoxeltestentry_binary_50_3 | INNOXEL Master 3 [o50-3] Meldung Garage | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_station_meteo_crepuscule | innoxel_innoxeltestentry_weather_civil_twilight | INNOXEL Master 3 Station météo crépuscule | INNOXEL Master 3 | enabled | mdi:weather-night
binary_sensor.innoxel_master_3_station_meteo_erreur_capteur | innoxel_innoxeltestentry_weather_sensor_error | INNOXEL Master 3 Station météo erreur capteur | INNOXEL Master 3 | enabled | mdi:alert-circle
binary_sensor.innoxel_master_3_station_meteo_pluie | innoxel_innoxeltestentry_weather_rain | INNOXEL Master 3 Station météo pluie | INNOXEL Master 3 | enabled | mdi:weather-rainy
climate.innoxel_master_3_climat_ambiant_1 | innoxel_innoxeltestentry_rc_0_climate | INNOXEL Master 3 Climat ambiant 1 | INNOXEL Master 3 | enabled | -
climate.innoxel_master_3_climat_ambiant_2 | innoxel_innoxeltestentry_rc_1_climate | INNOXEL Master 3 Climat ambiant 2 | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_b03_0_lamellen_buro | innoxel_innoxeltestentry_blind_3_0 | INNOXEL Master 3 [b03-0] Lamellen Büro | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k0_stube_sud | innoxel_innoxeltestentry_cover_2_0 | INNOXEL Master 3 [o02-k0] Stube Süd | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k1_kuche | innoxel_innoxeltestentry_cover_2_1 | INNOXEL Master 3 [o02-k1] Küche | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_0_esstisch | innoxel_innoxeltestentry_light_1_0 | INNOXEL Master 3 [d01-0] Esstisch | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_2_stube | innoxel_innoxeltestentry_light_1_2 | INNOXEL Master 3 [d01-2] Stube | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_buro_licht_calibration_de_la_sonde | innoxel_innoxeltestentry_in_54_room_temperature_calibration | INNOXEL Master 3 Büro Licht calibration de la sonde | INNOXEL Master 3 | enabled | mdi:thermometer-check
number.innoxel_master_3_climat_ambiant_1_abaissement_absence | innoxel_innoxeltestentry_rc_0_absence_setback_heating | INNOXEL Master 3 Climat ambiant 1 abaissement absence | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_1_abaissement_absence_refroidissement | innoxel_innoxeltestentry_rc_0_absence_setback_cooling | INNOXEL Master 3 Climat ambiant 1 abaissement absence refroidissement | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_1_abaissement_nocturne | innoxel_innoxeltestentry_rc_0_night_setback_heating | INNOXEL Master 3 Climat ambiant 1 abaissement nocturne | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_1_abaissement_nocturne_refroidissement | innoxel_innoxeltestentry_rc_0_night_setback_cooling | INNOXEL Master 3 Climat ambiant 1 abaissement nocturne refroidissement | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_1_consigne_refroidissement | innoxel_innoxeltestentry_rc_0_set_temp_cooling | INNOXEL Master 3 Climat ambiant 1 consigne refroidissement | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_2_abaissement_absence | innoxel_innoxeltestentry_rc_1_absence_setback_heating | INNOXEL Master 3 Climat ambiant 2 abaissement absence | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_2_abaissement_absence_refroidissement | innoxel_innoxeltestentry_rc_1_absence_setback_cooling | INNOXEL Master 3 Climat ambiant 2 abaissement absence refroidissement | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_2_abaissement_nocturne | innoxel_innoxeltestentry_rc_1_night_setback_heating | INNOXEL Master 3 Climat ambiant 2 abaissement nocturne | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_2_abaissement_nocturne_refroidissement | innoxel_innoxeltestentry_rc_1_night_setback_cooling | INNOXEL Master 3 Climat ambiant 2 abaissement nocturne refroidissement | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_climat_ambiant_2_consigne_refroidissement | innoxel_innoxeltestentry_rc_1_set_temp_cooling | INNOXEL Master 3 Climat ambiant 2 consigne refroidissement | INNOXEL Master 3 | enabled | -
sensor.innoxel_master_3_climat_ambiant_1_temperature_de_consigne | innoxel_innoxeltestentry_rc_0_set_temp | INNOXEL Master 3 Climat ambiant 1 température de consigne | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_climat_ambiant_1_temperature_reelle | innoxel_innoxeltestentry_rc_0_actual_temp | INNOXEL Master 3 Climat ambiant 1 température réelle | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_climat_ambiant_2_temperature_de_consigne | innoxel_innoxeltestentry_rc_1_set_temp | INNOXEL Master 3 Climat ambiant 2 température de consigne | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_climat_ambiant_2_temperature_reelle | innoxel_innoxeltestentry_rc_1_actual_temp | INNOXEL Master 3 Climat ambiant 2 température réelle | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_diagnostic_alimentation | innoxel_innoxeltestentry_diag_voltage_main | INNOXEL Master 3 Diagnostic alimentation | INNOXEL Master 3 | enabled | mdi:flash
sensor.innoxel_master_3_diagnostic_duree_de_fonctionnement | innoxel_innoxeltestentry_diag_uptime_days | INNOXEL Master 3 Diagnostic durée de fonctionnement | INNOXEL Master 3 | enabled | mdi:timer-outline
sensor.innoxel_master_3_diagnostic_erreurs_serie_can | innoxel_innoxeltestentry_diag_serial_errors | INNOXEL Master 3 Diagnostic erreurs série CAN | INNOXEL Master 3 | enabled | mdi:alert-circle-check
sensor.innoxel_master_3_diagnostic_infos_appareil | innoxel_innoxeltestentry_diag_device_identity | INNOXEL Master 3 Diagnostic infos appareil | INNOXEL Master 3 | enabled | mdi:information-outline
sensor.innoxel_master_3_diagnostic_temperature_cpu_de_base | innoxel_innoxeltestentry_diag_temp_cpu_base | INNOXEL Master 3 Diagnostic température CPU de base | INNOXEL Master 3 | disabled | mdi:thermometer
sensor.innoxel_master_3_diagnostic_temperature_cpu_hote | innoxel_innoxeltestentry_diag_temp_cpu_host | INNOXEL Master 3 Diagnostic température CPU hôte | INNOXEL Master 3 | disabled | mdi:thermometer-alert
sensor.innoxel_master_3_diagnostic_tension_batterie_de_secours | innoxel_innoxeltestentry_diag_voltage_backup | INNOXEL Master 3 Diagnostic tension batterie de secours | INNOXEL Master 3 | enabled | mdi:battery-heart-variant
sensor.innoxel_master_3_diagnostic_tension_cpu | innoxel_innoxeltestentry_diag_voltage_cpu | INNOXEL Master 3 Diagnostic tension CPU | INNOXEL Master 3 | disabled | mdi:chip
sensor.innoxel_master_3_diagnostic_tension_matrice_de_touches | innoxel_innoxeltestentry_diag_voltage_keymatrix | INNOXEL Master 3 Diagnostic tension matrice de touches | INNOXEL Master 3 | disabled | mdi:gesture-tap-button
sensor.innoxel_master_3_station_meteo_crepuscule_lux | innoxel_innoxeltestentry_weather_twilight | INNOXEL Master 3 Station météo crépuscule lux | INNOXEL Master 3 | enabled | mdi:weather-sunset
sensor.innoxel_master_3_station_meteo_soleil_est | innoxel_innoxeltestentry_weather_sun_east | INNOXEL Master 3 Station météo soleil est | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_station_meteo_soleil_ouest | innoxel_innoxeltestentry_weather_sun_west | INNOXEL Master 3 Station météo soleil ouest | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_station_meteo_soleil_sud | innoxel_innoxeltestentry_weather_sun_south | INNOXEL Master 3 Station météo soleil sud | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_station_meteo_temperature | innoxel_innoxeltestentry_weather_temperature | INNOXEL Master 3 Station météo température | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_station_meteo_temperature_ressentie | innoxel_innoxeltestentry_weather_temperature_felt | INNOXEL Master 3 Station météo température ressentie | INNOXEL Master 3 | enabled | mdi:thermometer-lines
sensor.innoxel_master_3_station_meteo_vent | innoxel_innoxeltestentry_weather_wind_ms | INNOXEL Master 3 Station météo vent | INNOXEL Master 3 | enabled | mdi:weather-windy
switch.innoxel_master_3_o10_0_licht_kuche | innoxel_innoxeltestentry_switch_10_0 | INNOXEL Master 3 [o10-0] Licht Küche | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o10_2_steckdose_buro | innoxel_innoxeltestentry_switch_10_2 | INNOXEL Master 3 [o10-2] Steckdose Büro | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o21_0_szene_abend | innoxel_innoxeltestentry_switch_21_0 | INNOXEL Master 3 [o21-0] Szene Abend | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o47_0_pumpe | innoxel_innoxeltestentry_switch_47_0 | INNOXEL Master 3 [o47-0] Pumpe | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s1_garten | innoxel_innoxeltestentry_ts_0 | INNOXEL Master 3 S1: Garten | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s2_zeitschaltuhr | innoxel_innoxeltestentry_ts_1 | INNOXEL Master 3 S2: Zeitschaltuhr | INNOXEL Master 3 | enabled | -
""",
    "it": """
binary_sensor.innoxel_master_3_clima_ambiente_1_allarme | innoxel_innoxeltestentry_rc_0_alarm | INNOXEL Master 3 Clima ambiente 1 allarme | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_clima_ambiente_1_valvola | innoxel_innoxeltestentry_rc_0_valve | INNOXEL Master 3 Clima ambiente 1 valvola | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_clima_ambiente_2_allarme | innoxel_innoxeltestentry_rc_1_alarm | INNOXEL Master 3 Clima ambiente 2 allarme | INNOXEL Master 3 | enabled | mdi:thermometer-alert
binary_sensor.innoxel_master_3_clima_ambiente_2_valvola | innoxel_innoxeltestentry_rc_1_valve | INNOXEL Master 3 Clima ambiente 2 valvola | INNOXEL Master 3 | enabled | mdi:valve
binary_sensor.innoxel_master_3_diagnostica_alimentazione_can1 | innoxel_innoxeltestentry_diag_supply_can1 | INNOXEL Master 3 Diagnostica alimentazione CAN1 | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostica_alimentazione_can2 | innoxel_innoxeltestentry_diag_supply_can2 | INNOXEL Master 3 Diagnostica alimentazione CAN2 | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostica_com1_interna | innoxel_innoxeltestentry_diag_supply_com1_int | INNOXEL Master 3 Diagnostica Com1 interna | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostica_com2_interna | innoxel_innoxeltestentry_diag_supply_com2_int | INNOXEL Master 3 Diagnostica Com2 interna | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostica_com3_esterna | innoxel_innoxeltestentry_diag_supply_com3_ext | INNOXEL Master 3 Diagnostica Com3 esterna | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_diagnostica_com3_interna | innoxel_innoxeltestentry_diag_supply_com3_int | INNOXEL Master 3 Diagnostica Com3 interna | INNOXEL Master 3 | enabled | mdi:cable-data
binary_sensor.innoxel_master_3_o12_0_led_eingang | innoxel_innoxeltestentry_binary_12_0 | INNOXEL Master 3 [o12-0] LED Eingang | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_o50_3_meldung_garage | innoxel_innoxeltestentry_binary_50_3 | INNOXEL Master 3 [o50-3] Meldung Garage | INNOXEL Master 3 | enabled | -
binary_sensor.innoxel_master_3_stazione_meteo_crepuscolo | innoxel_innoxeltestentry_weather_civil_twilight | INNOXEL Master 3 Stazione meteo crepuscolo | INNOXEL Master 3 | enabled | mdi:weather-night
binary_sensor.innoxel_master_3_stazione_meteo_errore_sensore | innoxel_innoxeltestentry_weather_sensor_error | INNOXEL Master 3 Stazione meteo errore sensore | INNOXEL Master 3 | enabled | mdi:alert-circle
binary_sensor.innoxel_master_3_stazione_meteo_pioggia | innoxel_innoxeltestentry_weather_rain | INNOXEL Master 3 Stazione meteo pioggia | INNOXEL Master 3 | enabled | mdi:weather-rainy
climate.innoxel_master_3_clima_ambiente_1 | innoxel_innoxeltestentry_rc_0_climate | INNOXEL Master 3 Clima ambiente 1 | INNOXEL Master 3 | enabled | -
climate.innoxel_master_3_clima_ambiente_2 | innoxel_innoxeltestentry_rc_1_climate | INNOXEL Master 3 Clima ambiente 2 | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_b03_0_lamellen_buro | innoxel_innoxeltestentry_blind_3_0 | INNOXEL Master 3 [b03-0] Lamellen Büro | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k0_stube_sud | innoxel_innoxeltestentry_cover_2_0 | INNOXEL Master 3 [o02-k0] Stube Süd | INNOXEL Master 3 | enabled | -
cover.innoxel_master_3_o02_k1_kuche | innoxel_innoxeltestentry_cover_2_1 | INNOXEL Master 3 [o02-k1] Küche | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_0_esstisch | innoxel_innoxeltestentry_light_1_0 | INNOXEL Master 3 [d01-0] Esstisch | INNOXEL Master 3 | enabled | -
light.innoxel_master_3_d01_2_stube | innoxel_innoxeltestentry_light_1_2 | INNOXEL Master 3 [d01-2] Stube | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_buro_licht_calibrazione_sonda | innoxel_innoxeltestentry_in_54_room_temperature_calibration | INNOXEL Master 3 Büro Licht calibrazione sonda | INNOXEL Master 3 | enabled | mdi:thermometer-check
number.innoxel_master_3_clima_ambiente_1_riduzione_assenza | innoxel_innoxeltestentry_rc_0_absence_setback_heating | INNOXEL Master 3 Clima ambiente 1 riduzione assenza | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_1_riduzione_assenza_raffrescamento | innoxel_innoxeltestentry_rc_0_absence_setback_cooling | INNOXEL Master 3 Clima ambiente 1 riduzione assenza raffrescamento | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_1_riduzione_notturna | innoxel_innoxeltestentry_rc_0_night_setback_heating | INNOXEL Master 3 Clima ambiente 1 riduzione notturna | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_1_riduzione_notturna_raffrescamento | innoxel_innoxeltestentry_rc_0_night_setback_cooling | INNOXEL Master 3 Clima ambiente 1 riduzione notturna raffrescamento | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_1_setpoint_raffrescamento | innoxel_innoxeltestentry_rc_0_set_temp_cooling | INNOXEL Master 3 Clima ambiente 1 setpoint raffrescamento | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_2_riduzione_assenza | innoxel_innoxeltestentry_rc_1_absence_setback_heating | INNOXEL Master 3 Clima ambiente 2 riduzione assenza | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_2_riduzione_assenza_raffrescamento | innoxel_innoxeltestentry_rc_1_absence_setback_cooling | INNOXEL Master 3 Clima ambiente 2 riduzione assenza raffrescamento | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_2_riduzione_notturna | innoxel_innoxeltestentry_rc_1_night_setback_heating | INNOXEL Master 3 Clima ambiente 2 riduzione notturna | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_2_riduzione_notturna_raffrescamento | innoxel_innoxeltestentry_rc_1_night_setback_cooling | INNOXEL Master 3 Clima ambiente 2 riduzione notturna raffrescamento | INNOXEL Master 3 | enabled | -
number.innoxel_master_3_clima_ambiente_2_setpoint_raffrescamento | innoxel_innoxeltestentry_rc_1_set_temp_cooling | INNOXEL Master 3 Clima ambiente 2 setpoint raffrescamento | INNOXEL Master 3 | enabled | -
sensor.innoxel_master_3_clima_ambiente_1_temperatura_effettiva | innoxel_innoxeltestentry_rc_0_actual_temp | INNOXEL Master 3 Clima ambiente 1 temperatura effettiva | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_clima_ambiente_1_temperatura_nominale | innoxel_innoxeltestentry_rc_0_set_temp | INNOXEL Master 3 Clima ambiente 1 temperatura nominale | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_clima_ambiente_2_temperatura_effettiva | innoxel_innoxeltestentry_rc_1_actual_temp | INNOXEL Master 3 Clima ambiente 2 temperatura effettiva | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_clima_ambiente_2_temperatura_nominale | innoxel_innoxeltestentry_rc_1_set_temp | INNOXEL Master 3 Clima ambiente 2 temperatura nominale | INNOXEL Master 3 | enabled | mdi:thermometer-chevron-up
sensor.innoxel_master_3_diagnostica_alimentazione | innoxel_innoxeltestentry_diag_voltage_main | INNOXEL Master 3 Diagnostica alimentazione | INNOXEL Master 3 | enabled | mdi:flash
sensor.innoxel_master_3_diagnostica_errori_seriali_can | innoxel_innoxeltestentry_diag_serial_errors | INNOXEL Master 3 Diagnostica errori seriali CAN | INNOXEL Master 3 | enabled | mdi:alert-circle-check
sensor.innoxel_master_3_diagnostica_info_dispositivo | innoxel_innoxeltestentry_diag_device_identity | INNOXEL Master 3 Diagnostica info dispositivo | INNOXEL Master 3 | enabled | mdi:information-outline
sensor.innoxel_master_3_diagnostica_temperatura_cpu_base | innoxel_innoxeltestentry_diag_temp_cpu_base | INNOXEL Master 3 Diagnostica temperatura CPU base | INNOXEL Master 3 | disabled | mdi:thermometer
sensor.innoxel_master_3_diagnostica_temperatura_cpu_host | innoxel_innoxeltestentry_diag_temp_cpu_host | INNOXEL Master 3 Diagnostica temperatura CPU host | INNOXEL Master 3 | disabled | mdi:thermometer-alert
sensor.innoxel_master_3_diagnostica_tempo_di_funzionamento | innoxel_innoxeltestentry_diag_uptime_days | INNOXEL Master 3 Diagnostica tempo di funzionamento | INNOXEL Master 3 | enabled | mdi:timer-outline
sensor.innoxel_master_3_diagnostica_tensione_batteria_tampone | innoxel_innoxeltestentry_diag_voltage_backup | INNOXEL Master 3 Diagnostica tensione batteria tampone | INNOXEL Master 3 | enabled | mdi:battery-heart-variant
sensor.innoxel_master_3_diagnostica_tensione_cpu | innoxel_innoxeltestentry_diag_voltage_cpu | INNOXEL Master 3 Diagnostica tensione CPU | INNOXEL Master 3 | disabled | mdi:chip
sensor.innoxel_master_3_diagnostica_tensione_matrice_tasti | innoxel_innoxeltestentry_diag_voltage_keymatrix | INNOXEL Master 3 Diagnostica tensione matrice tasti | INNOXEL Master 3 | disabled | mdi:gesture-tap-button
sensor.innoxel_master_3_stazione_meteo_crepuscolo_lux | innoxel_innoxeltestentry_weather_twilight | INNOXEL Master 3 Stazione meteo crepuscolo lux | INNOXEL Master 3 | enabled | mdi:weather-sunset
sensor.innoxel_master_3_stazione_meteo_sole_est | innoxel_innoxeltestentry_weather_sun_east | INNOXEL Master 3 Stazione meteo sole est | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_stazione_meteo_sole_ovest | innoxel_innoxeltestentry_weather_sun_west | INNOXEL Master 3 Stazione meteo sole ovest | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_stazione_meteo_sole_sud | innoxel_innoxeltestentry_weather_sun_south | INNOXEL Master 3 Stazione meteo sole sud | INNOXEL Master 3 | enabled | mdi:weather-sunny
sensor.innoxel_master_3_stazione_meteo_temperatura | innoxel_innoxeltestentry_weather_temperature | INNOXEL Master 3 Stazione meteo temperatura | INNOXEL Master 3 | enabled | mdi:thermometer
sensor.innoxel_master_3_stazione_meteo_temperatura_percepita | innoxel_innoxeltestentry_weather_temperature_felt | INNOXEL Master 3 Stazione meteo temperatura percepita | INNOXEL Master 3 | enabled | mdi:thermometer-lines
sensor.innoxel_master_3_stazione_meteo_vento | innoxel_innoxeltestentry_weather_wind_ms | INNOXEL Master 3 Stazione meteo vento | INNOXEL Master 3 | enabled | mdi:weather-windy
switch.innoxel_master_3_o10_0_licht_kuche | innoxel_innoxeltestentry_switch_10_0 | INNOXEL Master 3 [o10-0] Licht Küche | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o10_2_steckdose_buro | innoxel_innoxeltestentry_switch_10_2 | INNOXEL Master 3 [o10-2] Steckdose Büro | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o21_0_szene_abend | innoxel_innoxeltestentry_switch_21_0 | INNOXEL Master 3 [o21-0] Szene Abend | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_o47_0_pumpe | innoxel_innoxeltestentry_switch_47_0 | INNOXEL Master 3 [o47-0] Pumpe | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s1_garten | innoxel_innoxeltestentry_ts_0 | INNOXEL Master 3 S1: Garten | INNOXEL Master 3 | enabled | -
switch.innoxel_master_3_s2_zeitschaltuhr | innoxel_innoxeltestentry_ts_1 | INNOXEL Master 3 S2: Zeitschaltuhr | INNOXEL Master 3 | enabled | -
""",
}


def expected_table(language: str = "de") -> list[str]:
    if language != "de":
        return TRANSLATED[language].strip().splitlines()
    lines = []
    for line in TABLE_1_10_3.strip().splitlines():
        if line.split(" | ")[0] in NOW_DISABLED_BY_DEFAULT:
            assert " | enabled | " in line
            line = line.replace(" | enabled | ", " | disabled | ")
        lines.append(line)
    return lines


async def entity_table(hass: HomeAssistant, language: str) -> list[str]:
    """One line per entity, as in TABLE_1_10_3."""
    entry, client = await setup_master(hass, language=language)
    registry = er.async_get(hass)
    devices = dr.async_get(hass)
    entries = er.async_entries_for_config_entry(registry, entry.entry_id)
    enabled = {item.entity_id: item.disabled_by is None for item in entries}
    # Entities that are disabled by default have no state: enable them to read their name
    for item in entries:
        if item.disabled_by is not None:
            registry.async_update_entity(item.entity_id, disabled_by=None)
    with faked_master(client):
        await hass.config_entries.async_reload(entry.entry_id)
        await hass.async_block_till_done()
    lines = []
    for item in sorted(entries, key=lambda item: item.entity_id):
        state = hass.states.get(item.entity_id)
        assert state is not None, item.entity_id
        device = devices.async_get(item.device_id)
        icon = state.attributes.get("icon") or ICONS.get(item.domain, {}).get(item.translation_key, {}).get("default", "-")
        lines.append(
            " | ".join(
                (
                    item.entity_id,
                    item.unique_id,
                    state.attributes.get("friendly_name", ""),
                    device.name if device else "",
                    "enabled" if enabled[item.entity_id] else "disabled",
                    icon,
                )
            )
        )
    return lines


async def test_german_entity_ids_unique_ids_names_and_icons_are_unchanged(
    hass: HomeAssistant, enable_custom_integrations
) -> None:
    """The table of version 1.10.3, character for character."""
    table = await entity_table(hass, "de")
    expected = expected_table("de")
    assert len(table) == len(expected) == 59
    for got, want in zip(table, expected, strict=True):
        assert got == want


@pytest.mark.parametrize("language", ["en", "fr", "it"])
async def test_translated_names_and_the_entity_ids_of_a_new_installation(
    hass: HomeAssistant, enable_custom_integrations, language: str
) -> None:
    table = await entity_table(hass, language)
    expected = expected_table(language)
    assert len(table) == len(expected)
    for got, want in zip(table, expected, strict=True):
        assert got == want


@pytest.mark.parametrize("language", ["en", "fr", "it"])
def test_a_translation_changes_names_and_new_entity_ids_only(language: str) -> None:
    """Unique id, device, enabled and icon are those of the German table; the
    entities named in the Innoxel configuration are the same in every language."""
    german = {line.split(" | ")[1]: line.split(" | ") for line in expected_table("de")}
    translated = {line.split(" | ")[1]: line.split(" | ") for line in expected_table(language)}
    assert set(translated) == set(german)
    same = 0
    for unique_id, row in translated.items():
        assert row[3:] == german[unique_id][3:], unique_id
        if row[:3] == german[unique_id][:3]:
            same += 1
        else:
            # translated: another name and with it another entity id, both of them
            assert row[0] != german[unique_id][0] and row[2] != german[unique_id][2], unique_id
            assert row[0].split(".")[0] == german[unique_id][0].split(".")[0]
    # the 13 channels, blinds, dimmers and time switches of the faked master
    assert same == 13


def test_the_table_covers_every_translated_name_and_icon() -> None:
    """Every name and icon in the string files belongs to an entity of the table."""
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))["entity"]
    for platform, keys in ICONS.items():
        assert set(keys) <= set(strings[platform]), platform
    icons_in_table = {line.rsplit(" | ", 1)[1] for line in expected_table()}
    for keys in ICONS.values():
        for key, icon in keys.items():
            assert icon["default"] in icons_in_table, key
    for language in LANGUAGES:
        names = json.loads((COMPONENT / "translations" / f"{language}.json").read_text(encoding="utf-8"))["entity"]
        assert {platform: set(keys) for platform, keys in names.items()} == {
            platform: set(keys) for platform, keys in strings.items()
        }, language
        # every fixed name of the language file shows up in the table of that language
        friendly = " \n".join(line.split(" | ")[2] for line in expected_table(language)) + " "
        for platform, keys in names.items():
            for key, text in keys.items():
                fixed_parts = [part for part in text["name"].replace("{number}", "\0").replace("{unit}", "\0").split("\0") if part.strip()]
                assert all(part.strip() in friendly for part in fixed_parts), (language, platform, key)


async def test_no_entity_sets_its_icon_in_code(hass: HomeAssistant, enable_custom_integrations) -> None:
    entry, _client = await setup_master(hass)
    registry = er.async_get(hass)
    for item in er.async_entries_for_config_entry(registry, entry.entry_id):
        assert item.has_entity_name, item.entity_id
        assert item.original_icon is None, item.entity_id
        state = hass.states.get(item.entity_id)
        assert state is None or "icon" not in state.attributes, item.entity_id


@pytest.mark.parametrize("language", LANGUAGES)
async def test_an_existing_installation_keeps_its_entity_ids_and_enabled_entities(
    hass: HomeAssistant, enable_custom_integrations, language: str
) -> None:
    """The entities are in the registry already, as an older version created
    them: with entity ids of their own, without `has_entity_name`, all enabled.
    They keep their entity ids in every language; in German they also keep
    their names character for character."""
    hass.config.language = language
    entry = make_entry(hass)
    registry = er.async_get(hass)
    before = [line.split(" | ") for line in expected_table("de")]
    names_now = {line.split(" | ")[1]: line.split(" | ")[2] for line in expected_table(language)}
    old_ids: dict[str, str] = {}
    for number, (entity_id, unique_id, friendly_name, device, _enabled, _icon) in enumerate(before):
        item = registry.async_get_or_create(
            entity_id.split(".")[0],
            DOMAIN,
            unique_id,
            config_entry=entry,
            suggested_object_id=f"innoxel_from_before_{number}",
            has_entity_name=False,
            original_name=friendly_name.removeprefix(device + " "),
        )
        old_ids[unique_id] = item.entity_id
    # one entity was given a name of its own by the user
    renamed = old_ids[f"innoxel_{ENTRY_ID}_weather_temperature"]
    registry.async_update_entity(renamed, name="Aussentemperatur")

    with faked_master():
        assert await hass.config_entries.async_setup(entry.entry_id)
        await hass.async_block_till_done()

    assert len(er.async_entries_for_config_entry(registry, entry.entry_id)) == len(before)
    for _entity_id, unique_id, friendly_name, _device, _enabled, _icon in before:
        item = registry.async_get(old_ids[unique_id])
        assert item is not None and item.unique_id == unique_id
        assert item.entity_id.split(".")[1].startswith("innoxel_from_before_")
        # also the four that a new installation no longer enables
        assert item.disabled_by is None, item.entity_id
        state = hass.states.get(item.entity_id)
        assert state is not None, item.entity_id
        wanted = "Aussentemperatur" if item.entity_id == renamed else names_now[unique_id]
        assert state.attributes["friendly_name"] == wanted
        if language == "de" and item.entity_id != renamed:
            assert state.attributes["friendly_name"] == friendly_name
