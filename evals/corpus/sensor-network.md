# Tide Sensor Network: Technical Notes

## Hardware

Each site has one radar gauge, a barometer and a small computer in a sealed box. The radar measures 60 times a minute and stores the median, which removes the effect of single waves and passing birds. Power comes from a 40 watt solar panel and a battery that lasts eleven days without sun.

## Data transfer

Readings are sent every six minutes over a low-power radio link to the control room. Each message holds the last ten readings, so up to nine lost messages in a row leave no gap. If the radio link fails for more than an hour, the unit switches to a mobile connection and sends compressed batches every thirty minutes to save money.

## Error codes

E-17 means the radar sees no echo. The usual cause is a boat moored under the sensor. E-23 means that the clock has drifted by more than two seconds and the unit is waiting for a time signal. E-31 reports a battery below 20 percent. E-42 means that the enclosure was opened, and it is the only code that also sends a text message to the harbour master.

## Calibration

Gauges are compared with a hand-held staff reading twice a year. An offset below 2 centimetres is recorded but not corrected. A larger offset is entered in the configuration as datum_offset_cm, and the unit is restarted. Past data is never rewritten. A note with the date of the change is added instead, so that later users can apply the correction themselves.

## Retention

Raw readings are kept for 90 days. Six-minute medians are kept forever, because long records are needed to improve the predictions. Backups are copied to a second site every night, and a restore is tested on the first Tuesday of each quarter.
