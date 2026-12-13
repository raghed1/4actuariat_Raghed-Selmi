import { HttpClient } from '@angular/common/http';
import { inject, Injectable } from '@angular/core';
import { catchError, of, shareReplay, timeout } from 'rxjs';

export type Source = 'live' | 'unavailable' | 'unconfigured';
export type Health = 'healthy' | 'warning' | 'critical' | 'unknown';
export type Result = 'passed' | 'failed' | 'unverified';

export interface DataTable {
  title: string;
  columns: string[];
  rows: string[][];
}

export interface Metric {
  id: string;
  label: string;
  unit: string;
  value: number | null;
  history: { time: number; value: number }[];
}

export interface Integration {
  id: string;
  name: string;
  source: Source;
  health: Health;
  message: string;
  observedAt: string | null;
  tables: DataTable[];
  metrics: Metric[];
}

export interface Validation {
  id: string;
  category: string;
  title: string;
  objective: string;
  expected: string;
  actual: string | null;
  date: string | null;
  durationMs: number | null;
  related: string | null;
  status: Result;
  source: 'historical' | 'unverified';
  proof: { name: string; sha256: string; excerpt: string }[];
}

export interface Benchmark {
  id: string;
  runner: string;
  route: string;
  target: number;
  rate: number;
  p95: number;
  errors: number;
  dropped: number;
  status: Result;
}

export interface Experiment {
  method: string;
  delayMs: number | null;
  falseAlerts: number;
  healthyProbes: number;
  falsePositivePercent: number | null;
  run: string | null;
  version: number | null;
}

export interface HistoricalBuild {
  number: number;
  result: string;
  date: string | null;
  durationMs: number | null;
  junit: { totalCount?: number; skipCount?: number; failCount?: number }[];
}

export interface VmEvidence {
  collectedAt: string;
  cluster: DataTable[];
  argo: DataTable[];
  builds: HistoricalBuild[];
  qualityGate: { result: string; build: number; linesCovered?: number; linesTotal?: number } | null;
  security: {
    build: number;
    scans: { name: string; counts: Record<string, number>; samples: string[] }[];
    sboms: { name: string; format: string; components: number }[];
  };
}

export interface Evidence {
  generatedAt: string;
  checks: Validation[];
  benchmarks: Benchmark[];
  experiments: Experiment[];
  vm?: VmEvidence;
  performanceComparison?: {
    bytesBefore: number;
    bytesAfter: number;
    p95Before: number;
    p95After: number;
    targetRate: number;
    trialsPerVariant: number;
  };
}

export const integrationNames: Record<string, string> = {
  jenkins: 'Jenkins', sonar: 'SonarQube', kubernetes: 'Kubernetes', argo: 'Argo CD',
  prometheus: 'Prometheus', alertmanager: 'Alertmanager', grafana: 'Grafana',
};

@Injectable({ providedIn: 'root' })
export class ControlCenterService {
  private readonly http = inject(HttpClient);
  private readonly api = '/api/control-center';

  readonly evidence = this.http.get<Evidence>(`${this.api}/evidence`).pipe(shareReplay(1));

  tool(id: string, details = false) {
    return this.http.get<Integration>(`${this.api}/tools/${id}`, { params: { details } }).pipe(
      timeout(45_000), catchError(() => of(this.unavailable(id))),
    );
  }

  build(id: string) {
    return this.http.get<Integration>(`${this.api}/builds/${encodeURIComponent(id)}`).pipe(
      timeout(45_000), catchError(() => of(this.unavailable('jenkins'))),
    );
  }

  history(id: string, minutes: number) {
    return this.http.get<Metric>(`${this.api}/metrics/${encodeURIComponent(id)}`, { params: { minutes } });
  }

  private unavailable(id: string): Integration {
    return { id, name: integrationNames[id], source: 'unavailable', health: 'unknown',
      message: 'Le service de collecte ne répond pas.', observedAt: null, tables: [], metrics: [] };
  }
}
