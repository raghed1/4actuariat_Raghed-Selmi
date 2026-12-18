import { DatePipe, DecimalPipe } from '@angular/common';
import { Component, computed, inject, signal } from '@angular/core';
import { HttpClient } from '@angular/common/http';
import { toSignal } from '@angular/core/rxjs-interop';
import { RouterLink } from '@angular/router';
import { catchError, of, switchMap, timeout, timer } from 'rxjs';

interface Sample {
  time: number; cpu: number; heap: number; score: number; anomaly: boolean;
}

interface Service {
  job: 'backend' | 'projects';
  state: 'normal' | 'anomaly' | 'watch' | 'unavailable';
  drift: number[] | null;
  points: Sample[];
  p95: number | null;
  model: { threshold: number; train: number; calibration: number; version: number;
    run: string; dataset: string; cutoff: number; start: number };
  slo: { target: number; requests: number | null; errors: number | null; success: number | null;
    remaining: number | null; state: 'missing' | 'low' | 'within' | 'breach' };
}

@Component({
  selector: 'app-aiops',
  imports: [DatePipe, DecimalPipe, RouterLink],
  templateUrl: './aiops.html',
  styleUrl: './aiops.css',
})
export class Aiops {
  private readonly http = inject(HttpClient);
  readonly snapshot = toSignal(timer(0, 15000).pipe(switchMap(() =>
    this.http.get<{observedAt: number; services: Service[]}>('/api/control-center/aiops')
      .pipe(timeout(10000), catchError(() => of(null))))));
  readonly labels = {backend: 'Organisations', projects: 'Projets', normal: 'Sous le seuil',
    anomaly: 'Anomalie confirmée', watch: 'À confirmer', unavailable: 'Mesure indisponible',
    missing: 'Collecte incomplète', low: 'Trafic insuffisant', within: 'Objectif atteint', breach: 'Objectif manqué'};
  readonly selected = signal('backend');
  readonly service = computed(() => this.snapshot()?.services.find(s => s.job === this.selected()));
  readonly selectedTime = signal<number | null>(null);
  readonly point = computed(() => {
    const points = this.service()?.points ?? [];
    return points.find(p => p.time === this.selectedTime()) ?? points.at(-1);
  });
  readonly drifted = computed(() => this.service()?.drift?.some(value => value >= 3));
  readonly episodes = computed(() => {
    const list: {start: number; end: number; peak: number}[] = [];
    for (const p of this.service()?.points ?? []) {
      if (!p.anomaly) continue;
      const last = list.at(-1);
      if (!last || p.time - last.end !== 15) {
        list.push({start: p.time, end: p.time, peak: p.score});
      } else {
        last.end = p.time;
        last.peak = Math.max(last.peak, p.score);
      }
    }
    return list.reverse();
  });
  exportEvidence() {
    const current = this.service();
    if (!current) return;
    const report = {observedAt: this.snapshot()?.observedAt, service: current, episodes: this.episodes(),
      scope: 'shadow', windowSeconds: 300, minimumRequests: 100, minimumScrapes: 18};
    const link = document.createElement('a');
    link.href = URL.createObjectURL(new Blob([JSON.stringify(report, null, 2)], {type: 'application/json'}));
    link.download = 'aiops-' + current.job + '-' + report.observedAt + '.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  }
  readonly chart = computed(() => {
    const points = this.service()?.points ?? [];
    const end = this.snapshot()?.observedAt ?? 0;
    return points.map(p => ({...p, x: 100 * (1 - (end - p.time) / 1800)}));
  });
}
