import { useState, type FormEvent } from 'react';
import type { SatelliteTransitForecast } from '../api/types';
import { useStation } from '../api/station';
import { Card, CardBody, CardHeader, ProvenanceTag } from './ui';

export function SatelliteTransitCard() {
  const { api, core } = useStation();
  const [result, setResult] = useState<SatelliteTransitForecast>();
  const [pending, setPending] = useState(false);
  const [solar, setSolar] = useState(false);
  if (core.data?.location_display === 'hidden') return null;

  async function forecast(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    const value = (name: string) => String(data.get(name) ?? '').trim() || undefined;
    const sat = value('sat');
    if (!sat) return;
    setPending(true);
    setResult(undefined);
    try {
      setResult(await api.satelliteTransits({ sat, az: value('az'), alt: value('alt'), fov: value('fov') }));
    } catch {
      setResult({ available: false, reason: 'Could not compute the forecast. Check the inputs and station connection.' });
    } finally {
      setPending(false);
    }
  }

  const crossings = result?.available ? result.crossings.filter(c => solar || c.body !== 'Sun') : [];
  const trail = result?.available ? result.camera_trail : [];
  return <Card>
    <CardHeader title="Satellite crossings and camera trails" badge={<ProvenanceTag type="predicted" />} />
    <CardBody>
      <form onSubmit={forecast} className="space-y-3 text-xs">
        <label className="block">NORAD number <input name="sat" inputMode="numeric" type="number" min="1"
          max="999999999" required defaultValue="25544" className="w-24 border p-1" /></label>
        <div className="flex flex-wrap gap-2">
          {([['az', 'Camera azimuth', 0, 360], ['alt', 'Camera altitude', 0, 90],
            ['fov', 'Field diameter', .1, 90]] as const).map(([key, label, min, max]) =>
            <label key={key}>{label} (°) <input name={key} type="number" step="any"
              min={min} max={max} className="w-16 border p-1" /></label>)}
        </div>
        <p>Enter all three camera values for a circular field of view.</p>
        <button type="submit" disabled={pending} className="border px-2 py-1">Forecast next two minutes</button>
        <label className="flex items-start gap-2">
          <input type="checkbox" checked={solar} onChange={event => setSolar(event.currentTarget.checked)} />
          Show Sun crossings. Direct solar viewing requires proper solar protection.
        </label>
      </form>
      {pending && <p role="status">Calculating forecast…</p>}
      {result && !result.available && <p role="status">{result.reason}</p>}
      {result?.available && <div className="mt-3 space-y-2 text-xs">
        <p>{result.satellite} · issued {result.generated_utc}</p>
        {crossings.length ? <ul>{crossings.map(c => <li key={c.body}>{c.body} crossing · {c.in_s} seconds after issue</li>)}</ul>
          : <p>No disk crossings for the selected bodies in this window.</p>}
        {!!trail.length && <p>Satellite in camera field from +{trail[0].in_s} s through +{trail[trail.length - 1].in_s} s.</p>}
      </div>}
    </CardBody>
  </Card>;
}
