# GT-P080 follow-up

Hidden mode serves an empty 204. Rounded mode returns an exact-location
requirement without forecast data. A bounded RAM history confirms distinct positions within ten
seconds, suppresses heading changes over 8° and vertical motion over
1,200 ft/min, and leaves unconfirmed stable-looking tracks off the candidate
list. The uncertainty grows with time at a fixed conservative range. Candidate
search is capped at 0.75° beyond the disk edge while the uncertainty
estimate remains uncapped.

Limits are initial engineering defaults. Verify them against real readsb
tracks and recorded crossings on the Pi. No hardware validation was run.
