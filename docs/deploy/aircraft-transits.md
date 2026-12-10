# Aircraft crossings of the Moon and Sun

Open **Aviation** on a live station running readsb for 1090 MHz ADS-B.
The forecast requires an exact-location survey with ellipsoid height and
the station's installed Sun and Moon ephemeris. In hidden or rounded mode,
the station returns no forecast or projected tracks. All calculations
use local files and need no flight-data service.

The all-sky view shows 360° of azimuth, north at the top and the zenith
in the center. Lines are short, constant-velocity projections of fresh
aircraft positions with ADS-B geometric altitude, sampled every ten seconds. Sun and Moon markers
show their positions at the issue time. Candidate markers show the
predicted point of closest approach during the next 90 seconds. A
predicted disk crossing puts the aircraft center within the disk. A
possible crossing is a near pass inside the search margin. Times are UTC.

The uncertainty is an approximate allowance for motion and track age.
Aircraft can turn or climb, and forecasts can change with each update.
The model does not estimate an aircraft silhouette, ingress/egress
times, cloud cover or atmospheric refraction. A 978 MHz aircraft without
a matching 1090 MHz track does not appear in these forecasts.

Sun candidates are shown after acknowledging safe viewing. Never look
directly at the Sun without proper solar protection. Use a telescope or
binoculars only with a purpose-built solar filter over the front aperture.
Regular sunglasses do not provide solar viewing protection.

The same data are available at `GET /api/aircraft-transits` as predicted
observer-relative azimuth and elevation pairs in degrees. A future
Stellarium bridge could consume these tracks and timestamps as a local
overlay. The station currently ships the Aviation sky view.
