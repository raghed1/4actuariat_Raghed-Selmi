import { DatePipe, DecimalPipe, NgTemplateOutlet } from '@angular/common';
import { Component, DestroyRef, computed, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, RouterLink } from '@angular/router';
import { Subscription } from 'rxjs';
import { Aiops } from './aiops';
import { Benchmark, ControlCenterService, DataTable, Evidence, Integration, Metric, integrationNames } from './control-center.service';

const NAVIGATION = [
  { id: 'overview', label: 'Vue d’ensemble', hint: 'État des services et dernières preuves disponibles.' },
  { id: 'ci', label: 'CI/CD', hint: 'Inspecter les exécutions Jenkins et leurs rapports publiés.' },
  { id: 'security', label: 'Sécurité', hint: 'Qualité du code, inventaires logiciels et admission des images.' },
  { id: 'gitops', label: 'Kubernetes & GitOps', hint: 'État du cluster, ressources Kubernetes et synchronisation Argo CD.' },
  { id: 'monitoring', label: 'Monitoring', hint: 'Métriques Prometheus et alertes actuellement actives.' },
  { id: 'aiops', label: 'AIOps & fiabilité', hint: 'Détection des écarts de ressources et impact observé sur les requêtes HTTP.' },
  { id: 'validation', label: 'Validation Lab', hint: 'Rechercher une vérification et consulter ses preuves.' },
  { id: 'delivery', label: 'Canary & k6', hint: 'Décisions de déploiement progressif et mesures de performance.' },
  { id: 'recovery', label: 'Recovery & AIOps', hint: 'Résultats de reprise, restauration et évaluation des détecteurs.' },
  { id: 'operations', label: 'Opérations', hint: 'Disponibilité des actions et exigences d’autorisation.' },
] as const;

type Section = (typeof NAVIGATION)[number]['id'];
const SOURCES: Record<Section, string[]> = {
  overview: Object.keys(integrationNames), ci: ['jenkins', 'sonar'], security: ['sonar', 'jenkins'],
  gitops: ['kubernetes', 'argo'], monitoring: ['prometheus', 'alertmanager', 'grafana'], validation: [],
  delivery: ['kubernetes', 'argo'], recovery: [], operations: [], aiops: [],
};

const INTEGRATION_PAGES: Record<string, Section> = {
  jenkins: 'ci', sonar: 'security', kubernetes: 'gitops', argo: 'gitops',
  prometheus: 'monitoring', alertmanager: 'monitoring', grafana: 'monitoring',
};

@Component({
  selector: 'app-control-center',
  imports: [Aiops, RouterLink, DatePipe, DecimalPipe, NgTemplateOutlet],
  templateUrl: './control-center.html',
  styleUrls: ['./control-center-dashboard.css', './control-center-detail.css', './control-center.css'],
})
export class ControlCenter {
  private readonly api = inject(ControlCenterService);
  private readonly route = inject(ActivatedRoute);
  private readonly destroyRef = inject(DestroyRef);
  private liveRequests = new Subscription();
  private chartRequest?: Subscription;
  private evidenceRequest?: Subscription;

  readonly navigation = NAVIGATION;
  readonly sourceNames = integrationNames;
  readonly integrationPages = INTEGRATION_PAGES;
  readonly labels: Record<string, string> = { passed: 'Réussi', failed: 'Échec', unverified: 'Non vérifié', live: 'En direct',
    unavailable: 'Indisponible', unconfigured: 'Non configuré', healthy: 'Opérationnel', critical: 'Critique',
    warning: 'À surveiller', unknown: 'Non déterminé', historical: 'Historique' };
  readonly section = signal<Section>('overview');
  readonly id = signal<string | null>(null);
  readonly evidence = signal<Evidence | null>(null);
  readonly evidenceFailed = signal(false);
  readonly tools = signal<Record<string, Integration>>({});
  readonly build = signal<Integration | null>(null);
  readonly securityBuild = signal<Integration | null>(null);
  readonly query = signal('');
  readonly category = signal('all');
  readonly result = signal('all');
  readonly sort = signal('target');
  readonly metricId = signal('requests');
  readonly minutes = signal(60);
  readonly series = signal<Metric | null>(null);
  readonly chartState = signal<'loading' | 'ready' | 'unavailable'>('loading');
  readonly selectedPoint = signal<number | null>(null);

