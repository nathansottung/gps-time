import { useState } from 'react';
import type { AircraftTransitForecast } from '../api/types';
import { usePoll, useStation } from '../api/station';
import { skyXY } from '../lib/shadow';
import { fmtUtc } from '../lib/format';
import { Card, CardBody, CardHeader, ProvenanceTag } from './ui';

type Available = Extract<AircraftTransitForecast, { available: true }>;
const CENTER = 132;
const HORIZON = 106;
const xy = ([az, alt]: [number, number]) => skyXY(az, alt, CENTER, CENTER, HORIZON);

function SkyTracks({ forecast, solar }: { forecast: Available; solar: boolean }) {
  return (
    <svg viewBox="0 0 264 264" className="w-full max-w-[360px]" role="img"
      aria-label="All-sky aircraft tracks, north up and east right">
      <circle cx={CENTER} cy={CENTER} r={HORIZON} fill="none" stroke="var(--border)" />
      {[30, 60].map(alt => <circle key={alt} cx={CENTER} cy={CENTER} r={HORIZON * (1 - alt / 90)}
        fill="none" stroke="var(--border-dim)" />)}
      <text x="132" y="20" textAnchor="middle" fontSize="12" fill="var(--t2)">N</text>
      <text x="247" y="136" textAnchor="middle" fontSize="12" fill="var(--t2)">E</text>
      <text x="132" y="253" textAnchor="middle" fontSize="12" fill="var(--t2)">S</text>
      <text x="15" y="136" textAnchor="middle" fontSize="12" fill="var(--t2)">W</text>
      {forecast.tracks.flatMap(({ aircraft, points }, index) => points.slice(1).map((point, k) => {
        if (point[1] <= 0 || points[k][1] <= 0) return null;
        const from = xy(points[k]), to = xy(point);
        return <line key={`${index}-${k}`} x1={from.x} y1={from.y} x2={to.x} y2={to.y}
          stroke="var(--accent)" strokeWidth="1.5" opacity="0.65"><title>{aircraft}</title></line>;
      }))}
      {forecast.candidates.filter(item => solar || item.body !== 'Sun').map((item, index) => {
        const p = xy(item.point);
        return <circle key={index} cx={p.x} cy={p.y} r="3" fill="var(--warn-text)">
          <title>{item.aircraft} · {item.body} crossing candidate</title>
        </circle>;
      })}
      {forecast.bodies.filter(({ body, point }) => point[1] > 0 && (solar || body !== 'Sun'))
        .map(({ body, point }) => {
          const p = xy(point);
          return <g key={body}>
            <circle cx={p.x} cy={p.y} r="4" fill="var(--t1)" />
            <text x={p.x + 7} y={p.y - 5} fontSize="11" fill="var(--t1)">{body}</text>
          </g>;
        })}
    </svg>
  );
}

export function AircraftTransitCard() {
  const { api } = useStation();
  const [solar, setSolar] = useState(false);
  const { data, error } = usePoll(() => api.aircraftTransits(), 4000, [api]);
  const forecast = !error && data?.available ? data : null;
  const candidates = forecast?.candidates.filter(({ body }) => solar || body !== 'Sun') ?? [];
  return <Card>
    <CardHeader title="Aircraft crossings of the Moon and Sun" badge={<ProvenanceTag type="predicted" />} />
    <CardBody>
      {error ? <p>Aircraft forecasts are unavailable.</p> : !data ? <p>Loading aircraft forecast…</p>
        : !data.available ? <p>{data.reason}</p> : forecast && <>
          <p className="text-xs" style={{color: 'var(--t2)'}}>
            {forecast.horizon_s}-second forecast from local ADS-B. Aircraft can turn or climb.
            The uncertainty estimate is approximate and crossings are predictions.
          </p>
          <label className="flex items-start gap-2 my-3 text-xs">
            <input type="checkbox" checked={solar} onChange={event => setSolar(event.currentTarget.checked)} />
            Show Sun crossings. I understand that direct solar viewing requires proper solar filters,
            including filters made for the front of telescopes or binoculars.
          </label>
          <div className="grid gap-3 @xl:grid-cols-2">
            <SkyTracks forecast={forecast} solar={solar} />
            <div>
              <p className="text-xs mb-2" style={{color: 'var(--t2)'}}>Forecast issued {fmtUtc(forecast.generated_utc)} UTC</p>
              {!candidates.length ? <p>No crossing candidates for the selected bodies.</p> :
                <ul className="space-y-2 text-xs">
                  {candidates.map((item, index) => <li key={`${item.aircraft}-${item.body}-${index}`}>
                    <strong>{item.aircraft} · {item.body}</strong>
                    <div>{fmtUtc(new Date(Date.parse(forecast.generated_utc) + item.in_s * 1000).toISOString())} UTC ·
                      {' '}{item.centerline_on_disk ? 'Predicted disk crossing' : 'Possible crossing'}</div>
                    <div>{item.separation_deg.toFixed(2)}° from center · uncertainty ±{item.uncertainty_deg.toFixed(2)}°</div>
                  </li>)}
                </ul>}
            </div>
          </div>
        </>}
    </CardBody>
  </Card>;
}
