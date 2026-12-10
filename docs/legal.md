# Radio reception and data sharing

GPS Time's SDR features receive radio signals. The software does not operate
LoRa or Meshtastic transmitters. Reception, recording and redistribution rules
vary by jurisdiction and signal. Check the rules where the station operates,
especially for private communications, and capture or share only material for
which you have permission.

Check the applicable ADS-B aggregator terms before feeding or redistributing
aircraft data. The terms may differ between contributing observations and using
the provider's data. See [Feeder setup](deploy/feeders.md) for the configured
services.

Enabling a feeder connects the station to a third party, which can see its
network address. MLAT typically also needs a receiver position to compute
arrival-time differences. Review the provider's station metadata and location
visibility before enabling a feed. Location privacy settings in the GPS Time
dashboard do not control data entered directly into a third-party service.
