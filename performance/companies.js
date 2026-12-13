import { check } from 'k6';
import http from 'k6/http';

const baseUrl = __ENV.BASE_URL;
const path = __ENV.API_PATH || '/api/entreprise/all';
const rate = Number(__ENV.RATE || '20');
const duration = __ENV.DURATION || '35s';

if (!baseUrl || !Number.isInteger(rate) || rate < 1) {
  throw new Error('Set BASE_URL and a positive integer RATE.');
}

export const options = {
  discardResponseBodies: true,
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
  scenarios: {
    companies: {
      executor: 'constant-arrival-rate',
      rate,
      timeUnit: '1s',
      duration,
      preAllocatedVUs: 12,
      maxVUs: 60,
      gracefulStop: '10s',
    },
  },
  thresholds: {
    checks: ['rate>=0.99'],
    http_req_failed: ['rate<0.01'],
    http_req_duration: ['p(95)<250'],
    dropped_iterations: ['count==0'],
  },
};

http.setResponseCallback(http.expectedStatuses(200));

export default function () {
  const response = http.get(`${baseUrl.replace(/\/$/, '')}${path}`, {
    redirects: 0,
    timeout: '5s',
    headers: __ENV.K6_ACCEPT_GZIP === '1' ? { 'Accept-Encoding': 'gzip' } : {},
    tags: { name: 'companies.list' },
  });
  check(response, {
    'returns HTTP 200 JSON': (result) =>
      result.status === 200 && /^application\/json\b/i.test(result.headers['Content-Type'] || ''),
  });
}

export function handleSummary(data) {
  const output = {
    target: `${baseUrl}${path}`,
    requestedRate: rate,
    duration,
    requests: data.metrics.http_reqs?.values ?? {},
    receivedBytes: data.metrics.data_received?.values.count ?? null,
    durationMs: data.metrics.http_req_duration?.values ?? {},
    failures: data.metrics.http_req_failed?.values ?? {},
    droppedIterations: data.metrics.dropped_iterations?.values.count ?? 0,
    thresholds: Object.fromEntries(Object.entries(data.metrics)
      .filter(([, metric]) => metric.thresholds)
      .map(([name, metric]) => [name, metric.thresholds])),
  };
  const json = `${JSON.stringify(output, null, 2)}\n`;
  return __ENV.SUMMARY_FILE ? { stdout: json, [__ENV.SUMMARY_FILE]: json } : { stdout: json };
}
