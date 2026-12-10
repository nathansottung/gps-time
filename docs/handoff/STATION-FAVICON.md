# Station favicon handoff

The station's browser console reported a missing `/favicon.ico` on the
station-served build. The page now declares a local copy of its instrument
mark. Vite makes its URL relative to the build, so serving the UI at
`/app/` loads the icon under that prefix, including offline.