  readonly current = computed(() => NAVIGATION.find(item => item.id === this.section()) ?? NAVIGATION[0]);
  readonly sources = computed(() => SOURCES[this.section()]);
  readonly checks = computed(() => this.evidence()?.checks ?? []);
  readonly categories = computed(() => [...new Set(this.checks().map(item => item.category))]);
  readonly verified = computed(() => this.checks().filter(item => item.source === 'historical'));
  readonly passed = computed(() => this.verified().filter(item => item.status === 'passed').length);
  readonly failed = computed(() => this.verified().filter(item => item.status === 'failed').length);
  readonly unverified = computed(() => this.checks().filter(item => item.status === 'unverified').length);
  readonly integrations = computed(() => this.sources().map(id => this.tools()[id]).filter(Boolean));
  readonly liveCount = computed(() => this.integrations().filter(item => item.source === 'live').length);
  readonly platformHealth = computed(() => {
    const signals = this.integrations().filter(item => item.source === 'live' && item.health !== 'unknown');
    if (signals.some(item => item.health === 'critical')) return 'critical';
    if (signals.some(item => item.health === 'warning')) return 'warning';
    if (signals.length === this.sources().length && signals.length > 0) return 'healthy';
    return 'unknown';
  });
  readonly recent = computed(() => [...this.verified()].filter(item => item.date)
    .sort((left, right) => Date.parse(right.date!) - Date.parse(left.date!)).slice(0, 5));
  readonly visibleChecks = computed(() => {
    const search = this.query().trim().toLocaleLowerCase();
    return this.checks().filter(item =>
      (this.category() === 'all' || item.category === this.category()) &&
      (this.result() === 'all' || item.status === this.result()) &&
      (!search || `${item.title} ${item.category} ${item.related ?? ''}`.toLocaleLowerCase().includes(search)),
    );
  });
  readonly detail = computed(() => this.checks().find(item => item.id === this.id()));
  readonly vm = computed(() => this.evidence()?.vm);
  readonly archivedBuild = computed(() => this.vm()?.builds.find(item => item.number.toString() === this.id()));
  readonly deployments = computed(() => {
    const current = this.tools()['argo']?.tables.find(table => table.title === 'Historique de déploiement');
    const historical = this.vm()?.argo.find(table => table.title === 'Historique de déploiement');
    return current?.rows.length ? { table: current, live: true } : historical?.rows.length ? { table: historical, live: false } : null;
  });
  readonly archivedSecurity = computed<DataTable[]>(() => {
    const data = this.vm()?.security;
    if (!data) return [];
    return [
      { title: 'Scans Trivy archivés', columns: ['Rapport', 'Critical', 'High', 'Medium', 'Low', 'Autres', 'Exemples'],
        rows: data.scans.map(scan => [scan.name, ...['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].map(level => String(scan.counts[level] ?? 0)),
          String(Object.entries(scan.counts).filter(([level]) => !['CRITICAL', 'HIGH', 'MEDIUM', 'LOW'].includes(level))
            .reduce((total, [, count]) => total + count, 0)), scan.samples.join(', ') || '—']) },
      { title: 'Inventaires CycloneDX archivés', columns: ['Rapport', 'Version', 'Composants'],
        rows: data.sboms.map(item => [item.name, item.format, String(item.components)]) },
    ];
  });
  readonly benchmarks = computed(() => this.evidence()?.benchmarks ?? []);
  readonly rateMax = computed(() => Math.max(1, ...this.benchmarks().flatMap(item => [item.target, item.rate])));
  readonly comparison = computed(() => this.evidence()?.performanceComparison);
  readonly optimization = computed(() => this.checks().filter(item => item.id === 'k6-optimization'));
  readonly orderedBenchmarks = computed(() => [...this.benchmarks()].sort((a, b) =>
    this.sort() === 'p95' ? b.p95 - a.p95 : this.sort() === 'rate' ? b.rate - a.rate : a.target - b.target));
  readonly chartMax = computed(() => Math.max(1, ...this.benchmarks().map(item => item.p95)));
  readonly timeChartMax = computed(() => Math.max(0.001, ...(this.series()?.history.map(point => point.value) ?? [])));
  readonly timeChartPoint = computed(() => {
    const points = this.series()?.history ?? [];
    return points[this.selectedPoint() ?? points.length - 1];
  });

  constructor() {
    this.destroyRef.onDestroy(() => {
      this.liveRequests.unsubscribe();
      this.chartRequest?.unsubscribe();
      this.evidenceRequest?.unsubscribe();
    });
    this.fetchEvidence();
    this.route.queryParamMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe(params => {
      const result = params.get('result');
      this.result.set(result && ['passed', 'failed', 'unverified'].includes(result) ? result : 'all');
    });
    this.route.paramMap.pipe(takeUntilDestroyed(this.destroyRef)).subscribe(params => {
      const next = params.get('section') ?? this.route.snapshot.data['section'] ?? 'overview';
      this.section.set(NAVIGATION.find(item => item.id === next)?.id ?? 'overview');
      this.id.set(params.get('id'));
      this.refresh();
      if (this.section() === 'monitoring') this.loadMetric();
    });
  }

  refresh() {
    this.liveRequests.unsubscribe();
    this.liveRequests = new Subscription();
    this.tools.set({});
    this.build.set(null);
    this.securityBuild.set(null);
    for (const id of this.sources()) {
      const details = ['gitops', 'monitoring', 'delivery'].includes(this.section()) || (this.section() === 'overview' && id === 'prometheus');
      this.liveRequests.add(this.api.tool(id, details).subscribe(tool => {
        this.tools.update(current => ({ ...current, [id]: tool }));
        if (id === 'jenkins' && this.section() === 'security') {
          const latest = tool.tables[0]?.rows.find(row => row[1] !== 'RUNNING')?.[0];
          if (latest && /^\d{1,9}$/.test(latest)) {
            this.liveRequests.add(this.api.build(latest).subscribe(build => this.securityBuild.set({ ...build,
              tables: build.tables.filter(table => /Trivy|CycloneDX|Artefacts/.test(table.title)),
            })));
          }
        }
      }));
    }
    const number = this.id();
    if (this.section() === 'ci' && number && /^\d{1,9}$/.test(number)) {
      this.liveRequests.add(this.api.build(number).subscribe(build => this.build.set(build)));
    }
  }

  fetchEvidence() {
    this.evidenceFailed.set(false);
    this.evidenceRequest = this.api.evidence.subscribe({
      next: evidence => this.evidence.set(evidence), error: () => this.evidenceFailed.set(true),
    });
  }

  loadMetric() {
    this.chartRequest?.unsubscribe();
    this.series.set(null);
    this.selectedPoint.set(null);
    this.chartState.set('loading');
    this.chartRequest = this.api.history(this.metricId(), this.minutes()).subscribe({
      next: metric => { this.series.set(metric); this.chartState.set('ready'); },
      error: () => this.chartState.set('unavailable'),
    });
  }

  matching(...categories: string[]) {
    return this.checks().filter(item => categories.includes(item.category));
  }

  benchmarkTitle(item: Benchmark) {
    return `${item.route} · ${item.runner} · ${item.target} req/s`;
  }
}
